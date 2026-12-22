"""Cards of the main window."""
import ui
import version
from core.economy import Economy
from i18n import t
from ui import Theme, font, px
from windows.formatting import FormattingMixin


class WinrateCard(ui.Card):
    """Two rings: match win rate and event win rate."""

    def __init__(self, parent, anim):
        super().__init__(parent, anim, height=px(132), width=px(470))
        self._d = px(92)
        self.matches = self._create_ring(t("wr_matches"))
        self.events = self._create_ring(t("wr_events"))

    def _create_ring(self, title):
        return {
            "ring": ui.Ring(self, self._d, px(8), Theme.CARD),
            "pct": self.create_text(0, 0, font=font(18, True), fill=Theme.TEXT, text="0%"),
            "title": self.create_text(0, 0, font=font(14, True), fill=Theme.TEXT, text=title, anchor="w"),
            "line1": self.create_text(0, 0, font=font(13), fill=Theme.TEXT_2, anchor="w"),
            "line2": self.create_text(0, 0, font=font(12), fill=Theme.TEXT_3, anchor="w"),
            "value": 0.0,
        }

    def layout(self, w, h):
        for i, g in enumerate((self.matches, self.events)):
            x = px(20) + i * (w - px(20)) // 2
            self.coords(g["ring"].item, x, (h - self._d) // 2)
            self.coords(g["pct"], x + self._d // 2, h // 2)
            xt = x + self._d + px(16)
            self.coords(g["title"], xt, h // 2 - px(22))
            self.coords(g["line1"], xt, h // 2 + px(1))
            self.coords(g["line2"], xt, h // 2 + px(22))

    def set_value(self, group, value, color, line1, line2):
        """value None: nothing played yet, a dash is shown instead of 0%."""
        self.itemconfigure(group["line1"], text=line1)
        self.itemconfigure(group["line2"], text=line2)
        initial, empty = group["value"], value is None
        value = value or 0.0

        def step(t_anim):
            v = group["value"] = initial + (value - initial) * t_anim
            group["ring"].draw(v / 100, color)
            self.itemconfigure(group["pct"], text="–" if empty else FormattingMixin._pct(v), fill=color)

        self.animate(group["pct"], 750, step, ease=ui.ease_out_quint)


class ShopCard(ui.Card):
    """Bar comparison between the packs won and the packs the shop would sell."""

    def __init__(self, parent, anim):
        super().__init__(parent, anim, height=px(150), width=px(440))
        self._verdict = self.create_text(px(20), px(28), font=font(15, True), fill=Theme.TEXT, anchor="w")
        self._bars = []
        for i, name in enumerate((t("shop_events"), t("shop_shop"))):
            y = px(66) + i * px(32)
            self.create_text(px(20), y, text=name, font=font(13), fill=Theme.TEXT_2, anchor="w")
            bar = ui.RoundedRect(self, px(5), Theme.PACK if i == 0 else "#56637F", Theme.CARD)
            bar.show(False)
            self._bars.append({
                "y": y, "bar": bar, "t": 0.0,
                "text": self.create_text(0, y, font=font(13, True), fill=Theme.TEXT, anchor="w"),
            })
        self._space = px(200)
        # Bottom: on the left the real cost of a pack, on the right the wildcards guaranteed by the track
        self._note = self.create_text(px(20), px(130), font=font(11), fill=Theme.TEXT_3, anchor="w", text="")
        side = self._wc_side = px(28)
        self._wc, self._wc_icons = [], []
        for kind, color in (("wc_rare", "#F2C75C"), ("wc_mythic", "#FF8A4C")):
            self._wc_icons.append(ui.icon(kind, side, Theme.CARD))
            self._wc.append((
                self.create_image(0, 0, image=self._wc_icons[-1], anchor="w", state="hidden"),
                self.create_text(0, 0, font=font(12, True), fill=color, anchor="w", text="", state="hidden"),
            ))

    def _layout_wc(self, w):
        x = w - px(20)
        for img, text in reversed(self._wc):
            bbox = self.bbox(text)
            text_width = (bbox[2] - bbox[0]) if bbox else 0
            x -= text_width
            self.coords(text, x, px(130))
            x -= self._wc_side
            self.coords(img, x, px(130))
            x -= px(14)

    def layout(self, w, _h):
        self._layout_wc(w)
        bounds = [self.bbox(b["text"]) for b in self._bars]
        text = max((e[2] - e[0] for e in bounds if e), default=0)
        self._space = max(px(40), w - px(76) - px(10) - text - px(20))
        for b in self._bars:
            self._draw_bar(b)

    def _draw_bar(self, b):
        x = px(76)
        length = self._space * b["t"]
        visible = length >= px(3)
        length = max(px(10), length)
        b["bar"].show(visible)
        b["bar"].place_at(x, b["y"] - px(5), length, px(10))
        self.coords(b["text"], x + (length + px(10) if visible else 0), b["y"])

    def set_value(self, analysis, color):
        code = analysis["code"]
        if code == "positive":
            status_text = t("status_positive")
        elif code == "negative":
            status_text = t("status_negative")
        else:
            status_text = t("status_no_events") if analysis["packs_won"] == 0 and analysis["shop_packs"] == 0 else t("status_neutral")

        self.itemconfigure(self._verdict, text=status_text, fill=color)
        diff = analysis["difference"]
        won, shop, golden = analysis["packs_won"], analysis["shop_packs"], analysis["shop_golden_packs"]
        packs_word = t("packs")
        texts = (
            f"{won} {packs_word} ({FormattingMixin._signed_dec(diff)})",
            f"{shop} {packs_word}" + (f" + {golden} Golden Pack" if golden else ""),
        )
        # Golden Packs count as one pack: the shop bar includes them
        maximum = max(won, shop + golden, 1)
        for b, text in zip(self._bars, texts):
            self.itemconfigure(b["text"], text=text)

        parts = []
        if analysis["per_deck"]:
            parts.append(t("shop_gems_counted"))
        elif analysis["gold_per_pack"]:
            parts.append(t("shop_pack_cost", gold=FormattingMixin._num(analysis["gold_per_pack"]),
                           shop=FormattingMixin._num(Economy.shop_pack_cost)))
        self.itemconfigure(self._note, text="  ·  ".join(parts))

        # Track wildcards: estimate (~), rarity icon and number
        state = "normal" if analysis["packs_won"] else "hidden"
        for (img, text), n in zip(self._wc, analysis["wildcard"]):
            self.itemconfigure(text, text=f"~{n}" if n else "0", state=state)
            self.itemconfigure(img, state=state)

        self.layout(self.winfo_width(), self.winfo_height())
        for b, value in zip(self._bars, (won, shop + golden)):
            self._animate_bar(b, value / maximum)

    def _animate_bar(self, b, target):
        initial = b["t"]

        def step(t_anim):
            b["t"] = initial + (target - initial) * t_anim
            self._draw_bar(b)

        self.animate(f"bar{b['y']}", 750, step, ease=ui.ease_out_quint)


class UpdateStrip(ui.Card):
    """Strip below the header: tells that a newer release exists, with a download button and a close button."""

    def __init__(self, parent, anim, new_version, on_download, on_close):
        super().__init__(parent, anim, height=px(46))
        self._dot = ui.RoundedRect(self, px(4), Theme.GOLD, Theme.CARD)
        self._message = self.create_text(
            0, 0, text=t("update_available", v=new_version, current=version.VERSION), anchor="w",
            font=font(13), fill=Theme.TEXT)
        self._download = ui.Button(
            self, anim, t("btn_download"), on_download, style="primary", background=Theme.CARD, height=30, size=12)
        self._close = ui.Button(self, anim, "✕", on_close, background=Theme.CARD, height=30, size=12, margin=10)

    def layout(self, w, h):
        self._dot.place_at(px(18), h // 2 - px(4), px(8), px(8))
        self.coords(self._message, px(36), h // 2)
        self._close.place(x=w - px(10), y=h // 2, anchor="e")
        self._download.place(x=w - px(18) - self._close.winfo_reqwidth(), y=h // 2, anchor="e")
