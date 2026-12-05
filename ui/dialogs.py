"""Вводный тур и окно с правилами Pinterest."""
import tkinter as tk
from tkinter import ttk

from publisher.version import APP_CREDIT
from publisher.i18n import t
from .base import Button, Card, ScrollableFrame, SCALE, fit_window, font, logo_image, open_url, palette, px, reveal
from .icons import outline_image

ONBOARDING_PAGES = 6
RULES_COUNT = 8
LINKS = [("rules.link_bulk", "https://create.pinterest.com/product-features/bulk-content-creation/"),
         ("rules.link_help", "https://help.pinterest.com/")]


def center_on(window, parent, width, height):
    window.update_idletasks()
    try:
        x = parent.winfo_rootx() + max(0, (parent.winfo_width() - width) // 2)
        y = parent.winfo_rooty() + max(0, (parent.winfo_height() - height) // 2)
    except Exception:
        x, y = 200, 120
    window.geometry(f"{width}x{height}+{max(0, x)}+{max(0, y)}")


class OnboardingDialog:
    """Короткий вводный тур: 6 экранов, кнопки «Назад / Далее», на последнем — «Приступить»."""

    def __init__(self, parent, db=None, on_done=None):
        self.db = db
        self.on_done = on_done
        self.page = 0
        self.window = tk.Toplevel(parent)
        self.window.withdraw()
        self.window.title(t("ob.window"))
        self.window.transient(parent.winfo_toplevel())
        width = min(px(620), self.window.winfo_screenwidth() - 40)
        height = min(px(430), self.window.winfo_screenheight() - 100)
        # At large system DPI + user zoom, keep room for translated text and buttons.
        # Reduce the illustration rather than the readable text when screen height is limited.
        deficit = max(0, px(430) - height)
        self.icon_limit = max(48, round(110 - deficit / max(1, SCALE["value"])))
        center_on(self.window, parent, width, height)
        self.window.minsize(min(px(560), width), height)
        self.window.protocol("WM_DELETE_WINDOW", self.finish)
        body = ttk.Frame(self.window, padding=(px(32), px(18), px(32), px(18)))
        body.pack(fill="both", expand=True)
        self.icon = ttk.Label(body, text="", anchor="center", justify="center")
        self.icon.pack(fill="x", pady=(px(4), px(8)))
        self.title = ttk.Label(body, text="", style="Title.TLabel", anchor="center", justify="center",
                               wraplength=px(520))
        self.title.pack(fill="x", pady=(0, px(2)))
        self.credit = ttk.Label(body, text="", style="Muted.TLabel", anchor="center", justify="center")
        self.text = ttk.Label(body, text="", font=font(11), anchor="center", justify="center", wraplength=px(500))
        self.text.pack(fill="x", pady=(px(12), px(8)))
        # Keep heading and description together. Only the space below the description expands.
        ttk.Frame(body).pack(fill="both", expand=True)
        def wrap(event):
            self.title.configure(wraplength=max(80, min(px(520), event.width - px(64))))
            self.text.configure(wraplength=max(80, min(px(500), event.width - px(64))))
        body.bind("<Configure>", wrap, add="+")

        self.dots = ttk.Label(body, text="", font=font(14), anchor="center")
        self.dots.pack(side="bottom", before=self.icon, pady=(px(4), px(12)))
        buttons = ttk.Frame(body)
        buttons.pack(side="bottom", before=self.dots, fill="x")
        self.skip_button = Button(buttons, text=t("ob.skip"), command=self.finish)
        self.skip_button.pack(side="left")
        self.next_button = Button(buttons, text=t("ob.next"), style="Accent.TButton", command=self.next)
        self.next_button.pack(side="right")
        self.back_button = Button(buttons, text=t("ob.back"), command=self.back)
        self.back_button.pack(side="right", padx=8)
        self.window.bind("<Right>", lambda _e: self.next())
        self.window.bind("<Left>", lambda _e: self.back())
        self.show()
        reveal(self.window, modal=True)

    def show(self):
        n = self.page + 1
        if n == 1:
            self.credit.config(text=APP_CREDIT)
            self.credit.pack(before=self.text, pady=(0, px(2)))
        else:
            self.credit.pack_forget()
        logo = logo_image(self.icon_limit) if n == 1 else None
        if logo is not None:          # на первом экране вместо эмодзи — логотип программы
            self.icon.config(image=logo, text="")
            self.icon.image = logo
        else:
            # Font emoji can have unequal side bearings, or be missing on Linux.
            # Use a symmetric, fixed-size, antialiased image instead; the final icon set is decided separately.
            name = {1: "home", 2: "folders", 3: "lock", 4: "cloud", 5: "pin", 6: "rules"}[n]
            image = outline_image(name, px(min(92, self.icon_limit)), palette()["fg"])
            self.icon.config(image=image, text="")
            self.icon.image = image
        self.title.config(text=t(f"ob.{n}.title"))
        self.text.config(text=t(f"ob.{n}.text"))
        self.dots.config(text="  ".join("●" if i == self.page else "○" for i in range(ONBOARDING_PAGES)))
        last = self.page == ONBOARDING_PAGES - 1
        self.next_button.config(text=t("ob.start") if last else t("ob.next"))
        self.back_button.config(state="disabled" if self.page == 0 else "normal")
        self.skip_button.config(state="disabled" if last else "normal")

    def next(self):
        if self.page >= ONBOARDING_PAGES - 1:
            self.finish()
        else:
            self.page += 1
            self.show()

    def back(self):
        if self.page > 0:
            self.page -= 1
            self.show()

    def finish(self):
        if self.db is not None:
            self.db.set_setting("onboarding_done", "1")
        try:
            self.window.grab_release()
        except tk.TclError:
            pass
        self.window.destroy()
        if self.on_done:
            self.on_done()


class RulesDialog:
    """Правила Pinterest и дисклеймер. С require_ack=True нужно подтвердить, что вы всё прочитали."""

    def __init__(self, parent, require_ack=False, db=None, *, embedded=False, on_close=None, show_title=True):
        self.db = db
        self.accepted = False
        self.window = ttk.Frame(parent) if embedded else tk.Toplevel(parent)
        if not embedded:
            self.window.withdraw()
            self.window.title(t("rules.title"))
            self.window.transient(parent.winfo_toplevel())
            fit_window(self.window, 720, 760)
            self.window.minsize(560, 480)
            self.window.protocol("WM_DELETE_WINDOW", self.window.destroy)

        bottom = ttk.Frame(self.window, padding=(20, 8, 20, 16))
        bottom.pack(side="bottom", fill="x")
        scroll = ScrollableFrame(self.window, padding=20, responsive=embedded)
        scroll.pack(fill="both", expand=True)
        body = scroll.body
        # Embedded rules retain a readable line length instead of filling a wide monitor.
        if embedded:
            content = ttk.Frame(body)
            content.pack(anchor="nw")
            body = content

        if show_title:
            title = ttk.Label(body, text=t("rules.title"), style="Title.TLabel", compound="left", padding=(0, 0, 0, 4))
            title.image = outline_image("rules", px(30), palette()["fg"])
            title.configure(image=title.image)
            title.pack(anchor="w")
        ttk.Label(body, text=t("rules.intro"), style="Muted.TLabel", wraplength=px(640)).pack(anchor="w", pady=(4, 12))
        for number in range(1, RULES_COUNT + 1):
            row = ttk.Frame(body)
            row.pack(fill="x", pady=4)
            ttk.Label(row, text="•", font=font(12, "bold")).pack(side="left", anchor="n", padx=(0, 8))
            ttk.Label(row, text=t(f"rules.{number}"), wraplength=px(620), justify="left").pack(side="left", anchor="w")
        card = Card(body, text=t("rules.disclaimer_title"), padding=12)
        card.pack(fill="x", pady=(16, 8))
        ttk.Label(card, text=t("rules.disclaimer"), wraplength=px(620), justify="left").pack(anchor="w")
        links = ttk.Frame(body)
        links.pack(fill="x", pady=(4, 0))
        for key, url in LINKS:
            Button(links, text=t(key), command=lambda u=url: open_url(u)).pack(side="left", padx=(0, 8))

        if require_ack:
            self.ack = tk.BooleanVar(value=False)
            ttk.Checkbutton(bottom, text=t("rules.ack"), variable=self.ack, command=self._toggle).pack(anchor="w")
            row = ttk.Frame(bottom)
            row.pack(fill="x", pady=(10, 0))
            Button(row, text=t("common.cancel"), command=self.window.destroy).pack(side="right", padx=(8, 0))
            self.ok_button = Button(row, text=t("rules.continue"), style="Accent.TButton", command=self.accept,
                                        state="disabled")
            self.ok_button.pack(side="right")
        else:
            Button(bottom, text=t("common.close"), style="Accent.TButton", command=on_close or self.window.destroy).pack(
                side="right")
        if not embedded:
            reveal(self.window, modal=True)

    def _toggle(self):
        self.ok_button.config(state="normal" if self.ack.get() else "disabled")

    def accept(self):
        self.accepted = True
        if self.db is not None:
            self.db.set_setting("rules_ack", "1")
        self.window.destroy()
