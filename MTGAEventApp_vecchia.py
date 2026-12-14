import ctypes
import os
import struct
import tempfile
import tkinter as tk
from tkinter import ttk
from EventManager import EventMenager


def _imposta_app_id_windows():
    """Separa l'app dal processo python.exe così Windows mostra l'icona personalizzata nella taskbar."""
    try:
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("mtga.standard.event.manager.1")
    except Exception:
        pass


class DarkScrollbar(tk.Canvas):
    """Scrollbar personalizzata sottile e moderna in stile Dark Antracite."""

    def __init__(
        self, parent, command=None, width=10,
        track_color="#181A1F", thumb_color="#353B48",
        hover_color="#4B5563", active_color="#38BDF8"
    ):
        super().__init__(
            parent, width=width, bg=track_color,
            highlightthickness=0, bd=0, cursor="hand2"
        )
        self.command = command
        self.track_color = track_color
        self.thumb_color = thumb_color
        self.hover_color = hover_color
        self.active_color = active_color

        self.lo = 0.0
        self.hi = 1.0
        self._dragging = False
        self._hover = False
        self._drag_offset = 0.0

        self.bind("<Configure>", lambda _e: self._ridisegna())
        self.bind("<Enter>", self._on_enter)
        self.bind("<Leave>", self._on_leave)
        self.bind("<ButtonPress-1>", self._on_press)
        self.bind("<B1-Motion>", self._on_drag)
        self.bind("<ButtonRelease-1>", self._on_release)

    def set(self, lo, hi):
        self.lo = max(0.0, min(1.0, float(lo)))
        self.hi = max(0.0, min(1.0, float(hi)))
        self._ridisegna()

    def _on_enter(self, _event):
        self._hover = True
        self._ridisegna()

    def _on_leave(self, _event):
        self._hover = False
        self._ridisegna()

    def _geom_thumb(self):
        h = max(1, self.winfo_height())
        pad_y = 4
        track_h = max(1, h - 2 * pad_y)
        span = self.hi - self.lo
        if span >= 0.999:
            return None
        thumb_h = max(28, int(track_h * span))
        max_top = track_h - thumb_h
        frac = self.lo / max(1e-6, (1.0 - span))
        y1 = pad_y + int(max_top * frac)
        y2 = y1 + thumb_h
        return y1, y2, pad_y, track_h, thumb_h

    def _ridisegna(self):
        self.delete("all")
        geom = self._geom_thumb()
        if geom is None:
            return
        y1, y2, _, _, _ = geom
        w = max(1, self.winfo_width())
        x1, x2 = 2, w - 2
        r = max(2, (x2 - x1) // 2)

        colore = (
            self.active_color if self._dragging
            else (self.hover_color if self._hover else self.thumb_color)
        )

        # Pillola arrotondata
        if y2 - y1 > 2 * r:
            self.create_oval(x1, y1, x2, y1 + 2 * r, fill=colore, outline="")
            self.create_oval(x1, y2 - 2 * r, x2, y2, fill=colore, outline="")
            self.create_rectangle(x1, y1 + r, x2, y2 - r, fill=colore, outline="")
        else:
            self.create_rectangle(x1, y1, x2, y2, fill=colore, outline="")

    def _on_press(self, event):
        geom = self._geom_thumb()
        if geom is None or self.command is None:
            return
        y1, y2, pad_y, track_h, thumb_h = geom
        if y1 <= event.y <= y2:
            self._dragging = True
            self._drag_offset = event.y - y1
            self._ridisegna()
        else:
            span = self.hi - self.lo
            max_top = max(1, track_h - thumb_h)
            target_top = max(0, min(max_top, event.y - pad_y - thumb_h // 2))
            nuova_lo = (target_top / max_top) * (1.0 - span)
            self.command("moveto", nuova_lo)

    def _on_drag(self, event):
        if not self._dragging or self.command is None:
            return
        geom = self._geom_thumb()
        if geom is None:
            return
        _, _, pad_y, track_h, thumb_h = geom
        span = self.hi - self.lo
        max_top = max(1, track_h - thumb_h)
        target_top = max(0, min(max_top, event.y - pad_y - self._drag_offset))
        nuova_lo = (target_top / max_top) * (1.0 - span)
        self.command("moveto", nuova_lo)

    def _on_release(self, _event):
        if self._dragging:
            self._dragging = False
            self._ridisegna()


class MTGAEventApp:
    # Palette colori Dark / Grigio Antracite
    BG_MAIN = "#121316"
    BG_HEADER = "#181A1F"
    BG_CARD = "#1E2128"
    BG_CARD_ALT = "#252932"
    BORDER = "#2F3542"

    TEXT_PRIMARY = "#F1F2F6"
    TEXT_SECONDARY = "#9AA4B2"
    TEXT_MUTED = "#636E72"

    ACCENT_GOLD = "#F5B041"
    ACCENT_GEM = "#38BDF8"
    ACCENT_PACK = "#A855F7"
    ACCENT_PIP = "#FB923C"
    ACCENT_GREEN = "#2ECC71"
    ACCENT_RED = "#E74C3C"
    ACCENT_BLUE = "#3B82F6"

    def __init__(self, root):
        self.root = root
        self.root.title("MTGA Standard Event BO1 — Economy Manager")
        self.root.geometry("1080x690")
        self.root.minsize(1000, 630)
        self.root.configure(bg=self.BG_MAIN)
        self._colora_barra_titolo(self.root, self.BG_HEADER)

        self._imposta_logo_finestra()

        self.manager = EventMenager()
        self.mappa_eventi_tabella = {}
        self.auto_log_attivo = True

        self._configura_stili_ttk()
        self._costruisci_interfaccia()
        self.aggiorna_ui()

        # Avvia il controllo automatico silenzioso sui log di MTGA
        self.root.after(1500, self._ciclo_auto_log)

    def _centra_finestra(self, finestra, parent):
        """Posiziona qualsiasi finestra secondaria al centro esatto della finestra genitore."""
        finestra.update_idletasks()
        parent.update_idletasks()

        w = finestra.winfo_width()
        h = finestra.winfo_height()
        pw = parent.winfo_width()
        ph = parent.winfo_height()
        px = parent.winfo_rootx()
        py = parent.winfo_rooty()

        x = px + (pw // 2) - (w // 2)
        y = py + (ph // 2) - (h // 2)
        finestra.geometry(f"+{max(0, x)}+{max(0, y)}")

    def _imposta_logo_finestra(self):
        """Genera un'icona 32x32 (gemma azzurra su scudo oro/antracite) e la applica a finestra e taskbar Windows."""
        icona = tk.PhotoImage(width=32, height=32)
        bg = "#181A1F"
        bordo = "#F5B041"
        gemma_scura = "#0284C7"
        gemma_chiara = "#38BDF8"
        riflesso = "#BAE6FD"

        righe_rgba = []
        for y in range(32):
            riga_bytes = bytearray()
            for x in range(32):
                dx = abs(x - 15.5)
                dy = abs(y - 15.5)
                dist = dx + dy
                if dist <= 6:
                    col = riflesso if (x < 16 and y < 16) else gemma_chiara
                elif dist <= 10:
                    col = gemma_scura
                elif dist <= 13:
                    col = bordo
                else:
                    col = bg
                icona.put(col, (x, y))

                r = int(col[1:3], 16)
                g = int(col[3:5], 16)
                b = int(col[5:7], 16)
                a = 0 if dist > 14 else 255
                riga_bytes.extend((b, g, r, a))
            righe_rgba.append(bytes(riga_bytes))

        self.root.iconphoto(True, icona)
        self._icona_ref = icona

        try:
            ico_path = os.path.join(tempfile.gettempdir(), "mtga_event_manager_icon.ico")
            self._scrivi_ico_32x32(ico_path, righe_rgba)
            self.root.iconbitmap(default=ico_path)
        except Exception:
            pass

    @staticmethod
    def _scrivi_ico_32x32(percorso, righe_rgba):
        """Genera un file .ico valido 32x32 a 32 bit BGRA senza dipendenze esterne."""
        w, h = 32, 32
        pixel_data = b"".join(reversed(righe_rgba))
        and_mask = b"\x00" * (h * 4)
        dib_header = struct.pack(
            "<IIIHHIIIIII",
            40, w, h * 2, 1, 32, 0, len(pixel_data) + len(and_mask), 0, 0, 0, 0
        )
        image_bytes = dib_header + pixel_data + and_mask
        ico_header = struct.pack("<HHH", 0, 1, 1)
        dir_entry = struct.pack("<BBBBHHII", w, h, 0, 0, 1, 32, len(image_bytes), 6 + 16)

        with open(percorso, "wb") as f:
            f.write(ico_header + dir_entry + image_bytes)

    def _mostra_popup_custom(self, parent, titolo, messaggio, tipo="info", chiedi_conferma=False):
        """Finestra di dialogo scura personalizzata centrata rispetto alla finestra genitore."""
        risposta = {"valore": False}

        popup = tk.Toplevel(parent)
        popup.title(titolo)
        popup.configure(bg=self.BG_CARD)
        popup.resizable(False, False)
        popup.transient(parent)
        popup.grab_set()
        self._colora_barra_titolo(popup, self.BG_CARD)

        colori_bordo = {
            "errore": self.ACCENT_RED,
            "avviso": self.ACCENT_GOLD,
            "info": self.ACCENT_BLUE
        }
        colore_accento = colori_bordo.get(tipo, self.BORDER)

        wrapper = tk.Frame(
            popup, bg=self.BG_CARD,
            highlightbackground=colore_accento, highlightthickness=1,
            padx=22, pady=18
        )
        wrapper.pack(fill=tk.BOTH, expand=True)

        tk.Label(
            wrapper, text=titolo.upper(),
            bg=self.BG_CARD, fg=colore_accento, font=("Segoe UI", 10, "bold")
        ).pack(anchor="w")

        tk.Label(
            wrapper, text=messaggio,
            bg=self.BG_CARD, fg=self.TEXT_PRIMARY, font=("Segoe UI", 10),
            justify="left", wraplength=380
        ).pack(anchor="w", pady=(8, 18))

        btn_row = tk.Frame(wrapper, bg=self.BG_CARD)
        btn_row.pack(anchor="e")

        def conferma(_event=None):
            risposta["valore"] = True
            popup.destroy()

        def annulla(_event=None):
            risposta["valore"] = False
            popup.destroy()

        if chiedi_conferma:
            tk.Button(
                btn_row, text="Annulla", command=annulla,
                bg=self.BG_CARD_ALT, fg=self.TEXT_SECONDARY, relief="flat",
                font=("Segoe UI", 9, "bold"), padx=14, pady=6, cursor="hand2"
            ).pack(side=tk.LEFT, padx=(0, 8))

            btn_ok = tk.Button(
                btn_row, text="Conferma", command=conferma,
                bg=colore_accento, fg="#0F172A" if tipo == "avviso" else "white", relief="flat",
                font=("Segoe UI", 9, "bold"), padx=16, pady=6, cursor="hand2"
            )
            btn_ok.pack(side=tk.LEFT)
        else:
            btn_ok = tk.Button(
                btn_row, text="OK", command=conferma,
                bg=colore_accento, fg="#0F172A" if tipo == "avviso" else "white", relief="flat",
                font=("Segoe UI", 9, "bold"), padx=20, pady=6, cursor="hand2"
            )
            btn_ok.pack(side=tk.LEFT)

        popup.bind("<Return>", conferma)
        popup.bind("<Escape>", annulla)
        btn_ok.focus_set()

        self._centra_finestra(popup, parent)
        parent.wait_window(popup)
        return risposta["valore"]

    def _configura_stili_ttk(self):
        style = ttk.Style()
        style.theme_use("clam")

        style.configure(
            "Dark.Treeview",
            background=self.BG_CARD,
            foreground=self.TEXT_PRIMARY,
            fieldbackground=self.BG_CARD,
            borderwidth=0,
            rowheight=32,
            font=("Segoe UI", 10)
        )
        style.configure(
            "Dark.Treeview.Heading",
            background=self.BG_CARD_ALT,
            foreground=self.TEXT_SECONDARY,
            borderwidth=0,
            font=("Segoe UI", 9, "bold")
        )
        style.map("Dark.Treeview", background=[("selected", "#2D3442")])

    def _configura_tag_colori_tabella(self, treeview):
        """Imposta i colori riga condizionali in base all'esito della run."""
        treeview.tag_configure("run_trofeo", foreground="#4ADE80", background="#1A2922")
        treeview.tag_configure("run_vinta", foreground="#86EFAC")
        treeview.tag_configure("run_persa", foreground="#FCA5A5")

    def _disegna_icona(self, parent, tipo, bg_color):
        """Disegna icone ad alta definizione in stile MTG Arena (Moneta Oro, Gemma sfaccettata, Busta, PIP)."""
        c = tk.Canvas(parent, width=26, height=26, bg=bg_color, highlightthickness=0)

        if tipo == "oro":
            # Moneta d'Oro ufficiale MTGA: bordo bronzo/oro, disco dorato, anello inciso e simbolo Planeswalker
            c.create_oval(2, 2, 24, 24, fill="#D97706", outline="#92400E", width=1.5)
            c.create_oval(3, 3, 22, 22, fill="#FBBF24", outline="")
            c.create_oval(5, 5, 21, 21, outline="#B45309", width=1.2)
            # Riflesso superiore
            c.create_arc(4, 4, 21, 21, start=40, extent=100, style="arc", outline="#FEF3C7", width=1.4)
            # Simbolo scintilla / Planeswalker stilizzato al centro
            c.create_polygon(
                13, 7, 15, 11, 18, 13, 15, 15, 13, 19, 11, 15, 8, 13, 11, 11,
                fill="#78350F", outline=""
            )
            c.create_polygon(
                13, 9, 14, 12, 16, 13, 14, 14, 13, 17, 12, 14, 10, 13, 12, 12,
                fill="#FDE68A", outline=""
            )

        elif tipo == "gemme":
            # Gemma ufficiale MTGA: taglio ottagonale allungato sfaccettato con riflessi interni
            # Base esterna
            c.create_polygon(
                13, 1, 22, 7, 22, 18, 13, 25, 4, 18, 4, 7,
                fill="#0284C7", outline="#0369A1", width=1.2
            )
            # Faccetta superiore sinistra (luce)
            c.create_polygon(13, 1, 4, 7, 9, 10, 13, 6, fill="#BAE6FD", outline="")
            # Faccetta superiore destra
            c.create_polygon(13, 1, 22, 7, 17, 10, 13, 6, fill="#38BDF8", outline="")
            # Faccetta laterale sinistra
            c.create_polygon(4, 7, 9, 10, 9, 16, 4, 18, fill="#7DD3FC", outline="")
            # Faccetta laterale destra (ombra)
            c.create_polygon(22, 7, 17, 10, 17, 16, 22, 18, fill="#0369A1", outline="")
            # Faccetta inferiore
            c.create_polygon(4, 18, 9, 16, 17, 16, 22, 18, 13, 25, fill="#075985", outline="")
            # Tavola centrale brillante
            c.create_polygon(13, 6, 17, 10, 17, 16, 13, 19, 9, 16, 9, 10, fill="#38BDF8", outline="#E0F2FE", width=0.8)

        elif tipo == "ingressi":
            # Biglietto ingresso evento con gemma MTGA incastonata
            c.create_rectangle(2, 6, 24, 20, fill="#064E3B", outline="#34D399", width=1.5)
            c.create_line(6, 6, 6, 20, fill="#34D399", dash=(2, 2))
            c.create_line(20, 6, 20, 20, fill="#34D399", dash=(2, 2))
            c.create_polygon(13, 8, 17, 11, 17, 15, 13, 18, 9, 15, 9, 11, fill="#38BDF8", outline="#BAE6FD", width=1)

        elif tipo == "buste":
            # Booster pack MTGA con sigilli dorati e gemma/simbolo centrale
            c.create_rectangle(5, 2, 21, 24, fill="#581C87", outline="#C084FC", width=1.2)
            c.create_rectangle(6, 6, 20, 20, fill="#7E22CE", outline="")
            c.create_rectangle(5, 2, 21, 6, fill="#D97706", outline="#FBBF24", width=0.8)
            c.create_rectangle(5, 20, 21, 24, fill="#D97706", outline="#FBBF24", width=0.8)
            c.create_polygon(13, 9, 17, 13, 13, 17, 9, 13, fill="#FBBF24", outline="#FEF3C7", width=0.8)

        elif tipo == "pip":
            # Medaglia Play-In Point MTGA
            c.create_oval(2, 2, 24, 24, fill="#C2410C", outline="#FB923C", width=1.5)
            c.create_oval(5, 5, 21, 21, fill="#EA580C", outline="#FDBA74", width=1)
            c.create_polygon(
                13, 6, 15, 10, 19, 10, 16, 13, 17, 18, 13, 15, 9, 18, 10, 13, 7, 10, 11, 10,
                fill="#FEF08A", outline=""
            )
        return c

    def _crea_pill_risorsa(self, parent, tipo_icona, titolo, colore_valore):
        """Crea un box risorsa compatto per la barra in alto a destra."""
        box = tk.Frame(parent, bg=self.BG_CARD, highlightbackground=self.BORDER, highlightthickness=1, padx=10, pady=6)
        box.pack(side=tk.LEFT, padx=4)

        icona = self._disegna_icona(box, tipo_icona, self.BG_CARD)
        icona.pack(side=tk.LEFT, padx=(0, 8))

        testi = tk.Frame(box, bg=self.BG_CARD)
        testi.pack(side=tk.LEFT)

        lbl_val = tk.Label(testi, text="0", bg=self.BG_CARD, fg=colore_valore, font=("Segoe UI", 11, "bold"), anchor="w")
        lbl_val.pack(fill=tk.X)

        lbl_tit = tk.Label(testi, text=titolo, bg=self.BG_CARD, fg=self.TEXT_SECONDARY, font=("Segoe UI", 8), anchor="w")
        lbl_tit.pack(fill=tk.X)

        return lbl_val

    def _costruisci_interfaccia(self):
        # ================= TOP BAR =================
        header = tk.Frame(self.root, bg=self.BG_HEADER, highlightbackground=self.BORDER, highlightthickness=1, padx=16, pady=12)
        header.pack(fill=tk.X)

        left_header = tk.Frame(header, bg=self.BG_HEADER)
        left_header.pack(side=tk.LEFT, fill=tk.Y)

        tk.Label(
            left_header, text="STANDARD EVENT BO1",
            bg=self.BG_HEADER, fg=self.TEXT_PRIMARY, font=("Segoe UI", 14, "bold")
        ).pack(anchor="w")

        switch_frame = tk.Frame(left_header, bg=self.BG_HEADER)
        switch_frame.pack(anchor="w", pady=(6, 0))

        self.btn_mese = tk.Button(
            switch_frame, text="Mese Corrente", command=self._imposta_mese,
            bg=self.ACCENT_BLUE, fg="white", relief="flat", font=("Segoe UI", 9, "bold"), padx=10, pady=3, cursor="hand2"
        )
        self.btn_mese.pack(side=tk.LEFT, padx=(0, 4))

        self.btn_lifetime = tk.Button(
            switch_frame, text="Lifetime", command=self._imposta_lifetime,
            bg=self.BG_CARD_ALT, fg=self.TEXT_SECONDARY, relief="flat", font=("Segoe UI", 9, "bold"), padx=10, pady=3, cursor="hand2"
        )
        self.btn_lifetime.pack(side=tk.LEFT, padx=(0, 8))

        self.btn_auto_log = tk.Button(
            switch_frame, text="● Auto-Log MTGA", command=self._toggle_auto_log,
            bg="#064E3B", fg="#34D399", relief="flat", font=("Segoe UI", 8, "bold"), padx=8, pady=3, cursor="hand2"
        )
        self.btn_auto_log.pack(side=tk.LEFT)

        right_header = tk.Frame(header, bg=self.BG_HEADER)
        right_header.pack(side=tk.RIGHT)

        self.lbl_oro = self._crea_pill_risorsa(right_header, "oro", "ORO SPESO", self.ACCENT_GOLD)
        self.lbl_gemme = self._crea_pill_risorsa(right_header, "gemme", "SALDO GEMME", self.ACCENT_GEM)
        self.lbl_ingressi = self._crea_pill_risorsa(right_header, "ingressi", "INGRESSI GEMME", self.ACCENT_GREEN)
        self.lbl_buste = self._crea_pill_risorsa(right_header, "buste", "BUSTE VINTE", self.ACCENT_PACK)
        self.lbl_pip = self._crea_pill_risorsa(right_header, "pip", "PLAY-IN PT", self.ACCENT_PIP)

        # ================= CORPO CENTRALE =================
        body = tk.Frame(self.root, bg=self.BG_MAIN, padx=16, pady=16)
        body.pack(fill=tk.BOTH, expand=True)

        top_cards = tk.Frame(body, bg=self.BG_MAIN)
        top_cards.pack(fill=tk.X, pady=(0, 14))

        # --- Card 1: Win Rate Partite & Win Rate Eventi ---
        card_wr = tk.Frame(top_cards, bg=self.BG_CARD, highlightbackground=self.BORDER, highlightthickness=1, padx=16, pady=12)
        card_wr.pack(side=tk.LEFT, fill=tk.BOTH, expand=True, padx=(0, 8))

        wr_cols = tk.Frame(card_wr, bg=self.BG_CARD)
        wr_cols.pack(fill=tk.BOTH, expand=True)

        col_partite = tk.Frame(wr_cols, bg=self.BG_CARD)
        col_partite.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)

        tk.Label(col_partite, text="WIN RATE PARTITE", bg=self.BG_CARD, fg=self.TEXT_SECONDARY, font=("Segoe UI", 9, "bold")).pack(anchor="w")

        wr_row = tk.Frame(col_partite, bg=self.BG_CARD)
        wr_row.pack(anchor="w", pady=(2, 2))

        self.lbl_winrate = tk.Label(wr_row, text="0.0%", bg=self.BG_CARD, fg=self.TEXT_PRIMARY, font=("Segoe UI", 22, "bold"))
        self.lbl_winrate.pack(side=tk.LEFT)

        self.lbl_soglia = tk.Label(wr_row, text=" (>52%)", bg=self.BG_CARD, fg=self.TEXT_MUTED, font=("Segoe UI", 9, "bold"))
        self.lbl_soglia.pack(side=tk.LEFT, pady=(6, 0))

        self.lbl_record = tk.Label(col_partite, text="0V - 0S su 0 partite", bg=self.BG_CARD, fg=self.TEXT_SECONDARY, font=("Segoe UI", 9))
        self.lbl_record.pack(anchor="w")

        tk.Frame(wr_cols, bg=self.BORDER, width=1).pack(side=tk.LEFT, fill=tk.Y, padx=14, pady=4)

        col_eventi = tk.Frame(wr_cols, bg=self.BG_CARD)
        col_eventi.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)

        tk.Label(col_eventi, text="WIN RATE EVENTI (≥4V)", bg=self.BG_CARD, fg=self.TEXT_SECONDARY, font=("Segoe UI", 9, "bold")).pack(anchor="w")

        self.lbl_winrate_eventi = tk.Label(col_eventi, text="0.0%", bg=self.BG_CARD, fg=self.TEXT_PRIMARY, font=("Segoe UI", 22, "bold"))
        self.lbl_winrate_eventi.pack(anchor="w", pady=(2, 2))

        self.lbl_record_eventi = tk.Label(col_eventi, text="0 vinti - 0 persi (0 tot)", bg=self.BG_CARD, fg=self.TEXT_SECONDARY, font=("Segoe UI", 9))
        self.lbl_record_eventi.pack(anchor="w")

        # --- Card 2: Verdetto Worth It ---
        card_shop = tk.Frame(top_cards, bg=self.BG_CARD, highlightbackground=self.BORDER, highlightthickness=1, padx=16, pady=12)
        card_shop.pack(side=tk.LEFT, fill=tk.BOTH, expand=True, padx=8)

        tk.Label(card_shop, text="BILANCIO VS SHOP (WORTH IT?)", bg=self.BG_CARD, fg=self.TEXT_SECONDARY, font=("Segoe UI", 9, "bold")).pack(anchor="w")

        self.lbl_verdetto = tk.Label(card_shop, text="Nessun evento registrato", bg=self.BG_CARD, fg=self.TEXT_PRIMARY, font=("Segoe UI", 13, "bold"))
        self.lbl_verdetto.pack(anchor="w", pady=(6, 4))

        self.lbl_dettaglio_shop = tk.Label(
            card_shop, text="Buste Eventi: 0  |  Buste Shop equiv.: 0 (+0 Golden Pack)",
            bg=self.BG_CARD, fg=self.TEXT_SECONDARY, font=("Segoe UI", 9)
        )
        self.lbl_dettaglio_shop.pack(anchor="w")

        # --- Card 3: Azioni Rapide (+ Aggiungi & Simula) ---
        card_action = tk.Frame(top_cards, bg=self.BG_CARD, highlightbackground=self.BORDER, highlightthickness=1, padx=12, pady=10)
        card_action.pack(side=tk.LEFT, fill=tk.Y, padx=(8, 0))

        btn_aggiungi = tk.Button(
            card_action, text="+ AGGIUNGI EVENTO", command=lambda: self._apri_dialog_evento(),
            bg=self.ACCENT_GREEN, fg="#0F172A", activebackground="#27AE60",
            relief="flat", font=("Segoe UI", 10, "bold"), padx=16, pady=8, cursor="hand2"
        )
        btn_aggiungi.pack(fill=tk.X, expand=True, pady=(0, 6))

        btn_simula = tk.Button(
            card_action, text="⚡ SIMULA RUN", command=self._apri_dialog_simulazione,
            bg=self.ACCENT_BLUE, fg="white", activebackground="#2563EB",
            relief="flat", font=("Segoe UI", 10, "bold"), padx=16, pady=8, cursor="hand2"
        )
        btn_simula.pack(fill=tk.X, expand=True)

        # ================= TABELLA STORICO RUN =================
        storico_frame = tk.Frame(body, bg=self.BG_CARD, highlightbackground=self.BORDER, highlightthickness=1)
        storico_frame.pack(fill=tk.BOTH, expand=True)

        header_tabella = tk.Frame(storico_frame, bg=self.BG_CARD_ALT, padx=12, pady=8)
        header_tabella.pack(fill=tk.X)

        tk.Label(header_tabella, text="STORICO RUN REGISTRATE", bg=self.BG_CARD_ALT, fg=self.TEXT_PRIMARY, font=("Segoe UI", 9, "bold")).pack(side=tk.LEFT)

        tk.Button(
            header_tabella, text="↻ Importa da Log MTGA", command=self._importa_log_manuale,
            bg=self.BG_CARD, fg=self.ACCENT_GEM, relief="flat", font=("Segoe UI", 8, "bold"), padx=10, pady=2, cursor="hand2"
        ).pack(side=tk.RIGHT, padx=(8, 0))

        self.frame_azioni_riga = tk.Frame(header_tabella, bg=self.BG_CARD_ALT)

        self.btn_modifica_riga = tk.Button(
            self.frame_azioni_riga, text="Modifica", command=self._modifica_selezionato,
            bg=self.ACCENT_BLUE, fg="white", relief="flat", font=("Segoe UI", 8, "bold"), padx=10, pady=2, cursor="hand2"
        )
        self.btn_modifica_riga.pack(side=tk.LEFT, padx=(0, 6))

        self.btn_elimina_riga = tk.Button(
            self.frame_azioni_riga, text="Elimina", command=self._elimina_selezionato,
            bg=self.ACCENT_RED, fg="white", relief="flat", font=("Segoe UI", 8, "bold"), padx=10, pady=2, cursor="hand2"
        )
        self.btn_elimina_riga.pack(side=tk.LEFT)

        colonne = ("data", "risultato", "esito", "pagamento", "gemme", "buste", "pip")
        self.tree = ttk.Treeview(storico_frame, columns=colonne, show="headings", style="Dark.Treeview", selectmode="browse")
        self._configura_tag_colori_tabella(self.tree)

        self.tree.heading("data", text="Data")
        self.tree.heading("risultato", text="Score")
        self.tree.heading("esito", text="Esito Run")
        self.tree.heading("pagamento", text="Ingresso")
        self.tree.heading("gemme", text="Gemme Vinte")
        self.tree.heading("buste", text="Buste")
        self.tree.heading("pip", text="Play-In Pt")

        for col in colonne:
            self.tree.column(col, anchor="center", width=115)

        self.tree.bind("<<TreeviewSelect>>", self._on_selezione_riga)

        # Slider moderno Dark a destra
        scrollbar = DarkScrollbar(
            storico_frame, command=self.tree.yview, width=10,
            track_color=self.BG_CARD, thumb_color="#353B48",
            hover_color="#525B6E", active_color=self.ACCENT_GEM
        )
        self.tree.configure(yscrollcommand=scrollbar.set)

        self.tree.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        scrollbar.pack(side=tk.RIGHT, fill=tk.Y, padx=(0, 2), pady=2)

    # =========================================================================
    # GESTIONE LOG MTGA (AUTOMATICA E MANUALE)
    # =========================================================================
    def _toggle_auto_log(self):
        self.auto_log_attivo = not self.auto_log_attivo
        if self.auto_log_attivo:
            self.btn_auto_log.configure(text="● Auto-Log MTGA", bg="#064E3B", fg="#34D399")
            self._ciclo_auto_log(prima_esecuzione=True)
        else:
            self.btn_auto_log.configure(text="○ Auto-Log OFF", bg=self.BG_CARD_ALT, fg=self.TEXT_MUTED)

    def _ciclo_auto_log(self, prima_esecuzione=False):
        """Controlla silenziosamente ogni 5 secondi se ci sono nuove run concluse nel log di MTGA."""
        if not self.auto_log_attivo:
            return
        risultato = self.manager.sincronizza_da_log_mtga(solo_nuove_modifiche=not prima_esecuzione)
        if risultato["importati"] > 0:
            self.aggiorna_ui()
        self.root.after(5000, self._ciclo_auto_log)

    def _importa_log_manuale(self):
        risultato = self.manager.sincronizza_da_log_mtga(solo_nuove_modifiche=False)
        if risultato["importati"] > 0:
            self.aggiorna_ui()
            self._mostra_popup_custom(self.root, "Log MTGA Sincronizzato", risultato["messaggio"], tipo="info")
        elif risultato["stato"] in ("file_non_trovato", "log_disabilitati"):
            self._mostra_popup_custom(self.root, "Configurazione Log MTGA", risultato["messaggio"], tipo="avviso")
        else:
            self._mostra_popup_custom(self.root, "Log MTGA", risultato["messaggio"], tipo="info")

    # =========================================================================
    # AZIONI TABELLA & UI
    # =========================================================================
    def _on_selezione_riga(self, _event):
        if self.tree.selection():
            self.frame_azioni_riga.pack(side=tk.RIGHT)
        else:
            self.frame_azioni_riga.pack_forget()

    def _modifica_selezionato(self):
        selezione = self.tree.selection()
        if not selezione:
            return
        evento_dati = self.mappa_eventi_tabella.get(selezione[0])
        if evento_dati:
            self._apri_dialog_evento(evento_da_modificare=evento_dati)

    def _elimina_selezionato(self):
        selezione = self.tree.selection()
        if not selezione:
            return
        evento_dati = self.mappa_eventi_tabella.get(selezione[0])
        if not evento_dati:
            return

        conferma = self._mostra_popup_custom(
            self.root,
            "Elimina Evento",
            f"Vuoi eliminare definitivamente l'evento del {evento_dati['data']} ({evento_dati['vittorie']}V - {evento_dati['sconfitte']}S)?",
            tipo="errore",
            chiedi_conferma=True
        )
        if conferma:
            self.manager.elimina_evento(evento_dati["file"], evento_dati["indice"])
            self.aggiorna_ui()

    def _imposta_mese(self):
        self.manager.carica_mese_corrente()
        self.btn_mese.configure(bg=self.ACCENT_BLUE, fg="white")
        self.btn_lifetime.configure(bg=self.BG_CARD_ALT, fg=self.TEXT_SECONDARY)
        self.aggiorna_ui()

    def _imposta_lifetime(self):
        self.manager.carica_lifetime()
        self.btn_lifetime.configure(bg=self.ACCENT_BLUE, fg="white")
        self.btn_mese.configure(bg=self.BG_CARD_ALT, fg=self.TEXT_SECONDARY)
        self.aggiorna_ui()

    @staticmethod
    def _tag_colore_vittorie(vittorie):
        if vittorie >= 6:
            return ("run_trofeo",)
        elif vittorie >= 4:
            return ("run_vinta",)
        return ("run_persa",)

    def aggiorna_ui(self):
        """Sincronizza tutti i widget della grafica con i dati calcolati dal Manager."""
        self.frame_azioni_riga.pack_forget()
        self.mappa_eventi_tabella.clear()

        self.lbl_oro.configure(text=f"{self.manager.spesa_tot_oro:,}".replace(",", "."))
        self.lbl_gemme.configure(text=str(self.manager.saldo_gemme))
        self.lbl_ingressi.configure(text=str(self.manager.calcola_eventi_in_gemme()))
        self.lbl_buste.configure(text=str(self.manager.tot_buste))
        self.lbl_pip.configure(text=str(self.manager.tot_pip))

        wr = self.manager.calcola_winrate()
        self.lbl_winrate.configure(text=f"{wr}%")
        if self.manager.eventi_tot == 0:
            self.lbl_winrate.configure(fg=self.TEXT_PRIMARY)
        elif wr >= 55.0:
            self.lbl_winrate.configure(fg=self.ACCENT_GREEN)
        elif wr >= 52.0:
            self.lbl_winrate.configure(fg=self.ACCENT_GOLD)
        else:
            self.lbl_winrate.configure(fg=self.ACCENT_RED)

        tot_partite = self.manager.vittorie_tot + self.manager.sconfitte_tot
        self.lbl_record.configure(
            text=f"{self.manager.vittorie_tot}V - {self.manager.sconfitte_tot}S ({tot_partite} partite)"
        )

        wr_ev = self.manager.calcola_winrate_eventi()
        eventi_persi = self.manager.eventi_tot - self.manager.eventi_vinti
        self.lbl_winrate_eventi.configure(text=f"{wr_ev}%")
        if self.manager.eventi_tot == 0:
            self.lbl_winrate_eventi.configure(fg=self.TEXT_PRIMARY)
        elif wr_ev >= 50.0:
            self.lbl_winrate_eventi.configure(fg=self.ACCENT_GREEN)
        else:
            self.lbl_winrate_eventi.configure(fg=self.ACCENT_RED)

        self.lbl_record_eventi.configure(
            text=f"{self.manager.eventi_vinti} vinti - {eventi_persi} persi ({self.manager.eventi_tot} tot)"
        )

        analisi = self.manager.analisi_convenienza()
        colori_stato = {
            "positivo": self.ACCENT_GREEN,
            "leggero_negativo": self.ACCENT_PIP,
            "negativo": self.ACCENT_RED,
            "neutro": self.ACCENT_GOLD if self.manager.eventi_tot > 0 else self.TEXT_PRIMARY
        }
        self.lbl_verdetto.configure(text=analisi["stato"], fg=colori_stato[analisi["codice"]])

        diff = analisi["differenza"]
        segno = "+" if diff > 0 else ""
        self.lbl_dettaglio_shop.configure(
            text=f"Buste Eventi: {analisi['buste_vinte']} ({segno}{diff} vs shop)  |  Shop equiv.: {analisi['buste_shop']} buste + {analisi['golden_pack_shop']} Golden Pack"
        )

        for row in self.tree.get_children():
            self.tree.delete(row)

        for ev in self.manager.get_storico_eventi():
            gemme_vinte, buste_vinte, pip_vinti = self.manager.get_ricompensa_evento(ev["vittorie"])
            score_str = f"{ev['vittorie']} - {ev['sconfitte']}"
            esito_str = "Vinto (≥4V)" if ev["vittorie"] >= 4 else "Perso (<4V)"
            metodo_str = "Oro (2.500)" if ev["metodo"] == "oro" else "Gemme (375)"
            row_id = self.tree.insert(
                "", tk.END,
                values=(ev["data"], score_str, esito_str, metodo_str, f"+{gemme_vinte}", f"+{buste_vinte}", f"+{pip_vinti}"),
                tags=self._tag_colore_vittorie(ev["vittorie"])
            )
            self.mappa_eventi_tabella[row_id] = ev

    # =========================================================================
    # FINESTRE MODALI (CENTRATE SULLA FINESTRA PRINCIPALE)
    # =========================================================================
    def _apri_dialog_simulazione(self):
        """Finestra di simulazione Monte Carlo centrata sulla finestra principale."""
        sim_win = tk.Toplevel(self.root)
        sim_win.title("Simulatore Run Standard Event BO1")
        sim_win.geometry("820x590")
        sim_win.minsize(740, 520)
        sim_win.configure(bg=self.BG_MAIN)
        sim_win.transient(self.root)
        self._colora_barra_titolo(sim_win, self.BG_HEADER)

        top_bar = tk.Frame(sim_win, bg=self.BG_HEADER, highlightbackground=self.BORDER, highlightthickness=1, padx=16, pady=12)
        top_bar.pack(fill=tk.X)

        tk.Label(
            top_bar, text="SIMULATORE EVENTI BO1 (reinvestimento gemme automatico)",
            bg=self.BG_HEADER, fg=self.TEXT_PRIMARY, font=("Segoe UI", 12, "bold")
        ).pack(anchor="w", pady=(0, 8))

        controls = tk.Frame(top_bar, bg=self.BG_HEADER)
        controls.pack(fill=tk.X)

        var_modalita_sim = tk.StringVar(value="oro")
        var_quantita = tk.StringVar(value="45000")

        def aggiorna_default_input():
            if var_modalita_sim.get() == "oro":
                var_quantita.set("45000")
            else:
                var_quantita.set("20")
            entry_qta.focus_set()
            entry_qta.select_range(0, tk.END)

        tk.Radiobutton(
            controls, text="Oro Iniziale:", variable=var_modalita_sim, value="oro",
            command=aggiorna_default_input,
            bg=self.BG_HEADER, fg=self.ACCENT_GOLD, selectcolor=self.BG_CARD_ALT, activebackground=self.BG_HEADER,
            font=("Segoe UI", 9, "bold")
        ).pack(side=tk.LEFT)

        tk.Radiobutton(
            controls, text="N° Eventi:", variable=var_modalita_sim, value="eventi",
            command=aggiorna_default_input,
            bg=self.BG_HEADER, fg=self.ACCENT_GEM, selectcolor=self.BG_CARD_ALT, activebackground=self.BG_HEADER,
            font=("Segoe UI", 9, "bold")
        ).pack(side=tk.LEFT, padx=(6, 6))

        entry_qta = tk.Entry(
            controls, textvariable=var_quantita, width=9, font=("Segoe UI", 11, "bold"), justify="center",
            bg=self.BG_CARD_ALT, fg=self.TEXT_PRIMARY, insertbackground=self.TEXT_PRIMARY,
            relief="flat", highlightbackground=self.BORDER, highlightcolor=self.ACCENT_BLUE, highlightthickness=1
        )
        entry_qta.pack(side=tk.LEFT, padx=(2, 18), ipady=3)

        wr_iniziale = self.manager.calcola_winrate() if self.manager.eventi_tot > 0 else 55.0
        tk.Label(controls, text="Win Rate Partite (%):", bg=self.BG_HEADER, fg=self.TEXT_SECONDARY, font=("Segoe UI", 9, "bold")).pack(side=tk.LEFT)
        var_wr = tk.StringVar(value=str(wr_iniziale))
        entry_wr = tk.Entry(
            controls, textvariable=var_wr, width=7, font=("Segoe UI", 11, "bold"), justify="center",
            bg=self.BG_CARD_ALT, fg=self.TEXT_PRIMARY, insertbackground=self.TEXT_PRIMARY,
            relief="flat", highlightbackground=self.BORDER, highlightcolor=self.ACCENT_BLUE, highlightthickness=1
        )
        entry_wr.pack(side=tk.LEFT, padx=(6, 16), ipady=3)

        body = tk.Frame(sim_win, bg=self.BG_MAIN, padx=16, pady=12)
        body.pack(fill=tk.BOTH, expand=True)

        summary_card = tk.Frame(body, bg=self.BG_CARD, highlightbackground=self.BORDER, highlightthickness=1, padx=14, pady=12)
        summary_card.pack(fill=tk.X, pady=(0, 12))

        lbl_sim_risorse = tk.Label(
            summary_card,
            text="Buste: 0   |   Gemme rimaste: 0 (0 ingressi)   |   Play-In Pt: 0   |   Oro speso: 0",
            bg=self.BG_CARD, fg=self.TEXT_PRIMARY, font=("Segoe UI", 10, "bold")
        )
        lbl_sim_risorse.pack(anchor="w")

        lbl_sim_wr = tk.Label(
            summary_card,
            text="Run giocate: 0 (0 con Oro / 0 con Gemme)  •  Win Rate: 0.0% partite  •  0.0% eventi vinti",
            bg=self.BG_CARD, fg=self.TEXT_SECONDARY, font=("Segoe UI", 9)
        )
        lbl_sim_wr.pack(anchor="w", pady=(4, 6))

        lbl_sim_shop = tk.Label(
            summary_card,
            text="Inserisci l'Oro iniziale (es. 45000) o il N° di eventi e premi 'SIMULA'.",
            bg=self.BG_CARD, fg=self.ACCENT_BLUE, font=("Segoe UI", 10, "bold")
        )
        lbl_sim_shop.pack(anchor="w")

        lbl_sim_media = tk.Label(
            summary_card,
            text="Media su 500 simulazioni: —",
            bg=self.BG_CARD, fg=self.TEXT_SECONDARY, font=("Segoe UI", 9, "bold")
        )
        lbl_sim_media.pack(anchor="w", pady=(4, 0))

        table_frame = tk.Frame(body, bg=self.BG_CARD, highlightbackground=self.BORDER, highlightthickness=1)
        table_frame.pack(fill=tk.BOTH, expand=True)

        cols = ("run", "score", "esito", "ingresso", "gemme", "buste", "pip")
        tree_sim = ttk.Treeview(table_frame, columns=cols, show="headings", style="Dark.Treeview")
        self._configura_tag_colori_tabella(tree_sim)

        tree_sim.heading("run", text="Run #")
        tree_sim.heading("score", text="Risultato")
        tree_sim.heading("esito", text="Esito")
        tree_sim.heading("ingresso", text="Ingresso")
        tree_sim.heading("gemme", text="Gemme Vinte")
        tree_sim.heading("buste", text="Buste")
        tree_sim.heading("pip", text="Play-In Pt")

        for c in cols:
            tree_sim.column(c, anchor="center", width=100)

        sb = DarkScrollbar(
            table_frame, command=tree_sim.yview, width=10,
            track_color=self.BG_CARD, thumb_color="#353B48",
            hover_color="#525B6E", active_color=self.ACCENT_GEM
        )
        tree_sim.configure(yscrollcommand=sb.set)
        tree_sim.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        sb.pack(side=tk.RIGHT, fill=tk.Y, padx=(0, 2), pady=2)

        def esegui_simulazione(_event=None):
            mod = var_modalita_sim.get()
            try:
                qta = int(var_quantita.get().strip().replace(".", "").replace(",", ""))
                wr_input = float(var_wr.get().strip().replace(",", "."))
            except ValueError:
                self._mostra_popup_custom(sim_win, "Valori non validi", "Inserisci un numero intero valido e una percentuale.", tipo="errore")
                return

            if not (0.0 <= wr_input <= 100.0):
                self._mostra_popup_custom(sim_win, "Win Rate non valido", "Il Win Rate deve essere compreso tra 0% e 100%.", tipo="avviso")
                return

            if mod == "oro":
                if not (2500 <= qta <= 2000000):
                    self._mostra_popup_custom(sim_win, "Oro fuori intervallo", "Inserisci un budget iniziale compreso tra 2.500 e 2.000.000 Oro.", tipo="avviso")
                    return
                res = self.manager.simula_eventi(wr_input, oro_iniziale=qta, cicli_media=500)
            else:
                if not (1 <= qta <= 5000):
                    self._mostra_popup_custom(sim_win, "Eventi fuori intervallo", "Inserisci un numero di eventi compreso tra 1 e 5.000.", tipo="avviso")
                    return
                res = self.manager.simula_eventi(wr_input, num_eventi=qta, cicli_media=500)

            oro_speso_str = f"{res['oro_speso']:,}".replace(",", ".")
            oro_resto_txt = f" (resto: {res['oro_rimanente']:,})".replace(",", ".") if mod == "oro" and res["oro_rimanente"] > 0 else ""

            lbl_sim_risorse.configure(
                text=f"Buste: {res['tot_buste']}   |   Gemme rimaste: {res['saldo_gemme']} ({res['ingressi_extra']} ingressi)   |   Play-In Pt: {res['tot_pip']}   |   Oro speso: {oro_speso_str}{oro_resto_txt}"
            )

            lbl_sim_wr.configure(
                text=f"Run totali: {res['num_eventi']} ({res['ingressi_oro']} Oro + {res['ingressi_gemme']} Gemme)  •  Partite: {res['wr_reale_partite']}% ({res['vittorie_partite']}V-{res['sconfitte_partite']}S)  •  Eventi vinti: {res['wr_eventi']}% ({res['eventi_vinti']}/{res['num_eventi']})"
            )

            diff = res["differenza_buste"]
            segno_diff = "+" if diff > 0 else ""
            testo_shop = f"Paragone Shop (questa run): {res['tot_buste']} buste vs {res['buste_shop']} buste shop + {res['golden_pack_shop']} Golden Pack ({segno_diff}{diff} buste)"

            if diff > 0 or (diff == 0 and res["ingressi_extra"] > 0):
                colore_verdetto = self.ACCENT_GREEN
            elif diff == 0:
                colore_verdetto = self.ACCENT_GOLD
            else:
                colore_verdetto = self.ACCENT_RED

            lbl_sim_shop.configure(text=testo_shop, fg=colore_verdetto)

            m_diff = res["media_diff_buste"]
            segno_media = "+" if m_diff > 0 else ""
            colore_media = self.ACCENT_GREEN if m_diff > 0 else (self.ACCENT_GOLD if m_diff == 0 else self.ACCENT_RED)
            lbl_sim_media.configure(
                text=f"Media su {res['media_cicli']} simulazioni: {segno_media}{m_diff} buste vs shop  ({res['media_buste']} buste tot  •  ~{res['media_run']} run  •  ~{res['media_pip']} PIP  •  ~{res['media_gemme_rimaste']} gemme)",
                fg=colore_media
            )

            for r in tree_sim.get_children():
                tree_sim.delete(r)

            for run in res["storico"]:
                tree_sim.insert(
                    "", tk.END,
                    values=(
                        f"#{run['numero']}",
                        f"{run['vittorie']} - {run['sconfitte']}",
                        run["esito"],
                        run["metodo"],
                        f"+{run['gemme']}",
                        f"+{run['buste']}",
                        f"+{run['pip']}"
                    ),
                    tags=self._tag_colore_vittorie(run["vittorie"])
                )

        btn_run = tk.Button(
            controls, text="SIMULA", command=esegui_simulazione,
            bg=self.ACCENT_GREEN, fg="#0F172A", relief="flat", font=("Segoe UI", 9, "bold"), padx=18, pady=4, cursor="hand2"
        )
        btn_run.pack(side=tk.RIGHT)

        sim_win.bind("<Return>", esegui_simulazione)
        sim_win.bind("<Escape>", lambda _e: sim_win.destroy())
        self._centra_finestra(sim_win, self.root)
        entry_qta.focus_set()
        entry_qta.select_range(0, tk.END)

    def _apri_dialog_evento(self, evento_da_modificare=None):
        """Finestra modale rapida centrata sulla finestra principale."""
        is_modifica = evento_da_modificare is not None

        dialog = tk.Toplevel(self.root)
        dialog.title("Modifica Evento BO1" if is_modifica else "Nuovo Evento BO1")
        dialog.geometry("340x295")
        dialog.configure(bg=self.BG_CARD)
        dialog.resizable(False, False)
        dialog.transient(self.root)
        dialog.grab_set()
        self._colora_barra_titolo(dialog, self.BG_CARD)

        titolo_dialog = "MODIFICA RISULTATO EVENTO" if is_modifica else "REGISTRA RISULTATO EVENTO"
        tk.Label(dialog, text=titolo_dialog, bg=self.BG_CARD, fg=self.TEXT_PRIMARY, font=("Segoe UI", 11, "bold")).pack(pady=(16, 12))

        score_frame = tk.Frame(dialog, bg=self.BG_CARD)
        score_frame.pack(pady=6)

        tk.Label(score_frame, text="Vittorie (0-7)", bg=self.BG_CARD, fg=self.TEXT_SECONDARY, font=("Segoe UI", 9)).grid(row=0, column=0, padx=12)
        tk.Label(score_frame, text="Sconfitte (0-3)", bg=self.BG_CARD, fg=self.TEXT_SECONDARY, font=("Segoe UI", 9)).grid(row=0, column=1, padx=12)

        var_v = tk.StringVar(value=str(evento_da_modificare["vittorie"]) if is_modifica else "")
        var_s = tk.StringVar(value=str(evento_da_modificare["sconfitte"]) if is_modifica else "")

        entry_v = tk.Entry(
            score_frame, textvariable=var_v, width=6, font=("Segoe UI", 14, "bold"), justify="center",
            bg=self.BG_CARD_ALT, fg=self.TEXT_PRIMARY, insertbackground=self.TEXT_PRIMARY,
            relief="flat", highlightbackground=self.BORDER, highlightcolor=self.ACCENT_BLUE, highlightthickness=1
        )
        entry_v.grid(row=1, column=0, padx=12, pady=6, ipady=4)

        entry_s = tk.Entry(
            score_frame, textvariable=var_s, width=6, font=("Segoe UI", 14, "bold"), justify="center",
            bg=self.BG_CARD_ALT, fg=self.TEXT_PRIMARY, insertbackground=self.TEXT_PRIMARY,
            relief="flat", highlightbackground=self.BORDER, highlightcolor=self.ACCENT_BLUE, highlightthickness=1
        )
        entry_s.grid(row=1, column=1, padx=12, pady=6, ipady=4)

        tk.Label(dialog, text="Metodo di pagamento ingresso:", bg=self.BG_CARD, fg=self.TEXT_SECONDARY, font=("Segoe UI", 9)).pack(pady=(12, 4))

        if is_modifica:
            metodo_default = evento_da_modificare["metodo"]
        else:
            metodo_default = "gemme" if self.manager.saldo_gemme >= self.manager.costo_gemme else "oro"

        var_metodo = tk.StringVar(value=metodo_default)
        radio_frame = tk.Frame(dialog, bg=self.BG_CARD)
        radio_frame.pack()

        tk.Radiobutton(
            radio_frame, text="Oro (2.500)", variable=var_metodo, value="oro",
            bg=self.BG_CARD, fg=self.ACCENT_GOLD, selectcolor=self.BG_CARD_ALT, activebackground=self.BG_CARD, font=("Segoe UI", 10, "bold")
        ).pack(side=tk.LEFT, padx=10)

        tk.Radiobutton(
            radio_frame, text="Gemme (375)", variable=var_metodo, value="gemme",
            bg=self.BG_CARD, fg=self.ACCENT_GEM, selectcolor=self.BG_CARD_ALT, activebackground=self.BG_CARD, font=("Segoe UI", 10, "bold")
        ).pack(side=tk.LEFT, padx=10)

        def salva(_event=None):
            try:
                v = int(var_v.get().strip())
                s = int(var_s.get().strip())
            except ValueError:
                self._mostra_popup_custom(
                    dialog, "Dati mancanti",
                    "Inserisci numeri validi per Vittorie e Sconfitte.",
                    tipo="errore"
                )
                return

            if not (0 <= v <= 7 and 0 <= s <= 3) or (v == 7 and s == 3) or (v < 7 and s < 3):
                self._mostra_popup_custom(
                    dialog, "Score non valido",
                    "Un evento BO1 concluso deve avere 7 vittorie (con 0-2 sconfitte) oppure 3 sconfitte (con 0-6 vittorie).",
                    tipo="avviso"
                )
                return

            metodo = var_metodo.get()
            if not is_modifica and metodo == "gemme" and self.manager.saldo_gemme < self.manager.costo_gemme:
                procedi = self._mostra_popup_custom(
                    dialog, "Saldo gemme insufficiente",
                    f"Hai solo {self.manager.saldo_gemme} gemme vinte dagli eventi (servono 375).\nVuoi registrare comunque l'evento?",
                    tipo="avviso",
                    chiedi_conferma=True
                )
                if not procedi:
                    return

            if is_modifica:
                self.manager.modifica_evento(
                    evento_da_modificare["file"], evento_da_modificare["indice"], v, s, metodo
                )
            else:
                self.manager.aggiungi_evento(v, s, metodo)
                if self.manager.modalita == "lifetime":
                    self.manager.carica_lifetime()

            self.aggiorna_ui()
            dialog.destroy()

        dialog.bind("<Return>", salva)
        dialog.bind("<Escape>", lambda _e: dialog.destroy())

        testo_btn = "SALVA MODIFICHE" if is_modifica else "SALVA EVENTO"
        tk.Button(
            dialog, text=testo_btn, command=salva,
            bg=self.ACCENT_GREEN, fg="#0F172A", relief="flat", font=("Segoe UI", 10, "bold"), padx=20, pady=8, cursor="hand2"
        ).pack(pady=18)

        self._centra_finestra(dialog, self.root)
        entry_v.focus_set()

    def _colora_barra_titolo(self, finestra, hex_color="#181A1F"):
        """Colora la barra del titolo di Windows (funziona su Windows 10/11 senza librerie esterne)."""
        try:
            finestra.update()
            hwnd = ctypes.windll.user32.GetParent(finestra.winfo_id())
            if hwnd == 0:
                hwnd = finestra.winfo_id()

            dark_mode = ctypes.c_int(1)
            ctypes.windll.dwmapi.DwmSetWindowAttribute(
                hwnd, 20, ctypes.byref(dark_mode), ctypes.sizeof(dark_mode)
            )

            r = int(hex_color[1:3], 16)
            g = int(hex_color[3:5], 16)
            b = int(hex_color[5:7], 16)
            bgr_color = ctypes.c_int((b << 16) | (g << 8) | r)
            ctypes.windll.dwmapi.DwmSetWindowAttribute(
                hwnd, 35, ctypes.byref(bgr_color), ctypes.sizeof(bgr_color)
            )
        except Exception:
            pass


if __name__ == "__main__":
    _imposta_app_id_windows()
    root = tk.Tk()
    app = MTGAEventApp(root)
    root.mainloop()