"""Tkinter window for Eject Explainer."""
import argparse
import logging
import os
import queue
import sys
import threading
import tkinter as tk
import webbrowser
from datetime import datetime
from tkinter import filedialog, messagebox, ttk

from . import __version__, config, theme, updater
from .about import About
from .core import advise

GUIDE = """1.  Plug in your drive. It appears in the list at the top.
2.  Press Eject (Ctrl+E).
3.  If the drive is busy, the light turns amber and you see what is using it.
4.  Select a row to read what to do. Close programs, then press Eject again.
5.  Unplug only when the light turns green.

Nothing is ever force-closed. Press F5 if your drive is missing."""


class App:
    MAX_RETRIES = 12

    def __init__(self, root: tk.Tk, api, demo: str | None = None, tray_events=None,
                 autostart=None):
        self.root, self.api, self.demo = root, api, demo
        self.tray, self.tray_events = None, tray_events or queue.Queue()
        self.autostart, self.about_window = autostart, None
        self.results: queue.Queue = queue.Queue()
        self.blockers, self.drives, self.history = {}, [], []
        self.busy, self.retry_job, self.retries = False, None, 0
        self.last_report = ""
        self.settings = config.load_settings()
        scale = root.winfo_fpixels("1i") / 96
        self.px = lambda value: int(value * scale)

        self.theme_choice = tk.StringVar(value=self.settings.get("theme", "system"))
        self.auto_update = tk.BooleanVar(value=self.settings.get("check_updates", True))
        self.auto_retry = tk.BooleanVar(value=self.settings.get("auto_retry", False))
        self.show_history = tk.BooleanVar(value=self.settings.get("history", False))
        self.on_top = tk.BooleanVar(value=False)
        self.close_to_tray = tk.BooleanVar(value=self.settings.get("close_to_tray", True))
        self.start_with_windows = tk.BooleanVar(value=False)
        self.setup_autostart()

        root.title("Eject Explainer" + (f" (demo: {demo})" if demo else ""))
        root.geometry(f"{self.px(720)}x{self.px(540)}")
        root.minsize(self.px(640), self.px(480))
        root.report_callback_exception = self.crashed
        root.protocol("WM_DELETE_WINDOW", self.close_window)

        self.build_menu()
        self.build_window()
        self.set_theme(save=False)
        self.toggle_history(save=False)
        self.refresh()
        self.poll()
        if demo == "update":
            root.after(500, lambda: self.offer_update(updater.Update("9.9.9", "", "", "")))
        elif not demo:
            root.after(400, self.first_run)
            if config.REPO and self.auto_update.get():
                self.check_updates(manual=False)

    # ---- layout -----------------------------------------------------------
    def build_menu(self):
        menu = tk.Menu(self.root)

        def add(title, entries):
            sub = tk.Menu(menu, tearoff=False)
            for entry in entries:
                if entry is None:
                    sub.add_separator()
                    continue
                label, command, *rest = entry
                key = rest[0] if rest else ""
                if isinstance(command, tk.BooleanVar):
                    action = rest[1]
                    sub.add_checkbutton(label=label, variable=command, command=action, accelerator=key)
                else:
                    sub.add_command(label=label, command=command, accelerator=key)
                    if key:
                        sequence = key.replace("Ctrl+", "Control-")
                        self.root.bind_all(f"<{sequence}>", lambda _e, run=command: run())
            menu.add_cascade(label=title, menu=sub, underline=0)
            return sub

        add("File", [("Refresh drives", self.refresh, "F5"),
                     ("Save report...", self.save_report, "Ctrl+s"), None,
                     ("Hide to tray", self.hide_window, "Ctrl+w"),
                     ("Exit", self.quit, "Ctrl+q")])
        add("Drive", [("Eject", self.eject, "Ctrl+e"), ("Open in Explorer", self.open_drive, "Ctrl+o"),
                      None, ("Retry automatically while busy", self.auto_retry, "", self.save)])
        view = add("View", [("Activity history", self.show_history, "", self.toggle_history),
                            ("Always on top", self.on_top, "",
                             lambda: self.root.attributes("-topmost", self.on_top.get()))])
        themes = tk.Menu(view, tearoff=False)
        for label in ("System", "Light", "Dark"):
            themes.add_radiobutton(label=label, value=label.lower(), variable=self.theme_choice,
                                   command=self.set_theme)
        view.add_cascade(label="Theme", menu=themes)
        add("Options", [("Start with Windows", self.start_with_windows, "", self.set_autostart),
                        ("Close button keeps the app in the tray", self.close_to_tray, "",
                         self.save)])
        add("Tools", [(label, lambda n=name: self.open_tool(n)) for label, name in (
            ("Task Manager", "taskmgr"), ("Resource Monitor", "resmon"),
            ("Disk Management", "disks"), ("Indexing Options", "indexing"),
            ("Windows 'Safely Remove Hardware'", "safely_remove"))])
        add("Help", [("Getting started", self.guide, "F1"),
                     ("Online user guide", lambda: self.web("guide/")),
                     ("Report a bug", lambda: self.web("issues")), None,
                     ("Check for updates", lambda: self.check_updates(True)),
                     ("Check automatically at start", self.auto_update, "", self.save), None,
                     ("Copy error details", self.copy_details), ("Open log folder", self.open_logs),
                     ("About", self.about)])
        self.root.config(menu=menu)

    def build_window(self):
        px, pad = self.px, self.px(16)
        bar = ttk.Frame(self.root, padding=(pad, pad, pad, px(8)))
        bar.pack(fill="x")
        self.eject_button = ttk.Button(bar, text="Eject", style="Accent.TButton", command=self.eject)
        self.eject_button.pack(side="right")
        self.refresh_button = ttk.Button(bar, text="Refresh", command=self.refresh)
        self.refresh_button.pack(side="right", padx=px(8))
        self.drive = ttk.Combobox(bar, state="readonly")
        self.drive.pack(side="left", fill="x", expand=True)
        self.drive.bind("<<ComboboxSelected>>", lambda _e: self.ready())

        banner = ttk.Frame(self.root, style="Card.TFrame", padding=px(14))
        banner.pack(fill="x", padx=pad, pady=px(4))
        self.light = tk.Canvas(banner, width=px(22), height=px(22), highlightthickness=0)
        self.dot = self.light.create_oval(px(3), px(3), px(19), px(19), outline="")
        self.light.pack(side="left", padx=(0, px(12)))
        words = ttk.Frame(banner, style="Card.TFrame")
        words.pack(side="left", fill="x", expand=True)
        self.title = ttk.Label(words, style="Title.Card.TLabel")
        self.title.pack(anchor="w")
        self.status = ttk.Label(words, style="Muted.Card.TLabel", wraplength=px(600))
        self.status.pack(anchor="w")

        # Bottom widgets are packed first so they stay visible in a small window.
        foot = ttk.Frame(self.root, padding=(pad, px(4)))
        foot.pack(side="bottom", fill="x")
        ttk.Label(foot, text="F1 help    F5 refresh    Ctrl+E eject",
                  style="Muted.TLabel").pack(side="left")
        ttk.Label(foot, text=f"Version {__version__}", style="Muted.TLabel").pack(side="right")

        self.log_box = tk.Listbox(self.root, height=4, borderwidth=0, highlightthickness=1,
                                  activestyle="none")

        self.detail = ttk.Frame(self.root, style="Card.TFrame", padding=px(12))
        self.detail.pack(side="bottom", fill="x", padx=pad, pady=px(4))
        self.close_button = ttk.Button(self.detail, text="Close program", command=self.close_selected)
        self.close_button.pack(side="right")
        self.file_button = ttk.Button(self.detail, text="Show file", command=self.show_file)
        self.file_button.pack(side="right", padx=px(8))
        self.advice = ttk.Label(self.detail, style="Card.TLabel", wraplength=px(390))
        self.advice.pack(side="left")

        self.tree = ttk.Treeview(self.root, columns=("program", "pid", "action"),
                                 show="headings", height=5)
        for name, heading, width in (("program", "What is using the drive", 300),
                                     ("pid", "Process ID", 100), ("action", "You can", 180)):
            self.tree.heading(name, text=heading, anchor="w")
            self.tree.column(name, width=px(width), stretch=name == "program")
        self.tree.pack(fill="both", expand=True, padx=pad, pady=px(8))
        self.tree.bind("<<TreeviewSelect>>", self.show_advice)
        self.tree.bind("<Double-1>", lambda _e: self.close_selected())
        self.tree.bind("<Button-3>", self.context_menu)

    def set_theme(self, save=True):
        self.colors = theme.apply(self.root, self.theme_choice.get(), self.px)
        self.light.configure(bg=self.colors["card"])
        self.log_box.configure(bg=self.colors["card"], fg=self.colors["muted"],
                               highlightbackground=self.colors["line"], font=(theme.FONT, 9))
        if sys.platform == "win32":
            from . import winapi
            self.root.update_idletasks()
            winapi.dark_title_bar(self.root.winfo_id(), self.colors == theme.PALETTES["dark"])
        if save:
            self.save()

    def toggle_history(self, save=True):
        if self.show_history.get():
            self.log_box.pack(side="bottom", fill="x", padx=self.px(16), pady=self.px(4),
                              before=self.detail)
        else:
            self.log_box.pack_forget()
        if save:
            self.save()

    def say(self, state: str, title: str, text: str):
        self.light.itemconfigure(self.dot, fill=theme.LIGHTS[state])
        self.title["text"], self.status["text"] = title, text
        entry = f"{datetime.now():%H:%M:%S}  {title}"
        self.history.append(entry)
        self.log_box.insert("end", entry)
        self.log_box.see("end")

    def save(self):
        self.settings.update(theme=self.theme_choice.get(), check_updates=self.auto_update.get(),
                             auto_retry=self.auto_retry.get(), history=self.show_history.get(),
                             close_to_tray=self.close_to_tray.get())
        if not self.demo:
            config.save_settings(self.settings)

    # ---- help, tools, files -----------------------------------------------
    def first_run(self):
        # Not while hidden in the tray: it waits until the window is first opened.
        if self.settings.get("seen_guide") or self.root.state() == "withdrawn":
            return
        self.settings["seen_guide"] = True
        self.save()
        self.guide()

    def guide(self):
        messagebox.showinfo("Getting started", GUIDE)

    def web(self, page):
        if page not in ("issues", "source"):
            webbrowser.open(f"{config.SITE}/{page}")
        elif config.REPO:
            tail = "/issues" if page == "issues" else ""
            webbrowser.open(f"https://github.com/{config.REPO}{tail}")
        else:
            messagebox.showinfo("Online help", "This build has no GitHub project address. "
                                "Publish it with the deploy tool first.")

    def open_tool(self, name):
        try:
            self.api.open_tool(name)
        except OSError as error:
            messagebox.showinfo("Tools", str(error))

    def open_drive(self):
        if self.selected_drive():
            try:
                self.api.open_drive(self.selected_drive())
            except OSError as error:
                messagebox.showinfo("Open drive", str(error))

    def report(self) -> str:
        lines = [f"Eject Explainer {__version__}", f"Last error: {self.last_report or 'none'}", ""]
        return "\n".join(lines + self.history)

    def save_report(self):
        path = filedialog.asksaveasfilename(defaultextension=".txt", initialfile="eject-report.txt")
        if path:
            try:
                with open(path, "w", encoding="utf-8") as file:
                    file.write(self.report())
            except OSError as error:
                messagebox.showerror("Save report", str(error))

    def copy_details(self):
        self.root.clipboard_clear()
        self.root.clipboard_append(self.report())

    def open_logs(self):
        if sys.platform == "win32" and config.LOG_DIR.exists():
            os.startfile(config.LOG_DIR)

    def about(self):
        if self.about_window and self.about_window.winfo_exists():
            self.about_window.deiconify()
            self.about_window.lift()
        else:
            self.about_window = About(self)

    # ---- tray and start with Windows --------------------------------------
    def setup_autostart(self):
        if not self.autostart:
            return
        try:
            # On by default for the installed app, once. After that the user's choice stands.
            if "autostart" not in self.settings and config.is_installed():
                self.autostart.enable()
                self.settings["autostart"] = True
                config.save_settings(self.settings)
            self.autostart.refresh_path()
            self.start_with_windows.set(self.autostart.is_enabled())
        except OSError:
            logging.exception("Could not set up start with Windows")

    def set_autostart(self):
        wanted = self.start_with_windows.get()
        if not self.autostart:
            self.start_with_windows.set(False)
            messagebox.showinfo("Start with Windows", "Not available in demo mode or outside Windows.")
            return
        try:
            self.autostart.enable() if wanted else self.autostart.disable()
        except OSError as error:
            self.start_with_windows.set(not wanted)
            messagebox.showerror("Start with Windows", str(error))
            return
        self.settings["autostart"] = wanted
        self.save()

    def tray_menu(self):
        """Runs on the tray thread, so it must not call Tk."""
        items = [("Open Eject Explainer", "show", False), None]
        try:
            drives = self.api.usb_drives()
        except OSError:
            drives = []
        items += [(f"Eject {drive}", f"eject:{drive}", False) for drive in drives]
        if not drives:
            items.append(("No USB drive found", "show", False))
        items.append(None)
        if self.autostart:
            items.append(("Start with Windows", "autostart", self.autostart.is_enabled()))
        items += [("About", "about", False), ("Exit", "exit", False)]
        return items

    def tray_event(self, event: str):
        if event == "exit":
            self.quit()
        elif event == "show":
            self.show_window()
        elif event == "about":
            self.show_window()
            self.about()
        elif event == "autostart":
            self.start_with_windows.set(not self.autostart.is_enabled())
            self.set_autostart()
        elif event.startswith("eject:"):
            self.show_window()
            drive = event.removeprefix("eject:")
            if not self.busy:
                self.refresh()
                if drive in self.drives:
                    self.drive.current(self.drives.index(drive))
                    self.eject()

    def show_window(self):
        was_hidden = self.root.state() == "withdrawn"
        self.root.deiconify()
        self.root.lift()
        self.root.focus_force()
        if was_hidden:
            self.set_theme(save=False)  # the title bar only takes its colour once shown
            if not self.blockers and not self.retry_job:
                self.refresh()
            if not self.demo:
                self.root.after(200, self.first_run)

    def hide_window(self):
        if not self.tray:
            self.root.iconify()
            return
        self.root.withdraw()
        if not self.settings.get("told_tray"):
            self.settings["told_tray"] = True
            self.save()
            self.tray.notify("Still running", "Eject Explainer is in the system tray. "
                             "Right-click its icon to eject or exit.")

    def close_window(self):
        if self.tray and self.close_to_tray.get():
            self.hide_window()
        else:
            self.quit()

    def quit(self):
        self.cancel_retry()
        if self.tray:
            self.tray.stop()
            self.tray = None
        self.root.destroy()

    def crashed(self, kind, error, trace):
        logging.error("Unhandled error", exc_info=(kind, error, trace))
        self.last_report = f"{kind.__name__}: {error}"
        messagebox.showerror("Eject Explainer", f"Unexpected error:\n{self.last_report}")

    # ---- background work --------------------------------------------------
    def run_in_background(self, job, done):
        """Run job off the UI thread, then call done(result, error) on it."""
        def work():
            try:
                self.results.put((done, job(), None))
            except Exception as error:  # shown to the user by done()
                logging.exception("Background task failed")
                self.results.put((done, None, error))

        threading.Thread(target=work, daemon=True).start()

    def poll(self):
        self.root.after(100, self.poll)  # first, so an error cannot stop polling
        if not self.tray_events.empty():
            self.tray_event(self.tray_events.get_nowait())
            return
        try:
            done, result, error = self.results.get_nowait()
        except queue.Empty:
            return
        done(result, error)

    def set_busy(self, busy: bool):
        self.busy = busy
        self.refresh_button["state"] = "disabled" if busy else "normal"
        ready = not busy and bool(self.drives)
        self.eject_button["state"] = "normal" if ready else "disabled"

    # ---- ejecting ---------------------------------------------------------
    def selected_drive(self) -> str:
        index = self.drive.current()
        return self.drives[index] if 0 <= index < len(self.drives) else ""

    def cancel_retry(self):
        if self.retry_job:
            self.root.after_cancel(self.retry_job)
            self.retry_job = None

    def ready(self):
        self.cancel_retry()
        self.clear()
        self.set_busy(False)
        if self.drives:
            self.say("info", "Ready to eject", "Press Eject before you unplug the drive.")
        else:
            self.say("info", "No USB drive found", "Plug one in, then press Refresh (F5).")

    def refresh(self):
        if self.busy:
            return
        try:
            self.drives = self.api.usb_drives()
            labels = [self.api.drive_info(d) for d in self.drives]
        except OSError as error:
            logging.exception("Could not list drives")
            self.last_report, self.drives, labels = str(error), [], []
        self.drive["values"] = labels
        self.drive.set("")
        if labels:
            self.drive.current(0)
        self.ready()

    def clear(self):
        self.tree.delete(*self.tree.get_children())
        self.blockers.clear()
        self.show_advice()

    def eject(self, automatic=False):
        drive = self.selected_drive()
        if not drive or self.busy:
            return
        self.cancel_retry()
        if not automatic:
            self.retries = 0
        self.clear()
        self.set_busy(True)
        self.say("info", f"Ejecting {drive}", "Asking Windows...")
        logging.info("Eject %s", drive)
        self.run_in_background(lambda: self.api.eject(drive),
                               lambda result, error: self.show_result(drive, result, error))

    def show_result(self, drive, result, error):
        self.set_busy(False)
        if error:
            self.last_report = f"{type(error).__name__}: {error}"
            self.say("error", "Something went wrong", f"{error}. See Help > Copy error details.")
            return
        ok, detail, blockers = result
        logging.info("Result ok=%s detail=%s blockers=%s", ok, detail, [b.name for b in blockers])
        if ok:
            self.drives, self.drive["values"] = [], []
            self.drive.set("")
            self.set_busy(False)
            self.say("ok", f"{drive} is safe to unplug", "Press Refresh after plugging in a drive.")
            if self.tray and self.root.state() == "withdrawn":
                self.tray.notify("Safe to unplug", f"{drive} has been ejected.")
            return
        if not blockers:
            self.last_report = detail
            self.say("busy", f"{drive} is busy, but Windows named no program",
                     f"Close open files and folders, wait a minute, then try again. ({detail})")
        else:
            self.say("busy", f"{drive} is busy", "Select a row to see what to do, then press Eject again.")
            for blocker in blockers:
                info = advise(blocker)
                item = self.tree.insert("", "end", values=(
                    info.title, blocker.pid, "Close it" if info.can_close else "Wait"))
                self.blockers[item] = blocker
            self.tree.selection_set(self.tree.get_children()[0])
        if self.auto_retry.get() and self.retries < self.MAX_RETRIES:
            self.retries += 1
            self.retry_job = self.root.after(5000, lambda: self.eject(automatic=True))

    # ---- one program ------------------------------------------------------
    def selected(self):
        chosen = self.tree.selection()
        return self.blockers.get(chosen[0]) if chosen else None

    def show_advice(self, _event=None):
        blocker = self.selected()
        info = advise(blocker) if blocker else None
        self.advice["text"] = info.text if info else "Advice for the selected program appears here."
        self.close_button["state"] = "normal" if info and info.can_close else "disabled"
        self.file_button["state"] = "normal" if info and blocker.pid != 4 else "disabled"

    def context_menu(self, event):
        row = self.tree.identify_row(event.y)
        if not row:
            return
        self.tree.selection_set(row)
        self.show_advice()
        menu = tk.Menu(self.root, tearoff=False)
        can_close = advise(self.blockers[row]).can_close
        menu.add_command(label="Close program", command=self.close_selected,
                         state="normal" if can_close else "disabled")
        menu.add_command(label="Show file", command=self.show_file)
        menu.tk_popup(event.x_root, event.y_root)

    def show_file(self):
        blocker = self.selected()
        if blocker and not self.api.show_file(blocker):
            self.advice["text"] = "Windows does not allow opening this file's location."

    def close_selected(self):
        blocker = self.selected()
        if not blocker or not advise(blocker).can_close:
            return
        if not messagebox.askyesno("Close program", f"Ask {blocker.name} to close? Save your work first."):
            return
        if self.api.close_program(blocker):
            self.advice["text"] = "Close request sent. Press Eject again in a few seconds."
        else:
            self.advice["text"] = "Could not close it. Close it yourself or use Task Manager."

    # ---- updates ----------------------------------------------------------
    def check_updates(self, manual: bool):
        if not config.REPO:
            if manual:
                messagebox.showinfo("Updates", "Updates work only in builds that name a GitHub repository.")
            return

        def done(update, error):
            if update:
                self.offer_update(update)
            elif manual:
                messagebox.showinfo("Updates", f"Could not check: {error}" if error
                                    else "You have the latest version.")

        self.run_in_background(lambda: updater.check(config.REPO, __version__), done)

    def offer_update(self, update):
        self.show_window()
        if not messagebox.askyesno("Update available",
                                   f"Version {update.version} is available. Get it now?"):
            return
        if self.demo:
            messagebox.showinfo("Demo", "A real update would download, verify and install now.")
        elif not config.is_installed():
            webbrowser.open(update.page_url)
        elif self.busy:
            messagebox.showinfo("Updates", "Wait for the eject to finish, then check again.")
        else:
            self.cancel_retry()
            self.set_busy(True)
            self.say("info", "Downloading update", f"Version {update.version}")
            self.run_in_background(lambda: updater.download(update), self.apply_update)

    def apply_update(self, installer, error):
        if error is None:
            try:
                updater.install(installer)
            except OSError as failure:
                error = failure
            else:
                self.quit()
                return
        self.set_busy(False)
        self.last_report = str(error)
        self.say("error", "Update failed, nothing was changed", str(error))


