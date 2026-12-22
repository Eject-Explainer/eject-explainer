"""Colours and ttk styles. Amber means busy, green means safe, like a drive's light."""
import sys
import tkinter as tk
from tkinter import ttk

PALETTES = {
    "light": dict(bg="#f5f7fb", card="#ffffff", text="#14213d", muted="#5b6780", line="#d9dfea",
                  accent="#1f5eff", accent_text="#ffffff", hover="#1749cc", select="#dce6ff"),
    "dark": dict(bg="#101728", card="#182238", text="#e9eefb", muted="#9ba8c4", line="#2b3854",
                 accent="#6f98ff", accent_text="#0b1020", hover="#90b0ff", select="#2a3b66"),
}
LIGHTS = {"info": "#8c97ad", "busy": "#ffb000", "ok": "#1fa56b", "error": "#e5484d"}
FONT = "Segoe UI" if sys.platform == "win32" else "DejaVu Sans"


def system_theme() -> str:
    if sys.platform != "win32":
        return "light"
    import winreg
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER,
                            r"Software\Microsoft\Windows\CurrentVersion\Themes\Personalize") as key:
            return "light" if winreg.QueryValueEx(key, "AppsUseLightTheme")[0] else "dark"
    except OSError:
        return "light"


def apply(root: tk.Tk, choice: str, px) -> dict:
    colors = PALETTES[system_theme() if choice == "system" else choice]
    bg, card, text, line = colors["bg"], colors["card"], colors["text"], colors["line"]
    root.configure(bg=bg)
    style = ttk.Style(root)
    style.theme_use("clam")
    style.configure(".", background=bg, foreground=text, font=(FONT, 10), bordercolor=line,
                    lightcolor=line, darkcolor=line, troughcolor=bg, focuscolor=colors["accent"])
    style.configure("Card.TFrame", background=card)
    style.configure("Card.TLabel", background=card)
    style.configure("Title.Card.TLabel", font=(FONT, 14, "bold"))
    style.configure("Muted.TLabel", foreground=colors["muted"])
    style.configure("Muted.Card.TLabel", foreground=colors["muted"])
    style.configure("TButton", background=card, padding=(px(12), px(6)))
    style.map("TButton", background=[("active", colors["select"])],
              foreground=[("disabled", colors["muted"])])
    style.configure("Accent.TButton", background=colors["accent"], foreground=colors["accent_text"],
                    font=(FONT, 11, "bold"), padding=(px(26), px(8)))
    style.map("Accent.TButton", background=[("disabled", line), ("active", colors["hover"])],
              foreground=[("disabled", colors["muted"])])
    style.configure("TCombobox", fieldbackground=card, background=card, arrowcolor=text, padding=px(6))
    style.map("TCombobox", fieldbackground=[("readonly", card)], foreground=[("readonly", text)],
              selectbackground=[("readonly", card)], selectforeground=[("readonly", text)])
    style.configure("Treeview", background=card, fieldbackground=card, foreground=text,
                    rowheight=px(30))
    style.map("Treeview", background=[("selected", colors["select"])], foreground=[("selected", text)])
    style.configure("Treeview.Heading", background=bg, foreground=colors["muted"], padding=px(6),
                    relief="flat")
    style.configure("TNotebook", background=bg, borderwidth=0)
    style.configure("TNotebook.Tab", background=bg, foreground=colors["muted"], padding=(px(12), px(6)))
    style.map("TNotebook.Tab", background=[("selected", card)], foreground=[("selected", text)])
    root.option_add("*TCombobox*Listbox.background", card)
    root.option_add("*TCombobox*Listbox.foreground", text)
    return colors
