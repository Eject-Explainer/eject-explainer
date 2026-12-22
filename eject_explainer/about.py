"""The About window: what the app is, how it works, system details and licence."""
import platform
import sys
import tkinter as tk
from tkinter import ttk

from . import __version__, config, theme

SUMMARY = ("Windows often says a USB drive is in use without saying why. Eject Explainer "
           "names the program holding it, tells you what to do, and lets you try again.")

FEATURES = ("Names the program that blocks the eject",
            "Asks programs to close, and never force-closes them",
            "Retries automatically while the drive is busy",
            "Waits in the system tray and can start with Windows")

STEPS = (("Ask", "The app asks Windows to eject the whole USB device."),
         ("Listen", "If Windows refuses, the app reads the System event log (Kernel-PnP "
                    "event 225), which can name the process."),
         ("Explain", "You see the program and advice for it. Core Windows processes are "
                     "never offered for closing."),
         ("Retry", "Close the program, press Eject again, and unplug on green."))

LIGHTS = (("info", "Grey: ready, or working"), ("busy", "Amber: the drive is busy"),
          ("ok", "Green: safe to unplug"), ("error", "Red: something went wrong"))

PRIVACY = ("No usage data is collected. The app contacts GitHub only to check for updates, "
           "which you can turn off in the Help menu.")


def details() -> list[tuple[str, str]]:
    kind = ("Installed" if config.is_installed() else
            "Portable" if config.FROZEN else "Running from source")
    return [("Version", __version__), ("Edition", kind),
            ("Windows" if sys.platform == "win32" else "System", platform.platform()),
            ("Python", platform.python_version()),
            ("Settings file", str(config.SETTINGS)), ("Log folder", str(config.LOG_DIR)),
            ("Update source", config.REPO or "Not set in this build")]


class About(tk.Toplevel):
    def __init__(self, app):
        super().__init__(app.root)
        self.app, px = app, app.px
        self.wrap = px(460)
        self.title("About Eject Explainer")
        self.configure(bg=app.colors["bg"])
        self.resizable(False, False)
        if app.root.state() != "withdrawn":
            self.transient(app.root)

        head = ttk.Frame(self, padding=(px(20), px(18), px(20), px(10)))
        head.pack(fill="x")
        light = tk.Canvas(head, width=px(44), height=px(44), highlightthickness=0,
                          bg=app.colors["bg"])
        light.create_oval(px(4), px(4), px(40), px(40), fill=theme.LIGHTS["busy"], outline="")
        light.pack(side="left", padx=(0, px(14)))
        names = ttk.Frame(head)
        names.pack(side="left")
        ttk.Label(names, text="Eject Explainer", font=(theme.FONT, 18, "bold")).pack(anchor="w")
        ttk.Label(names, text=f"Version {__version__}", style="Muted.TLabel").pack(anchor="w")

        # Buttons are packed before the tabs so they can never be pushed out of view.
        buttons = ttk.Frame(self, padding=(px(20), px(12)))
        buttons.pack(side="bottom", fill="x")
        ttk.Button(buttons, text="Close", command=self.destroy).pack(side="right")
        ttk.Button(buttons, text="Check for updates",
                   command=lambda: app.check_updates(True)).pack(side="left")
        self.copy_button = ttk.Button(buttons, text="Copy details", command=self.copy)
        self.copy_button.pack(side="left", padx=px(8))

        self.tabs = ttk.Notebook(self)
        self.tabs.pack(fill="both", expand=True, padx=px(20))
        self._overview()
        self._how()
        self._system()
        self._licence()
        self.bind("<Escape>", lambda _e: self.destroy())
        self.focus_set()

    def _page(self, name):
        page = ttk.Frame(self.tabs, style="Card.TFrame", padding=self.app.px(16))
        self.tabs.add(page, text=name)
        return page

    def _text(self, parent, text, style="Card.TLabel", **pack):
        label = ttk.Label(parent, text=text, style=style, wraplength=self.wrap, justify="left")
        label.pack(anchor="w", **pack)
        return label

    def _overview(self):
        px, page = self.app.px, self._page("Overview")
        self._text(page, SUMMARY)
        for feature in FEATURES:
            self._text(page, f"•  {feature}", pady=(px(4), 0))
        author = config.author()
        self._text(page, f"Made by {author}" if author else "Made by the Eject Explainer project",
                   pady=(px(14), 0))
        self._text(page, "Free and open source under the MIT License.", "Muted.Card.TLabel")
        links = ttk.Frame(page, style="Card.TFrame")
        links.pack(anchor="w", pady=(px(12), 0))
        for label, page_name in (("Website", ""), ("User guide", "guide/"),
                                 ("Source code", "source"), ("Report a bug", "issues")):
            ttk.Button(links, text=label,
                       command=lambda p=page_name: self.app.web(p)).pack(side="left", padx=(0, px(6)))

    def _how(self):
        px, page = self.app.px, self._page("How it works")
        for number, (name, text) in enumerate(STEPS, 1):
            self._text(page, f"{number}. {name}. {text}", pady=(0, px(6)))
        for state, meaning in LIGHTS:
            row = ttk.Frame(page, style="Card.TFrame")
            row.pack(anchor="w", pady=(px(3), 0))
            dot = tk.Canvas(row, width=px(14), height=px(14), highlightthickness=0,
                            bg=self.app.colors["card"])
            dot.create_oval(px(2), px(2), px(12), px(12), fill=theme.LIGHTS[state], outline="")
            dot.pack(side="left", padx=(0, px(8)))
            ttk.Label(row, text=meaning, style="Card.TLabel").pack(side="left")

    def _system(self):
        px, page = self.app.px, self._page("System")
        grid = ttk.Frame(page, style="Card.TFrame")
        grid.pack(anchor="w")
        for row, (name, value) in enumerate(details()):
            ttk.Label(grid, text=name, style="Muted.Card.TLabel").grid(
                row=row, column=0, sticky="nw", padx=(0, px(14)), pady=px(2))
            ttk.Label(grid, text=value, style="Card.TLabel", wraplength=px(330)).grid(
                row=row, column=1, sticky="nw", pady=px(2))
        self._text(page, PRIVACY, "Muted.Card.TLabel", pady=(px(14), 0))

    def _licence(self):
        page, colors = self._page("License"), self.app.colors
        box = tk.Text(page, width=1, height=1, wrap="word", borderwidth=0, highlightthickness=0,
                      bg=colors["card"], fg=colors["text"], font=(theme.FONT, 9))
        bar = ttk.Scrollbar(page, command=box.yview)
        box.configure(yscrollcommand=bar.set)
        bar.pack(side="right", fill="y")
        box.pack(side="left", fill="both", expand=True)
        box.insert("1.0", config.license_text() or "MIT License")
        box.configure(state="disabled")

    def copy(self):
        self.clipboard_clear()
        self.clipboard_append("\n".join(f"{name}: {value}" for name, value in details()))
        self.copy_button["text"] = "Copied"