def main():
    from .demo import SCENARIOS, DemoApi

    parser = argparse.ArgumentParser(prog="EjectExplainer")
    parser.add_argument("--demo", choices=SCENARIOS, help="simulate, without touching drives")
    parser.add_argument("--tray", action="store_true", help="start hidden in the system tray")
    args, _ = parser.parse_known_args()
    config.setup_logging()
    logging.info("Start %s demo=%s", __version__, args.demo)
    os.chdir(os.path.expanduser("~"))  # never hold the USB drive open ourselves

    if args.demo:
        api = DemoApi(args.demo)
    elif sys.platform == "win32":
        from . import winapi as api
    else:
        sys.exit("Eject Explainer only runs on Windows. Try --demo busy.")

    autostart = None
    if sys.platform == "win32":
        from . import autostart as startup, tray, winapi
        winapi.enable_dpi_awareness()
        if not args.demo:
            autostart = startup
            if not winapi.single_instance():
                if not args.tray:
                    tray.signal_running(tray.WM_SHOW)  # open the copy already in the tray
                sys.exit(0)

    root = tk.Tk()
    try:
        root.iconbitmap(default=str(config.resource("icon.ico")))
    except tk.TclError:
        pass
    if args.tray:
        root.withdraw()
    events: queue.Queue = queue.Queue()
    app = App(root, api, args.demo, events, autostart)
    if sys.platform == "win32":
        icon = tray.Tray(str(config.resource("icon.ico")), app.tray_menu, events.put)
        if icon.start():
            app.tray = icon
    if args.tray and not app.tray:
        root.deiconify()  # never run invisible with no way back
    try:
        root.mainloop()
    finally:
        if app.tray:
            app.tray.stop()
