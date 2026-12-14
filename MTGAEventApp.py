import ctypes
import os
import struct
import sys
import tempfile
import threading
import tkinter as tk

import UIKit as ui
from EventManager import EventMenager
from UIKit import Tema, font, px


def _imposta_app_id_windows():
    """Separa l'app dal processo python.exe così Windows mostra l'icona personalizzata nella taskbar."""
    try:
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("mtga.standard.event.manager.1")
    except Exception:
        pass


# Impedisce che l'import dal log e la UI scrivano insieme sui file degli eventi
_LOCK_DATI = threading.Lock()


class _LettoreLog(EventMenager):
    """Manager separato che analizza Player.log in un thread, così la finestra non si blocca."""

    def aggiungi_evento(self, *args, **kwargs):
        with _LOCK_DATI:
            super().aggiungi_evento(*args, **kwargs)

    def _ricarica_vista_attiva(self):
        """I totali li ricarica la UI sul proprio manager."""


class SchedaWinrate(ui.Scheda):
    """Due anelli: win rate delle partite e degli eventi."""

    def __init__(self, parent, anim):
        super().__init__(parent, anim, height=px(132), width=px(470))
        self._d = px(92)
        self.partite = self._crea("Partite")
        self.eventi = self._crea("Eventi vinti")

    def _crea(self, titolo):
        return {
            "anello": ui.Anello(self, self._d, px(8), Tema.SCHEDA),
            "perc": self.create_text(0, 0, font=font(18, True), fill=Tema.TESTO, text="0%"),
            "titolo": self.create_text(0, 0, font=font(14, True), fill=Tema.TESTO, text=titolo, anchor="w"),
            "riga1": self.create_text(0, 0, font=font(13), fill=Tema.TESTO_2, anchor="w"),
            "riga2": self.create_text(0, 0, font=font(12), fill=Tema.TESTO_3, anchor="w"),
            "valore": 0.0,
        }

    def disponi(self, w, h):
        for i, g in enumerate((self.partite, self.eventi)):
            x = px(20) + i * (w - px(20)) // 2
            self.coords(g["anello"].item, x, (h - self._d) // 2)
            self.coords(g["perc"], x + self._d // 2, h // 2)
            xt = x + self._d + px(16)
            self.coords(g["titolo"], xt, h // 2 - px(22))
            self.coords(g["riga1"], xt, h // 2 + px(1))
            self.coords(g["riga2"], xt, h // 2 + px(22))

    def imposta(self, gruppo, valore, colore, riga1, riga2):
        self.itemconfigure(gruppo["riga1"], text=riga1)
        self.itemconfigure(gruppo["riga2"], text=riga2)
        partenza = gruppo["valore"]

        def passo(t):
            v = gruppo["valore"] = partenza + (valore - partenza) * t
            gruppo["anello"].disegna(v / 100, colore)
            self.itemconfigure(gruppo["perc"], text=f"{v:.1f}%", fill=colore)

        self.anima(gruppo["perc"], 750, passo, ease=ui.esci_quinto)


class SchedaShop(ui.Scheda):
    """Confronto a barre tra buste vinte e buste acquistabili nello shop."""

    def __init__(self, parent, anim):
        super().__init__(parent, anim, height=px(132), width=px(440))
        self._verdetto = self.create_text(px(20), px(28), font=font(15, True), fill=Tema.TESTO, anchor="w")
        self._barre = []
        for i, nome in enumerate(("Eventi", "Shop")):
            y = px(66) + i * px(32)
            self.create_text(px(20), y, text=nome, font=font(13), fill=Tema.TESTO_2, anchor="w")
            barra = ui.Rettangolo(self, px(5), Tema.BUSTA if i == 0 else "#56637F", Tema.SCHEDA)
            barra.mostra(False)
            self._barre.append({
                "y": y, "barra": barra, "t": 0.0,
                "testo": self.create_text(0, y, font=font(13, True), fill=Tema.TESTO, anchor="w"),
            })
        self._spazio = px(200)

    def disponi(self, w, _h):
        # Le barre occupano ciò che resta dopo il testo più lungo
        estremi = [self.bbox(b["testo"]) for b in self._barre]
        testo = max((e[2] - e[0] for e in estremi if e), default=0)
        self._spazio = max(px(40), w - px(76) - px(10) - testo - px(20))
        for b in self._barre:
            self._disegna_barra(b)

    def _disegna_barra(self, b):
        x = px(76)
        lungo = self._spazio * b["t"]
        visibile = lungo >= px(3)
        lungo = max(px(10), lungo)
        b["barra"].mostra(visibile)
        b["barra"].posiziona(x, b["y"] - px(5), lungo, px(10))
        self.coords(b["testo"], x + (lungo + px(10) if visibile else 0), b["y"])

    def imposta(self, analisi, colore):
        self.itemconfigure(self._verdetto, text=analisi["stato"], fill=colore)
        diff = analisi["differenza"]
        vinte, shop, golden = analisi["buste_vinte"], analisi["buste_shop"], analisi["golden_pack_shop"]
        testi = (
            f"{vinte} buste ({'+' if diff > 0 else ''}{diff})",
            f"{shop} buste" + (f" + {golden} Golden Pack" if golden else ""),
        )
        massimo = max(vinte, shop, 1)
        for b, testo in zip(self._barre, testi):
            self.itemconfigure(b["testo"], text=testo)
        self.disponi(self.winfo_width(), self.winfo_height())
        for b, valore in zip(self._barre, (vinte, shop)):
            self._anima_barra(b, valore / massimo)

    def _anima_barra(self, b, arrivo):
        partenza = b["t"]

        def passo(t):
            b["t"] = partenza + (arrivo - partenza) * t
            self._disegna_barra(b)

        self.anima(f"barra{b['y']}", 750, passo, ease=ui.esci_quinto)


class MTGAEventApp:
    COLONNE = [
        ("Data", 1.1, "w", "testo"),
        ("Score", 2.1, "w", "score"),
        ("Esito", 0.9, "w", "testo"),
        ("Ingresso", 1.2, "w", "testo"),
        ("Gemme", 0.8, "e", "testo"),
        ("Buste", 0.8, "e", "testo"),
        ("Play-In", 0.8, "e", "testo"),
    ]

    def __init__(self, root):
        self.root = root
        ui.inizializza(root)
        self.anim = ui.Animatore(root)
        self.root.title("MTGA Standard Event BO1 — Economy Manager")
        self.root.configure(bg=Tema.SFONDO)
        self.root.attributes("-alpha", 0.0)
        w = min(px(1120), root.winfo_screenwidth() - px(40))
        h = min(px(740), root.winfo_screenheight() - px(100))
        x, y = (root.winfo_screenwidth() - w) // 2, max(0, (root.winfo_screenheight() - h) // 2 - px(30))
        self.root.geometry(f"{w}x{h}+{x}+{y}")
        self.root.minsize(min(w, px(1000)), min(h, px(630)))

        self._imposta_logo_finestra()

        self.manager = EventMenager()
        self.lettore_log = _LettoreLog()
        self.eventi = []
        self.auto_log_attivo = True
        self._timer_log = None
        self._lettura_in_corso = False
        self._import_manuale_in_attesa = False

        self._costruisci_interfaccia()
        ui.colora_barra_titolo(self.root, Tema.SFONDO)
        self.root.update_idletasks()
        self.aggiorna_ui(cascata=True)
        self.anim.avvia("ingresso", 260, lambda t: self.root.attributes("-alpha", t))

        # Avvia il controllo automatico silenzioso sui log di MTGA
        self._timer_log = self.root.after(1500, self._ciclo_auto_log)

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

    # =========================================================================
    # INTERFACCIA PRINCIPALE
    # =========================================================================
    def _costruisci_interfaccia(self):
        corpo = tk.Frame(self.root, bg=Tema.SFONDO, padx=px(22), pady=px(18))
        corpo.pack(fill=tk.BOTH, expand=True)

        # --- Intestazione ---
        testata = tk.Frame(corpo, bg=Tema.SFONDO)
        testata.pack(fill=tk.X, pady=(0, px(16)))
        tk.Label(
            testata, text="Standard Event BO1", bg=Tema.SFONDO, fg=Tema.TESTO, font=font(22, True), padx=0
        ).pack(side=tk.LEFT)
        self.segmento_vista = ui.Segmento(
            testata, self.anim, [("mese", "Mese corrente"), ("lifetime", "Lifetime")], "mese",
            command=self._cambia_vista, larghezza=118
        )
        self.segmento_vista.pack(side=tk.LEFT, padx=(px(22), 0))
        ui.Bottone(
            testata, self.anim, "+  Aggiungi evento", self._apri_dialog_evento, stile="primario"
        ).pack(side=tk.RIGHT)
        ui.Bottone(
            testata, self.anim, "Simula run", self._apri_dialog_simulazione
        ).pack(side=tk.RIGHT, padx=(0, px(10)))

        # --- Risorse ---
        fila = tk.Frame(corpo, bg=Tema.SFONDO)
        fila.pack(fill=tk.X, pady=(0, px(12)))
        self.risorse = self._crea_riquadri(fila, (
            ("oro", "oro", "Oro speso", Tema.ORO),
            ("gemme", "gemme", "Saldo gemme", Tema.GEMMA),
            ("ingressi", "ingressi", "Ingressi in gemme", Tema.VERDE),
            ("buste", "buste", "Buste vinte", Tema.BUSTA),
            ("pip", "pip", "Play-In Point", Tema.PIP),
        ))

        # --- Analisi ---
        analisi = tk.Frame(corpo, bg=Tema.SFONDO)
        analisi.pack(fill=tk.X, pady=(0, px(12)))
        analisi.columnconfigure((0, 1), weight=1, uniform="analisi")
        self.scheda_wr = SchedaWinrate(analisi, self.anim)
        self.scheda_wr.grid(row=0, column=0, sticky="nsew", padx=(0, px(6)))
        self.scheda_shop = SchedaShop(analisi, self.anim)
        self.scheda_shop.grid(row=0, column=1, sticky="nsew", padx=(px(6), 0))

        # --- Storico ---
        storico = ui.Scheda(corpo, self.anim)
        storico.pack(fill=tk.BOTH, expand=True)
        barra = tk.Frame(storico, bg=Tema.SCHEDA)
        barra.pack(fill=tk.X, padx=px(18), pady=(px(12), px(6)))
        tk.Label(barra, text="Storico run", bg=Tema.SCHEDA, fg=Tema.TESTO, font=font(15, True), padx=0).pack(side=tk.LEFT)
        self.lbl_conteggio = tk.Label(barra, bg=Tema.SCHEDA, fg=Tema.TESTO_3, font=font(13))
        self.lbl_conteggio.pack(side=tk.LEFT, padx=(px(6), 0))

        self.btn_importa = ui.Bottone(
            barra, self.anim, "Importa da log", self._importa_log_manuale,
            sfondo=Tema.SCHEDA, altezza=32, dim=12, margine=13
        )
        self.btn_importa.pack(side=tk.RIGHT)
        ui.Interruttore(
            barra, self.anim, "Auto-log MTGA", True, self._imposta_auto_log
        ).pack(side=tk.RIGHT, padx=px(16))

        self.azioni_riga = tk.Frame(barra, bg=Tema.SCHEDA)
        self.btn_modifica = ui.Bottone(
            self.azioni_riga, self.anim, "Modifica", self._modifica_selezionato,
            sfondo=Tema.SCHEDA, altezza=32, dim=12, margine=13
        )
        self.btn_modifica.pack(side=tk.LEFT, padx=(0, px(8)))
        self.btn_elimina = ui.Bottone(
            self.azioni_riga, self.anim, "Elimina", self._elimina_selezionato, stile="pericolo",
            sfondo=Tema.SCHEDA, altezza=32, dim=12, margine=13
        )
        self.btn_elimina.pack(side=tk.LEFT)

        self.tabella = ui.Tabella(
            storico, self.anim, self.COLONNE,
            vuoto="Nessuna run in questo periodo.\nAggiungi un evento o importalo dal log di MTG Arena.",
            al_cambio=self._su_selezione, al_doppio=self._modifica_selezionato, al_canc=self._elimina_selezionato
        )
        self.tabella.pack(fill=tk.BOTH, expand=True, padx=px(6), pady=(0, px(10)))
        self.avviso = ui.Avviso(storico, self.anim)

    def _crea_riquadri(self, fila, definizioni):
        riquadri = {}
        for i, (chiave, tipo, titolo, colore) in enumerate(definizioni):
            fila.columnconfigure(i, weight=1, uniform="riquadri")
            r = ui.Riquadro(fila, self.anim, tipo, titolo, colore)
            r.grid(row=0, column=i, sticky="nsew", padx=(0 if i == 0 else px(10), 0))
            riquadri[chiave] = r
        return riquadri

    def _cambia_vista(self, vista):
        with _LOCK_DATI:
            if vista == "mese":
                self.manager.carica_mese_corrente()
            else:
                self.manager.carica_lifetime()
        self.aggiorna_ui(cascata=True)

    @staticmethod
    def _riga_tabella(prima_cella, vittorie, sconfitte, metodo, gemme, buste, pip):
        if vittorie >= 6:
            colore = Tema.ORO
        elif vittorie >= 4:
            colore = Tema.VERDE
        else:
            colore = Tema.ROSSO

        def premio(valore, colore_premio):
            return (f"+{valore}", colore_premio) if valore else ("–", Tema.TESTO_3)

        return {
            "v": vittorie, "s": sconfitte,
            "celle": [
                (prima_cella, Tema.TESTO),
                (f"{vittorie} – {sconfitte}", Tema.TESTO),
                ("Vinto" if vittorie >= 4 else "Perso", colore),
                (metodo, Tema.TESTO_2),
                premio(gemme, Tema.GEMMA),
                premio(buste, Tema.BUSTA),
                premio(pip, Tema.PIP),
            ],
        }

    def aggiorna_ui(self, cascata=False, mantieni_selezione=False):
        """Sincronizza tutti i widget della grafica con i dati calcolati dal Manager."""
        m = self.manager
        selezionato = self._evento_selezionato() if mantieni_selezione else None

        self.risorse["oro"].imposta(m.spesa_tot_oro)
        self.risorse["gemme"].imposta(m.saldo_gemme)
        self.risorse["ingressi"].imposta(m.calcola_eventi_in_gemme())
        self.risorse["buste"].imposta(m.tot_buste)
        self.risorse["pip"].imposta(m.tot_pip)

        wr, wr_ev = m.calcola_winrate(), m.calcola_winrate_eventi()
        if m.eventi_tot == 0:
            colore_wr = colore_ev = Tema.TESTO
        else:
            colore_wr = Tema.VERDE if wr >= 55 else (Tema.ORO if wr >= 52 else Tema.ROSSO)
            colore_ev = Tema.VERDE if wr_ev >= 50 else Tema.ROSSO
        self.scheda_wr.imposta(
            self.scheda_wr.partite, wr, colore_wr,
            f"{m.vittorie_tot}V – {m.sconfitte_tot}S", "obiettivo oltre 52%"
        )
        self.scheda_wr.imposta(
            self.scheda_wr.eventi, wr_ev, colore_ev,
            f"{m.eventi_vinti} su {m.eventi_tot}", "da 4 vittorie in su"
        )

        analisi = m.analisi_convenienza()
        self.scheda_shop.imposta(analisi, {
            "positivo": Tema.VERDE,
            "leggero_negativo": Tema.PIP,
            "negativo": Tema.ROSSO,
            "neutro": Tema.ORO if m.eventi_tot > 0 else Tema.TESTO_2,
        }[analisi["codice"]])

        with _LOCK_DATI:
            self.eventi = m.get_storico_eventi()
        self.lbl_conteggio.configure(text=str(len(self.eventi)) if self.eventi else "")
        self.tabella.imposta_righe(
            [
                self._riga_tabella(
                    ev["data"], ev["vittorie"], ev["sconfitte"],
                    "Oro (2.500)" if ev["metodo"] == "oro" else "Gemme (375)",
                    *m.get_ricompensa_evento(ev["vittorie"])
                ) for ev in self.eventi
            ],
            cascata=cascata,
            selezionata=self._indice_evento(selezionato)
        )

    # =========================================================================
    # GESTIONE LOG MTGA (AUTOMATICA E MANUALE)
    # =========================================================================
    def _imposta_auto_log(self, attivo):
        self.auto_log_attivo = attivo
        if self._timer_log:
            self.root.after_cancel(self._timer_log)
            self._timer_log = None
        if attivo:
            self._ciclo_auto_log(prima_esecuzione=True)

    def _ciclo_auto_log(self, prima_esecuzione=False):
        """Controlla silenziosamente ogni 5 secondi se ci sono nuove run concluse nel log di MTGA."""
        self._timer_log = None
        if not self.auto_log_attivo:
            return
        self._leggi_log(solo_nuove=not prima_esecuzione, al_termine=self._fine_auto_log)
        self._timer_log = self.root.after(5000, self._ciclo_auto_log)

    def _fine_auto_log(self, risultato):
        if risultato["importati"] > 0:
            self.avviso.mostra(risultato["messaggio"])

    def _importa_log_manuale(self):
        if self._import_manuale_in_attesa:
            return
        self._import_manuale_in_attesa = True
        self.btn_importa.configura(testo="Leggo il log…", attivo=False)
        self._avvia_import_manuale()

    def _avvia_import_manuale(self):
        if not self._leggi_log(solo_nuove=False, al_termine=self._fine_import_manuale):
            # È già in corso la lettura automatica: riprova appena finisce
            self.root.after(100, self._avvia_import_manuale)

    def _fine_import_manuale(self, risultato):
        self._import_manuale_in_attesa = False
        self.btn_importa.configura(testo="Importa da log", attivo=True)
        if risultato["stato"] in ("file_non_trovato", "log_disabilitati"):
            self._mostra_popup_custom(self.root, "Configurazione log MTGA", risultato["messaggio"], tipo="avviso")
        elif risultato["stato"] == "errore":
            self._mostra_popup_custom(self.root, "Log MTGA", risultato["messaggio"], tipo="errore")
        elif risultato["importati"] > 0:
            self.avviso.mostra(risultato["messaggio"])
        else:
            self.avviso.mostra("Nessuna nuova run conclusa nel log di MTGA", Tema.GEMMA)

    def _leggi_log(self, solo_nuove, al_termine):
        """Legge il log in un thread. Restituisce False se una lettura è già in corso."""
        if self._lettura_in_corso:
            return False
        self._lettura_in_corso = True

        def finito(risultato, errore):
            self._lettura_in_corso = False
            if errore is not None:
                risultato = {
                    "stato": "errore", "importati": 0,
                    "messaggio": f"Impossibile importare dal log di MTGA:\n{errore}"
                }
            if risultato["importati"] > 0:
                self.manager._ricarica_vista_attiva()
                self.aggiorna_ui(mantieni_selezione=True)
            al_termine(risultato)

        # Thread non daemon: se chiudi l'app durante un import, la scrittura viene completata
        ui.esegui_in_background(
            self.root,
            lambda: self.lettore_log.sincronizza_da_log_mtga(solo_nuove_modifiche=solo_nuove),
            finito, daemon=False
        )
        return True

    # =========================================================================
    # AZIONI SULLO STORICO
    # =========================================================================
    def _evento_selezionato(self):
        i = self.tabella.selezionata
        return self.eventi[i] if i is not None and i < len(self.eventi) else None

    def _indice_evento(self, evento):
        if evento is None:
            return None
        return next(
            (i for i, e in enumerate(self.eventi) if (e["file"], e["indice"]) == (evento["file"], evento["indice"])),
            None
        )

    def _su_selezione(self, indice):
        if indice is None:
            self.azioni_riga.pack_forget()
        elif not self.azioni_riga.winfo_manager():
            self.azioni_riga.pack(side=tk.RIGHT)
            self.btn_modifica.appari()
            self.btn_elimina.appari()

    def _modifica_selezionato(self):
        evento = self._evento_selezionato()
        if evento:
            self._apri_dialog_evento(evento_da_modificare=evento)

    def _elimina_selezionato(self):
        evento = self._evento_selezionato()
        if not evento:
            return
        conferma = self._mostra_popup_custom(
            self.root, "Elimina evento",
            f"Vuoi eliminare definitivamente l'evento del {evento['data']} "
            f"({evento['vittorie']}V – {evento['sconfitte']}S)?",
            tipo="errore", chiedi_conferma=True, testo_conferma="Elimina"
        )
        if conferma:
            with _LOCK_DATI:
                self.manager.elimina_evento(evento["file"], evento["indice"])
            self.aggiorna_ui()
            self.avviso.mostra("Evento eliminato", Tema.ROSSO)

    # =========================================================================
    # FINESTRE
    # =========================================================================
    def _mostra_popup_custom(self, parent, titolo, messaggio, tipo="info", chiedi_conferma=False, testo_conferma="Conferma"):
        """Messaggio centrato sulla finestra genitore. Restituisce True se confermato."""
        risposta = {"valore": False}
        popup = ui.Finestra(parent, self.anim, titolo, sfondo=Tema.SCHEDA)
        popup.resizable(False, False)

        corpo = tk.Frame(popup, bg=Tema.SCHEDA, padx=px(24), pady=px(20))
        corpo.pack(fill=tk.BOTH, expand=True)
        colore = {"errore": Tema.ROSSO, "avviso": Tema.ORO}.get(tipo, Tema.GEMMA)
        tk.Label(corpo, text=titolo, bg=Tema.SCHEDA, fg=colore, font=font(16, True), padx=0).pack(anchor="w")
        tk.Label(
            corpo, text=messaggio, bg=Tema.SCHEDA, fg=Tema.TESTO, font=font(13),
            justify="left", wraplength=px(400), padx=0
        ).pack(anchor="w", pady=(px(8), px(20)))

        def rispondi(valore):
            if not popup.in_chiusura:
                risposta["valore"] = valore
                popup.chiudi()

        fila = tk.Frame(corpo, bg=Tema.SCHEDA)
        fila.pack(anchor="e")
        if chiedi_conferma:
            ui.Bottone(
                fila, self.anim, "Annulla", lambda: rispondi(False), sfondo=Tema.SCHEDA
            ).pack(side=tk.LEFT, padx=(0, px(8)))
        btn_ok = ui.Bottone(
            fila, self.anim, testo_conferma if chiedi_conferma else "OK", lambda: rispondi(True),
            stile="pericolo" if chiedi_conferma and tipo == "errore" else "primario", sfondo=Tema.SCHEDA
        )
        btn_ok.pack(side=tk.LEFT)

        popup.bind("<Return>", lambda _e: rispondi(True))
        popup.apri(btn_ok)
        parent.wait_window(popup)
        return risposta["valore"]

    def _apri_dialog_evento(self, evento_da_modificare=None):
        """Registra o modifica una run: si sceglie con un click oppure con i tasti numerici e Tab."""
        is_modifica = evento_da_modificare is not None
        titolo = "Modifica evento" if is_modifica else "Nuovo evento"
        dialog = ui.Finestra(self.root, self.anim, titolo, sfondo=Tema.SCHEDA)
        dialog.resizable(False, False)
        corpo = tk.Frame(dialog, bg=Tema.SCHEDA, padx=px(26), pady=px(22))
        corpo.pack(fill=tk.BOTH, expand=True)

        def etichetta(testo, sopra=0):
            tk.Label(
                corpo, text=testo, bg=Tema.SCHEDA, fg=Tema.TESTO_2, font=font(13), padx=0
            ).pack(anchor="w", pady=(px(sopra), px(6)))

        tk.Label(corpo, text=titolo, bg=Tema.SCHEDA, fg=Tema.TESTO, font=font(18, True), padx=0).pack(
            anchor="w", pady=(0, px(16)))

        def sconfitte_impossibili(v):
            # Un evento finisce a 7 vittorie (0-2 sconfitte) oppure a 3 sconfitte
            return () if v is None else ((3,) if v == 7 else (0, 1, 2))

        def cambia_vittorie(v):
            s = sel_s.valore
            if v < 7:
                s = 3
            elif s == 3:
                s = None
            sel_s.imposta(s, disabilitate=sconfitte_impossibili(v))
            aggiorna_premio()

        def cambia_sconfitte(s):
            if s < 3 and sel_v.valore is None:
                sel_v.imposta(7)
                sel_s.imposta(s, disabilitate=sconfitte_impossibili(7))
            aggiorna_premio()

        v0 = evento_da_modificare["vittorie"] if is_modifica else None
        s0 = evento_da_modificare["sconfitte"] if is_modifica else None
        etichetta("Vittorie")
        sel_v = ui.Segmento(
            corpo, self.anim, [(i, str(i)) for i in range(8)], v0, cambia_vittorie,
            sfondo=Tema.SCHEDA, larghezza=44, altezza=44, dim=16, cifre=True,
            colori={i: Tema.ORO if i >= 6 else (Tema.VERDE if i >= 4 else Tema.ROSSO) for i in range(8)}
        )
        sel_v.pack(anchor="w")
        etichetta("Sconfitte", 14)
        sel_s = ui.Segmento(
            corpo, self.anim, [(i, str(i)) for i in range(4)], s0, cambia_sconfitte,
            sfondo=Tema.SCHEDA, larghezza=44, altezza=44, dim=16, cifre=True
        )
        sel_s.imposta(s0, disabilitate=sconfitte_impossibili(v0))
        sel_s.pack(anchor="w")

        if is_modifica:
            metodo_default = evento_da_modificare["metodo"]
        else:
            metodo_default = "gemme" if self.manager.saldo_gemme >= self.manager.costo_gemme else "oro"
        etichetta("Ingresso pagato con", 14)
        sel_metodo = ui.Segmento(
            corpo, self.anim, [("oro", "Oro (2.500)"), ("gemme", "Gemme (375)")], metodo_default,
            sfondo=Tema.SCHEDA, larghezza=130, colori={"oro": Tema.ORO, "gemme": Tema.GEMMA}
        )
        sel_metodo.pack(anchor="w")

        lbl_premio = tk.Label(corpo, bg=Tema.SCHEDA, font=font(13), padx=0)
        lbl_premio.pack(anchor="w", pady=(px(18), px(18)))

        def aggiorna_premio():
            if sel_v.valore is None:
                lbl_premio.configure(text="Scegli il risultato per vedere il premio.", fg=Tema.TESTO_3)
                return
            gemme, buste, pip = self.manager.get_ricompensa_evento(sel_v.valore)
            parti = [f"{gemme} gemme"]
            if buste:
                parti.append("1 busta" if buste == 1 else f"{buste} buste")
            if pip:
                parti.append(f"{pip} Play-In Point")
            lbl_premio.configure(text="Premio: " + ", ".join(parti), fg=Tema.TESTO)

        def salva(_event=None):
            if dialog.in_chiusura:
                return
            v, s, metodo = sel_v.valore, sel_s.valore, sel_metodo.valore
            if v is None or s is None:
                self._mostra_popup_custom(
                    dialog, "Risultato incompleto", "Scegli sia le vittorie sia le sconfitte.", tipo="avviso")
                return
            if not is_modifica and metodo == "gemme" and self.manager.saldo_gemme < self.manager.costo_gemme:
                if not self._mostra_popup_custom(
                    dialog, "Saldo gemme insufficiente",
                    f"Hai solo {self.manager.saldo_gemme} gemme vinte dagli eventi (servono 375).\n"
                    "Vuoi registrare comunque l'evento?",
                    tipo="avviso", chiedi_conferma=True, testo_conferma="Registra"
                ):
                    return

            with _LOCK_DATI:
                if is_modifica:
                    self.manager.modifica_evento(
                        evento_da_modificare["file"], evento_da_modificare["indice"], v, s, metodo)
                else:
                    self.manager.aggiungi_evento(v, s, metodo)
            self.aggiorna_ui()
            indice = self._indice_evento(evento_da_modificare) if is_modifica else 0
            if indice is not None and self.eventi:
                self.tabella.evidenzia(indice)
            self.avviso.mostra("Modifiche salvate" if is_modifica else "Evento salvato")
            dialog.chiudi()

        fila = tk.Frame(corpo, bg=Tema.SCHEDA)
        fila.pack(fill=tk.X)
        ui.Bottone(
            fila, self.anim, "Salva modifiche" if is_modifica else "Salva evento", salva,
            stile="primario", sfondo=Tema.SCHEDA
        ).pack(side=tk.RIGHT)
        ui.Bottone(fila, self.anim, "Annulla", dialog.chiudi, sfondo=Tema.SCHEDA).pack(side=tk.RIGHT, padx=px(8))

        aggiorna_premio()
        dialog.bind("<Return>", salva)
        dialog.apri(sel_v)

    def _apri_dialog_simulazione(self):
        """Simulatore Monte Carlo con reinvestimento automatico delle gemme."""
        sim = ui.Finestra(self.root, self.anim, "Simulatore Standard Event BO1", modale=False)
        sim.minsize(px(800), px(560))
        corpo = tk.Frame(sim, bg=Tema.SFONDO, padx=px(20), pady=px(18))
        corpo.pack(fill=tk.BOTH, expand=True)

        comandi = tk.Frame(corpo, bg=Tema.SFONDO)
        comandi.pack(fill=tk.X, pady=(0, px(14)))
        var_quantita = tk.StringVar(sim, value="45000")
        wr_iniziale = self.manager.calcola_winrate() if self.manager.eventi_tot > 0 else 55.0
        var_wr = tk.StringVar(sim, value=str(wr_iniziale))

        def cambia_modo(modo):
            var_quantita.set("45000" if modo == "oro" else "20")
            campo_qta.seleziona()

        sel_modo = ui.Segmento(
            comandi, self.anim, [("oro", "Oro iniziale"), ("eventi", "N° eventi")], "oro", cambia_modo,
            larghezza=104, colori={"oro": Tema.ORO, "eventi": Tema.GEMMA}
        )
        sel_modo.pack(side=tk.LEFT)
        campo_qta = ui.Campo(comandi, self.anim, var_quantita, 104, Tema.SFONDO)
        campo_qta.pack(side=tk.LEFT, padx=(px(10), px(24)))
        tk.Label(
            comandi, text="Win rate partite (%)", bg=Tema.SFONDO, fg=Tema.TESTO_2, font=font(13)
        ).pack(side=tk.LEFT, padx=(0, px(8)))
        ui.Campo(comandi, self.anim, var_wr, 76, Tema.SFONDO).pack(side=tk.LEFT)

        fila = tk.Frame(corpo, bg=Tema.SFONDO)
        fila.pack(fill=tk.X, pady=(0, px(10)))
        riquadri = self._crea_riquadri(fila, (
            ("buste", "buste", "Buste", Tema.BUSTA),
            ("gemme", "gemme", "Gemme rimaste", Tema.GEMMA),
            ("pip", "pip", "Play-In Point", Tema.PIP),
            ("oro", "oro", "Oro speso", Tema.ORO),
        ))

        riepilogo = ui.Scheda(corpo, self.anim, height=px(98))
        riepilogo.pack(fill=tk.X, pady=(0, px(10)))
        riga_shop = riepilogo.create_text(
            px(18), px(24), anchor="w", font=font(14, True), fill=Tema.TESTO,
            text="Scegli oro o numero di eventi, poi premi Simula."
        )
        riga_media = riepilogo.create_text(
            px(18), px(50), anchor="w", font=font(13), fill=Tema.TESTO_2,
            text="Il risultato è confrontato con la media di 500 simulazioni."
        )
        riga_run = riepilogo.create_text(
            px(18), px(74), anchor="w", font=font(13), fill=Tema.TESTO_2,
            text="Le gemme vinte vengono reinvestite in nuovi ingressi."
        )

        scheda = ui.Scheda(corpo, self.anim)
        scheda.pack(fill=tk.BOTH, expand=True)
        tabella = ui.Tabella(
            scheda, self.anim, [("Run", 0.8, "w", "testo")] + self.COLONNE[1:],
            vuoto="Le run simulate compariranno qui."
        )
        tabella.pack(fill=tk.BOTH, expand=True, padx=px(6), pady=px(8))
        stato = {"occupato": False}

        def esegui(_event=None):
            if stato["occupato"] or sim.in_chiusura:
                return
            try:
                qta = int(var_quantita.get().strip().replace(".", "").replace(",", ""))
                wr = float(var_wr.get().strip().replace(",", "."))
            except ValueError:
                self._mostra_popup_custom(
                    sim, "Valori non validi", "Inserisci un numero intero valido e una percentuale.", tipo="errore")
                return
            if not (0.0 <= wr <= 100.0):
                self._mostra_popup_custom(
                    sim, "Win rate non valido", "Il win rate deve essere compreso tra 0% e 100%.", tipo="avviso")
                return
            modo = sel_modo.valore
            if modo == "oro":
                if not (2500 <= qta <= 2000000):
                    self._mostra_popup_custom(
                        sim, "Oro fuori intervallo",
                        "Inserisci un budget iniziale compreso tra 2.500 e 2.000.000 Oro.", tipo="avviso")
                    return
                parametri = {"oro_iniziale": qta}
            else:
                if not (1 <= qta <= 5000):
                    self._mostra_popup_custom(
                        sim, "Eventi fuori intervallo",
                        "Inserisci un numero di eventi compreso tra 1 e 5.000.", tipo="avviso")
                    return
                parametri = {"num_eventi": qta}

            stato["occupato"] = True
            btn_simula.configura(testo="Simulo…", attivo=False)
            ui.esegui_in_background(
                sim, lambda: self.manager.simula_eventi(wr, cicli_media=500, **parametri), mostra)

        def mostra(res, errore):
            stato["occupato"] = False
            btn_simula.configura(testo="Simula", attivo=True)
            if errore is not None:
                self._mostra_popup_custom(sim, "Simulazione non riuscita", str(errore), tipo="errore")
                return

            riquadri["buste"].imposta(res["tot_buste"])
            riquadri["gemme"].imposta(res["saldo_gemme"])
            riquadri["pip"].imposta(res["tot_pip"])
            riquadri["oro"].imposta(res["oro_speso"])

            diff = res["differenza_buste"]
            if diff > 0 or (diff == 0 and res["ingressi_extra"] > 0):
                colore = Tema.VERDE
            else:
                colore = Tema.ORO if diff == 0 else Tema.ROSSO
            riepilogo.itemconfigure(riga_shop, fill=colore, text=(
                f"{'+' if diff > 0 else ''}{diff} buste rispetto allo shop: {res['tot_buste']} vinte contro "
                f"{res['buste_shop']} + {res['golden_pack_shop']} Golden Pack"
            ))
            m = res["media_diff_buste"]
            colore_media = Tema.VERDE if m > 0 else (Tema.ORO if m == 0 else Tema.ROSSO)
            riepilogo.itemconfigure(riga_media, fill=colore_media, text=(
                f"Media su {res['media_cicli']} simulazioni: {'+' if m > 0 else ''}{m} buste vs shop  "
                f"({res['media_buste']} buste, ~{res['media_run']} run, ~{res['media_pip']} PIP, "
                f"~{res['media_gemme_rimaste']} gemme)"
            ))
            resto = f", resto {ui.formatta(res['oro_rimanente'])} oro" if res["oro_rimanente"] > 0 else ""
            riepilogo.itemconfigure(riga_run, text=(
                f"{res['num_eventi']} run ({res['ingressi_oro']} oro, {res['ingressi_gemme']} gemme{resto})   "
                f"Partite {res['wr_reale_partite']}% ({res['vittorie_partite']}V – {res['sconfitte_partite']}S)   "
                f"Eventi {res['wr_eventi']}% ({res['eventi_vinti']}/{res['num_eventi']})   "
                f"{res['ingressi_extra']} ingressi extra"
            ))
            tabella.imposta_righe([
                self._riga_tabella(
                    f"#{r['numero']}", r["vittorie"], r["sconfitte"], r["metodo"], r["gemme"], r["buste"], r["pip"]
                ) for r in res["storico"]
            ], cascata=True)

        btn_simula = ui.Bottone(comandi, self.anim, "Simula", esegui, stile="primario", margine=26)
        btn_simula.pack(side=tk.RIGHT)

        sim.bind("<Return>", esegui)
        sim.apri(campo_qta.entry, dimensioni=(px(880), px(650)))
        campo_qta.seleziona()


if __name__ == "__main__":
    sys.setswitchinterval(0.001)  # i thread di calcolo cedono subito il passo alle animazioni
    _imposta_app_id_windows()
    ui.abilita_dpi()
    root = tk.Tk()
    app = MTGAEventApp(root)
    root.mainloop()
