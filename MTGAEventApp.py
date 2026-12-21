import ctypes
import os
import subprocess
import sys
import threading
import tkinter as tk
from datetime import datetime
from tkinter import messagebox

import UIKit as ui
import i18n
import versione
from EventManager import EventManager
from UIKit import Tema, font, px
from i18n import t


def _imposta_app_id_windows():
    """Separa l'app dal processo python.exe così Windows mostra l'icona personalizzata nella taskbar."""
    try:
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("mtga.standard.event.manager.1")
    except Exception:
        pass


def _apri_esterno(destinazione):
    """Apre una cartella o un indirizzo web con il programma predefinito del sistema."""
    if sys.platform == "win32":
        os.startfile(destinazione)
        return
    # PyInstaller cambia LD_LIBRARY_PATH: i programmi di sistema vanno avviati con quello originale
    ambiente = dict(os.environ)
    originale = ambiente.pop("LD_LIBRARY_PATH_ORIG", None)
    if getattr(sys, "frozen", False):
        ambiente.pop("LD_LIBRARY_PATH", None)
        if originale:
            ambiente["LD_LIBRARY_PATH"] = originale
    subprocess.Popen(["xdg-open", destinazione], env=ambiente, start_new_session=True)


def _blocca_istanza():
    """Una sola copia per cartella dati: due copie importerebbero ogni run due volte.
    Restituisce il file bloccato (da tenere aperto) o None se l'app è già in esecuzione."""
    os.makedirs(EventManager.CARTELLA_DATI, exist_ok=True)
    f = open(os.path.join(EventManager.CARTELLA_DATI, "app.lock"), "a")
    try:
        if sys.platform == "win32":
            import msvcrt
            f.seek(0)
            msvcrt.locking(f.fileno(), msvcrt.LK_NBLCK, 1)
        else:
            import fcntl
            fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        f.close()
        return None
    return f


# Impedisce che l'import dal log e la UI scrivano insieme sui file degli eventi
_LOCK_DATI = threading.Lock()


class _LettoreLog(EventManager):
    """Manager separato che analizza Player.log in un thread, così la finestra non si blocca."""

    def aggiungi_evento(self, *args, **kwargs):
        with _LOCK_DATI:
            return super().aggiungi_evento(*args, **kwargs)

    def _ricarica_vista_attiva(self):
        """I totali li ricarica la UI sul proprio manager."""


class SchedaWinrate(ui.Scheda):
    """Due anelli: win rate delle partite e degli eventi."""

    def __init__(self, parent, anim):
        super().__init__(parent, anim, height=px(132), width=px(470))
        self._d = px(92)
        self.partite = self._crea(t("wr_partite"))
        self.eventi = self._crea(t("wr_eventi"))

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

        def passo(t_anim):
            v = gruppo["valore"] = partenza + (valore - partenza) * t_anim
            gruppo["anello"].disegna(v / 100, colore)
            self.itemconfigure(gruppo["perc"], text=f"{v:.1f}%", fill=colore)

        self.anima(gruppo["perc"], 750, passo, ease=ui.esci_quinto)


class SchedaShop(ui.Scheda):
    """Confronto a barre tra buste vinte e buste acquistabili nello shop."""

    def __init__(self, parent, anim):
        super().__init__(parent, anim, height=px(150), width=px(440))
        self._verdetto = self.create_text(px(20), px(28), font=font(15, True), fill=Tema.TESTO, anchor="w")
        self._barre = []
        for i, nome in enumerate((t("shop_eventi"), t("shop_shop"))):
            y = px(66) + i * px(32)
            self.create_text(px(20), y, text=nome, font=font(13), fill=Tema.TESTO_2, anchor="w")
            barra = ui.Rettangolo(self, px(5), Tema.BUSTA if i == 0 else "#56637F", Tema.SCHEDA)
            barra.mostra(False)
            self._barre.append({
                "y": y, "barra": barra, "t": 0.0,
                "testo": self.create_text(0, y, font=font(13, True), fill=Tema.TESTO, anchor="w"),
            })
        self._spazio = px(200)
        # In basso: a sinistra il costo reale di una busta, a destra le wildcard garantite dalla ruota
        self._nota = self.create_text(px(20), px(130), font=font(11), fill=Tema.TESTO_3, anchor="w", text="")
        lato = self._lato_wc = px(28)
        self._wc, self._icone_wc = [], []
        for tipo, colore in (("wc_rara", "#F2C75C"), ("wc_mitica", "#FF8A4C")):
            self._icone_wc.append(ui.icona(tipo, lato, Tema.SCHEDA))
            self._wc.append((
                self.create_image(0, 0, image=self._icone_wc[-1], anchor="w", state="hidden"),
                self.create_text(0, 0, font=font(12, True), fill=colore, anchor="w", text="", state="hidden"),
            ))

    def _disponi_wc(self, w):
        x = w - px(20)
        for img, testo in reversed(self._wc):
            bbox = self.bbox(testo)
            largo = (bbox[2] - bbox[0]) if bbox else 0
            x -= largo
            self.coords(testo, x, px(130))
            x -= self._lato_wc
            self.coords(img, x, px(130))
            x -= px(14)

    def disponi(self, w, _h):
        self._disponi_wc(w)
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
        codice = analisi["codice"]
        if codice == "positivo":
            testo_stato = t("stato_positivo")
        elif codice == "negativo":
            testo_stato = t("stato_negativo")
        else:
            testo_stato = t("stato_nessun_evento") if analisi["buste_vinte"] == 0 and analisi["buste_shop"] == 0 else t("stato_neutro")

        self.itemconfigure(self._verdetto, text=testo_stato, fill=colore)
        diff = analisi["differenza"]
        vinte, shop, golden = analisi["buste_vinte"], analisi["buste_shop"], analisi["golden_pack_shop"]
        parola_buste = t("buste")
        testi = (
            f"{vinte} {parola_buste} ({MTGAEventApp._segno_dec(diff)})",
            f"{shop} {parola_buste}" + (f" + {golden} Golden Pack" if golden else ""),
        )
        # Le Golden Pack contano come una busta: la barra dello shop le include
        massimo = max(vinte, shop + golden, 1)
        for b, testo in zip(self._barre, testi):
            self.itemconfigure(b["testo"], text=testo)

        parti = []
        if analisi["per_mazzo"]:
            parti.append(t("shop_gemme_contate"))
        elif analisi["oro_per_busta"]:
            parti.append(t("shop_costo_busta", oro=MTGAEventApp._num(analisi["oro_per_busta"]),
                           shop=MTGAEventApp._num(EventManager.costo_busta_shop)))
        self.itemconfigure(self._nota, text="  ·  ".join(parti))

        # Wildcard della ruota: stima (~), icona della rarità e numero
        stato = "normal" if analisi["buste_vinte"] else "hidden"
        for (img, testo), n in zip(self._wc, analisi["wildcard"]):
            self.itemconfigure(testo, text=f"~{n}" if n else "0", state=stato)
            self.itemconfigure(img, state=stato)

        self.disponi(self.winfo_width(), self.winfo_height())
        for b, valore in zip(self._barre, (vinte, shop + golden)):
            self._anima_barra(b, valore / massimo)

    def _anima_barra(self, b, arrivo):
        partenza = b["t"]

        def passo(t_anim):
            b["t"] = partenza + (arrivo - partenza) * t_anim
            self._disegna_barra(b)

        self.anima(f"barra{b['y']}", 750, passo, ease=ui.esci_quinto)


class MTGAEventApp:
    def __init__(self, root):
        self.root = root
        ui.inizializza(root)
        self.anim = ui.Animatore(root)
        self._aggiornamento = None  # (versione, url) se su GitHub c'è una release più recente
        self.root.title(self._titolo())
        self.root.configure(bg=Tema.SFONDO)
        self.root.attributes("-alpha", 0.0)
        w = min(px(1120), root.winfo_screenwidth() - px(40))
        h = min(px(740), root.winfo_screenheight() - px(100))
        x, y = (root.winfo_screenwidth() - w) // 2, max(0, (root.winfo_screenheight() - h) // 2 - px(30))
        self.root.geometry(f"{w}x{h}+{x}+{y}")
        self.root.minsize(min(w, px(1000)), min(h, px(630)))

        self._imposta_logo_finestra()

        self.manager = EventManager()
        self.lettore_log = _LettoreLog()
        self.eventi = []
        self.saldo_gemme = 0
        self.auto_log_attivo = True
        self._timer_log = None
        self._lettura_in_corso = False
        self._import_manuale_in_attesa = False
        self._ultimo_errore_log = None

        self._costruisci_interfaccia()
        ui.colora_barra_titolo(self.root, Tema.SFONDO)
        self.root.update_idletasks()
        self.aggiorna_ui(cascata=True)
        self.anim.avvia("ingresso", 260, lambda t_anim: self.root.attributes("-alpha", t_anim))

        # La prima lettura completa del log parte dopo le animazioni d'ingresso
        self._timer_log = self.root.after(2500, self._ciclo_auto_log)
        self.root.after(4000, self._controlla_aggiornamenti)

    @staticmethod
    def _titolo():
        return f"{t('titolo_app')}  v{versione.VERSIONE}"

    # =========================================================================
    # AGGIORNAMENTI
    # =========================================================================
    def _controlla_aggiornamenti(self):
        """Chiede a GitHub se c'è una versione nuova; senza rete o in caso di errore non mostra nulla."""
        def finito(risultato, errore):
            if errore is None and risultato:
                self._aggiornamento = risultato
                self._mostra_bottone_aggiornamento()

        ui.esegui_in_background(self.root, versione.controlla_aggiornamenti, finito)

    def _mostra_bottone_aggiornamento(self):
        if not self._aggiornamento or not self.testata.winfo_exists():
            return
        nuova, url = self._aggiornamento
        btn = ui.Bottone(
            self.testata, self.anim, t("agg_disponibile", v=nuova), lambda: self._apri(url), stile="primario"
        )
        btn.pack(side=tk.RIGHT, padx=(0, px(10)))
        btn.appari()

    def _colonne(self, con_mazzo=True):
        colonne = [
            (t("col_data"), 1.0, "w", "testo"),
            (t("col_score"), 0.8, "w", "score"),
            (t("col_bilancio"), 0.9, "w", "aiuto"),
            (t("col_mazzo"), 1.8, "w", "testo"),
            (t("col_ingresso"), 1.1, "w", "testo"),
            (t("col_gemme"), 0.7, "e", "testo"),
            (t("col_buste"), 0.7, "e", "testo"),
            (t("col_pip"), 0.7, "e", "testo"),
        ]
        return colonne if con_mazzo else colonne[:3] + colonne[4:]

    def _opzioni_viste(self):
        opzioni = []
        for chiave in self.manager.lista_mesi_registrati():
            anno, mese = chiave.split("_")
            opzioni.append((chiave, f"{i18n.nome_mese(mese)} {anno}"))
        opzioni.append(("lifetime", t("lifetime")))
        return opzioni

    def _cambia_lingua(self, nuova_lingua):
        if nuova_lingua == i18n.lingua():
            return
        i18n.imposta_lingua(nuova_lingua)
        for w in self.root.winfo_children():
            w.destroy()
        self.root.title(self._titolo())
        self._costruisci_interfaccia()
        self.aggiorna_ui(cascata=True)
        self._mostra_bottone_aggiornamento()

    def _imposta_logo_finestra(self):
        """Applica icone/icon.ico a tutte le finestre e alla taskbar (con supporto per .exe)."""
        cartella_base = getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(__file__)))
        percorso_ico = os.path.join(cartella_base, "icone", "icon.ico")
        percorso_png = os.path.join(cartella_base, "icone", "logo.png")

        if os.path.isfile(percorso_ico):
            try:
                # default= vale anche per tutte le finestre secondarie: niente altro da fare
                self.root.iconbitmap(default=percorso_ico)
                self.root._percorso_ico = percorso_ico
                return
            except tk.TclError:
                pass

        # Ripiego: il PNG è molto grande, quindi lo si riduce una volta sola
        if os.path.isfile(percorso_png):
            try:
                icona_tk = tk.PhotoImage(file=percorso_png)
                fattore = max(1, max(icona_tk.width(), icona_tk.height()) // 128)
                if fattore > 1:
                    icona_tk = icona_tk.subsample(fattore)
                self.root.iconphoto(True, icona_tk)
                self._icona_ref = icona_tk
                self.root._icona_app = icona_tk
            except Exception:
                pass

    # =========================================================================
    # INTERFACCIA PRINCIPALE
    # =========================================================================
    def _costruisci_interfaccia(self):
        corpo = tk.Frame(self.root, bg=Tema.SFONDO, padx=px(22), pady=px(18))
        corpo.pack(fill=tk.BOTH, expand=True)

        # --- Intestazione ---
        testata = self.testata = tk.Frame(corpo, bg=Tema.SFONDO)
        testata.pack(fill=tk.X, pady=(0, px(16)))
        tk.Label(
            testata, text=t("intestazione"), bg=Tema.SFONDO, fg=Tema.TESTO, font=font(22, True), padx=0
        ).pack(side=tk.LEFT)
        # Versione in vista: serve a chi segnala un bug
        tk.Label(
            testata, text=f"v{versione.VERSIONE}", bg=Tema.SFONDO, fg=Tema.TESTO_3, font=font(12), padx=0
        ).pack(side=tk.LEFT, padx=(px(8), 0), pady=(px(8), 0))

        vista_attiva = "lifetime" if self.manager.modalita == "lifetime" else self.manager.mese_selezionato
        self.menu_vista = ui.MenuTendina(
            testata, self.anim, self._opzioni_viste(), vista_attiva,
            command=self._cambia_vista, larghezza=180
        )
        self.menu_vista.pack(side=tk.LEFT, padx=(px(22), 0))

        # Filtro per mazzo: statistiche e storico del solo mazzo scelto (gemme e ingressi restano dell'account)
        self.menu_mazzo = ui.MenuTendina(
            testata, self.anim, self._opzioni_mazzi(), self._valore_filtro(),
            command=self._cambia_mazzo, larghezza=220
        )
        self.menu_mazzo.pack(side=tk.LEFT, padx=(px(10), 0))
        ui.BottoneIcona(testata, self.anim, "cartella", self._apri_cartella_dati).pack(side=tk.LEFT, padx=(px(10), 0))

        ui.SelettoreLingua(
            testata, self.anim, i18n.lingua(), self._cambia_lingua
        ).pack(side=tk.RIGHT, padx=(px(10), 0))

        ui.Bottone(
            testata, self.anim, t("btn_aggiungi"), self._apri_dialog_evento, stile="primario"
        ).pack(side=tk.RIGHT)
        ui.Bottone(
            testata, self.anim, t("btn_simula"), self._apri_dialog_simulazione
        ).pack(side=tk.RIGHT, padx=(0, px(10)))

        # --- Risorse ---
        fila = tk.Frame(corpo, bg=Tema.SFONDO)
        fila.pack(fill=tk.X, pady=(0, px(12)))
        self.risorse = self._crea_riquadri(fila, (
            ("oro", "oro", t("res_oro"), Tema.ORO),
            ("gemme", "gemme", t("res_gemme"), Tema.GEMMA),
            ("ingressi", "ingressi", t("res_ingressi"), Tema.VERDE),
            ("buste", "buste", t("res_buste"), Tema.BUSTA),
            ("pip", "pip", t("res_pip"), Tema.PIP),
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
        tk.Label(barra, text=t("storico_titolo"), bg=Tema.SCHEDA, fg=Tema.TESTO, font=font(15, True), padx=0).pack(side=tk.LEFT)
        self.lbl_conteggio = tk.Label(barra, bg=Tema.SCHEDA, fg=Tema.TESTO_3, font=font(13))
        self.lbl_conteggio.pack(side=tk.LEFT, padx=(px(6), 0))

        self.btn_importa = ui.Bottone(
            barra, self.anim, t("btn_importa"), self._importa_log_manuale,
            sfondo=Tema.SCHEDA, altezza=32, dim=12, margine=13
        )
        self.btn_importa.pack(side=tk.RIGHT)
        ui.Bottone(
            barra, self.anim, t("btn_mazzi"), self._apri_riepilogo_mazzi,
            sfondo=Tema.SCHEDA, altezza=32, dim=12, margine=13
        ).pack(side=tk.RIGHT, padx=(0, px(8)))
        ui.Interruttore(
            barra, self.anim, t("auto_log"), self.auto_log_attivo, self._imposta_auto_log
        ).pack(side=tk.RIGHT, padx=px(16))

        self.azioni_riga = tk.Frame(barra, bg=Tema.SCHEDA)
        self.btn_modifica = ui.Bottone(
            self.azioni_riga, self.anim, t("btn_modifica"), self._modifica_selezionato,
            sfondo=Tema.SCHEDA, altezza=32, dim=12, margine=13
        )
        self.btn_modifica.pack(side=tk.LEFT, padx=(0, px(8)))
        self.btn_elimina = ui.Bottone(
            self.azioni_riga, self.anim, t("btn_elimina"), self._elimina_selezionato, stile="pericolo",
            sfondo=Tema.SCHEDA, altezza=32, dim=12, margine=13
        )
        self.btn_elimina.pack(side=tk.LEFT)

        self.tabella = ui.Tabella(
            storico, self.anim, self._colonne(),
            vuoto=t("tab_vuota"),
            al_cambio=self._su_selezione, al_doppio=self._modifica_selezionato, al_canc=self._elimina_selezionato,
            al_aiuto=lambda i: self._spiega_evento(self.eventi[i])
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

    # Valori del menu mazzi: i nomi reali sono stringhe, quindi "tutti" e "non registrato" usano chiavi a parte
    FILTRO_TUTTI = ("tutti",)
    FILTRO_SENZA = ("senza",)

    def _opzioni_mazzi(self):
        with _LOCK_DATI:
            mazzi = self.manager.lista_mazzi()
        opzioni = [(self.FILTRO_TUTTI, t("filtro_tutti_mazzi"))]
        for nome in mazzi:
            if nome:
                opzioni.append((nome, self._accorcia(nome, 22)))
            else:
                opzioni.append((self.FILTRO_SENZA, t("filtro_senza_mazzo")))
        return opzioni

    def _valore_filtro(self):
        filtro = self.manager.filtro_mazzo
        return self.FILTRO_TUTTI if filtro is None else (self.FILTRO_SENZA if filtro == "" else filtro)

    def _cambia_mazzo(self, valore):
        mazzo = None if valore == self.FILTRO_TUTTI else ("" if valore == self.FILTRO_SENZA else valore)
        with _LOCK_DATI:
            self.manager.imposta_filtro_mazzo(mazzo)
        self.aggiorna_ui(cascata=True)

    def _apri_cartella_dati(self):
        self._apri(EventManager.CARTELLA_DATI)

    def _apri(self, destinazione):
        try:
            _apri_esterno(destinazione)
        except OSError as errore:
            self._mostra_popup_custom(self.root, t("cartella_err_tit"), str(errore), tipo="errore")

    def _cambia_vista(self, vista):
        with _LOCK_DATI:
            if vista == "lifetime":
                self.manager.carica_lifetime()
            else:
                self.manager.carica_mese(vista)
        self.aggiorna_ui(cascata=True)

    @staticmethod
    def _accorcia(testo, massimo=26):
        return testo if len(testo) <= massimo else testo[:massimo - 1].rstrip() + "…"

    # Colore di ogni classe economica (vedi EventManager.bilancio_evento)
    COLORI_CLASSE = {
        "perdita": Tema.ROSSO,
        "intermedio": Tema.ARANCIO,
        "profitto": Tema.VERDE,
        "massimo": Tema.TROFEO,
    }

    @staticmethod
    def _num(n):
        """Numero con separatore delle migliaia della lingua attiva (2.500 / 2,500)."""
        testo = f"{abs(int(n)):,}"
        return testo if i18n.lingua() == "en" else testo.replace(",", ".")

    @staticmethod
    def _colore_wr(wr, soglia):
        """Verde dalla soglia di convenienza in su, arancione appena sotto, rosso oltre."""
        return Tema.VERDE if wr >= soglia else (Tema.ARANCIO if wr >= soglia - 2 else Tema.ROSSO)

    @staticmethod
    def _dec(x):
        """Numero con al massimo un decimale, senza ",0" finale (4 / 4,5)."""
        testo = f"{x:.1f}".rstrip("0").rstrip(".")
        return testo if i18n.lingua() == "en" else testo.replace(".", ",")

    @classmethod
    def _wr(cls, x):
        return f"{cls._dec(x)}%"

    @classmethod
    def _segno_dec(cls, x):
        """Come _segno, con al massimo un decimale."""
        return ("+" if x > 0 else ("−" if x < 0 else "")) + cls._dec(abs(x))

    @classmethod
    def _segno(cls, n):
        return f"+{cls._num(n)}" if n > 0 else (f"−{cls._num(n)}" if n < 0 else "0")

    @staticmethod
    def _parola_bilancio(b):
        """Esito economico in una parola, per la colonna Bilancio (i numeri sono nel "?")."""
        if b["classe"] == "intermedio" and b["netto_eq"] == 0:
            return t("bil_pari")
        return t("bil_" + b["classe"])

    def _riga_tabella(self, prima_cella, vittorie, sconfitte, metodo, mazzo=None, data=None, incerto=False):
        """Riga dello storico: il colore viene dal bilancio economico, non dal solo numero di vittorie."""
        b = self.manager.bilancio_evento(vittorie, metodo, data)
        ingresso = t("oro_2500") if b["metodo"] == "oro" else t("gemme_375")
        colore = self.COLORI_CLASSE[b["classe"]]

        def premio(valore, colore_premio):
            return (f"+{valore}", colore_premio) if valore else ("–", Tema.TESTO_3)

        massimo = b["classe"] == "massimo"
        celle = [
            (prima_cella, Tema.TESTO),
            (f"{vittorie} – {sconfitte}  ★", Tema.TROFEO) if massimo else (f"{vittorie} – {sconfitte}", Tema.TESTO),
            (self._parola_bilancio(b), colore),
            (ingresso + "  ?", Tema.ARANCIO) if incerto else (ingresso, Tema.TESTO_2),
            premio(b["gemme"], Tema.GEMMA),
            premio(b["buste"], Tema.BUSTA),
            premio(b["pip"], Tema.PIP),
        ]
        if mazzo is not None:
            celle.insert(3, (self._accorcia(mazzo), Tema.TESTO) if mazzo else ("–", Tema.TESTO_3))
        return {"v": vittorie, "s": sconfitte, "colore": colore, "celle": celle}

    def aggiorna_ui(self, cascata=False, mantieni_selezione=False):
        """Sincronizza tutti i widget della grafica con i dati calcolati dal Manager."""
        m = self.manager
        selezionato = self._evento_selezionato() if mantieni_selezione else None

        # Se il mazzo filtrato non ha più run (eliminate o rinominate) si torna a "Tutti i mazzi"
        opzioni_mazzi = self._opzioni_mazzi()
        if not any(v == self._valore_filtro() for v, _e in opzioni_mazzi):
            with _LOCK_DATI:
                m.imposta_filtro_mazzo(None)
        self.menu_mazzo.imposta_opzioni(opzioni_mazzi, self._valore_filtro())

        with _LOCK_DATI:
            self.saldo_gemme = m.saldo_gemme_complessivo()
        self.risorse["oro"].imposta(m.spesa_tot_oro)
        self.risorse["gemme"].imposta(self.saldo_gemme)
        self.risorse["ingressi"].imposta(m.calcola_eventi_in_gemme(self.saldo_gemme))
        self.risorse["buste"].imposta(m.tot_buste)
        self.risorse["pip"].imposta(m.tot_pip)

        wr, wr_ev = m.calcola_winrate(), m.calcola_winrate_eventi()
        soglia = m.soglia_convenienza()
        if m.eventi_tot == 0:
            colore_wr = colore_ev = Tema.TESTO
        else:
            colore_wr = self._colore_wr(wr, soglia)
            colore_ev = Tema.VERDE if wr_ev >= 50 else Tema.ROSSO

        l_w, l_l = ("W", "L") if i18n.lingua() == "en" else ("V", "S")
        self.scheda_wr.imposta(
            self.scheda_wr.partite, wr, colore_wr,
            f"{m.vittorie_tot}{l_w} – {m.sconfitte_tot}{l_l}", t("wr_obiettivo", p=soglia)
        )
        of_word = "of" if i18n.lingua() == "en" else "su"
        self.scheda_wr.imposta(
            self.scheda_wr.eventi, wr_ev, colore_ev,
            f"{m.eventi_vinti} {of_word} {m.eventi_tot}", t("wr_da4")
        )

        analisi = m.analisi_convenienza()
        self.scheda_shop.imposta(analisi, {
            "positivo": Tema.VERDE,
            "negativo": Tema.ROSSO,
            "neutro": Tema.ORO if m.eventi_tot > 0 else Tema.TESTO_2,
        }[analisi["codice"]])

        with _LOCK_DATI:
            self.eventi = m.get_storico_eventi()
        self.menu_vista.imposta_opzioni(self._opzioni_viste())

        self.lbl_conteggio.configure(text=str(len(self.eventi)) if self.eventi else "")
        self.tabella.imposta_righe(
            [
                self._riga_tabella(
                    ev["data"], ev["vittorie"], ev["sconfitte"], ev["metodo"], mazzo=ev["mazzo"],
                    data=ev["data"], incerto=ev["incerto"]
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
        errore = risultato["messaggio"] if risultato["stato"] == "errore" else None
        if errore and errore != self._ultimo_errore_log:  # il controllo gira ogni 5 s: un avviso per errore basta
            self.avviso.mostra(t("avviso_errore_log", errore=self._accorcia(errore, 80)), Tema.ROSSO)
        self._ultimo_errore_log = errore
        if risultato["importati"] > 0:
            self._avvisa_importati(risultato)

    def _avvisa_importati(self, risultato):
        incerti = sum(d["incerto"] for d in risultato["dettagli"])
        if incerti:
            self.avviso.mostra(t("avviso_incerti", n=risultato["importati"], i=incerti), Tema.ARANCIO)
        else:
            self.avviso.mostra(t("avviso_importati", n=risultato["importati"]))

    def _importa_log_manuale(self):
        if self._import_manuale_in_attesa:
            return
        self._import_manuale_in_attesa = True
        self.btn_importa.configura(testo=t("btn_leggo_log"), attivo=False)
        self._avvia_import_manuale()

    def _avvia_import_manuale(self):
        if not self._leggi_log(solo_nuove=False, al_termine=self._fine_import_manuale):
            self.root.after(100, self._avvia_import_manuale)

    def _fine_import_manuale(self, risultato):
        self._import_manuale_in_attesa = False
        self.btn_importa.configura(testo=t("btn_importa"), attivo=True)
        if risultato["stato"] == "file_non_trovato":
            self._mostra_popup_custom(
                self.root, t("popup_log_tit"), t("log_non_trovato", percorso=EventManager.PERCORSO_LOG_MTGA),
                tipo="avviso")
        elif risultato["stato"] == "log_disabilitati":
            self._mostra_popup_custom(self.root, t("popup_log_tit"), t("log_disabilitati"), tipo="avviso")
        elif risultato["stato"] == "errore":
            self._mostra_popup_custom(
                self.root, t("popup_log_err"), t("log_errore", errore=risultato["messaggio"]), tipo="errore")
        elif risultato["importati"] > 0:
            self._avvisa_importati(risultato)
        else:
            self.avviso.mostra(t("avviso_nessuna_run"), Tema.GEMMA)

    def _leggi_log(self, solo_nuove, al_termine):
        """Legge il log in un thread. Restituisce False se una lettura è già in corso."""
        if self._lettura_in_corso:
            return False
        self._lettura_in_corso = True

        def finito(risultato, errore):
            self._lettura_in_corso = False
            if errore is not None:
                risultato = {"stato": "errore", "importati": 0, "messaggio": str(errore)}
            # Anche dopo un errore: qualche run può essere stata salvata prima che si verificasse
            if risultato["importati"] > 0 or errore is not None:
                with _LOCK_DATI:
                    self.manager._ricarica_vista_attiva()
                self.aggiorna_ui(mantieni_selezione=True)
            al_termine(risultato)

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
            self.root, t("popup_elimina_tit"),
            t("popup_elimina_msg", data=evento["data"], v=evento["vittorie"], s=evento["sconfitte"]),
            tipo="errore", chiedi_conferma=True, testo_conferma=t("btn_elimina")
        )
        if conferma:
            try:
                with _LOCK_DATI:
                    self.manager.elimina_evento(evento["file"], evento["indice"])
            except OSError as errore:
                self._mostra_popup_custom(self.root, t("salva_err_tit"), str(errore), tipo="errore")
                return
            self.aggiorna_ui()
            self.avviso.mostra(t("avviso_eliminato"), Tema.ROSSO)

    # =========================================================================
    # FINESTRE
    # =========================================================================
    def _mostra_popup_custom(self, parent, titolo, messaggio, tipo="info", chiedi_conferma=False, testo_conferma=None):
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
                fila, self.anim, t("btn_annulla"), lambda: rispondi(False), sfondo=Tema.SCHEDA
            ).pack(side=tk.LEFT, padx=(0, px(8)))
        btn_ok = ui.Bottone(
            fila, self.anim, (testo_conferma or t("btn_ok")) if chiedi_conferma else t("btn_ok"),
            lambda: rispondi(True),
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
        titolo = t("dlg_modifica") if is_modifica else t("dlg_nuovo")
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
        if is_modifica:
            metodo_default = evento_da_modificare["metodo"]
        else:
            metodo_default = "gemme" if self.saldo_gemme >= self.manager.costo_gemme else "oro"

        def colori_vittorie(metodo):
            """Ogni numero di vittorie prende il colore del suo bilancio con la valuta scelta."""
            return {i: self.COLORI_CLASSE[self.manager.bilancio_evento(i, metodo)["classe"]] for i in range(8)}

        etichetta(t("dlg_vittorie"))
        sel_v = ui.Segmento(
            corpo, self.anim, [(i, str(i)) for i in range(8)], v0, cambia_vittorie,
            sfondo=Tema.SCHEDA, larghezza=44, altezza=44, dim=16, cifre=True,
            colori=colori_vittorie(metodo_default)
        )
        sel_v.pack(anchor="w")
        etichetta(t("dlg_sconfitte"), 14)
        sel_s = ui.Segmento(
            corpo, self.anim, [(i, str(i)) for i in range(4)], s0, cambia_sconfitte,
            sfondo=Tema.SCHEDA, larghezza=44, altezza=44, dim=16, cifre=True
        )
        sel_s.imposta(s0, disabilitate=sconfitte_impossibili(v0))
        sel_s.pack(anchor="w")

        def cambia_metodo(metodo):
            sel_v._colori = colori_vittorie(metodo)
            sel_v._disegna()
            aggiorna_premio()

        etichetta(t("dlg_ingresso"), 14)
        sel_metodo = ui.Segmento(
            corpo, self.anim, [("oro", t("oro_2500")), ("gemme", t("gemme_375"))], metodo_default,
            cambia_metodo, sfondo=Tema.SCHEDA, larghezza=130, colori={"oro": Tema.ORO, "gemme": Tema.GEMMA}
        )
        sel_metodo.pack(anchor="w")

        etichetta(t("dlg_data"), 14)
        oggi = datetime.now().strftime("%d/%m/%Y")
        var_data = tk.StringVar(dialog, value=evento_da_modificare["data"] if is_modifica else oggi)
        ui.Campo(corpo, self.anim, var_data, 130, Tema.SCHEDA, allinea="left", forte=False).pack(anchor="w")

        # Mazzo: per una nuova run si propone l'ultimo mazzo usato
        if is_modifica:
            mazzo_iniziale = evento_da_modificare.get("mazzo", "")
        else:
            mazzo_iniziale = next((e["mazzo"] for e in self.eventi if e.get("mazzo")), "")
        etichetta(t("dlg_mazzo"), 14)
        var_mazzo = tk.StringVar(dialog, value=mazzo_iniziale)
        ui.Campo(
            corpo, self.anim, var_mazzo, 8 * 44 + 6, Tema.SCHEDA, allinea="left", forte=False
        ).pack(anchor="w")

        lbl_premio = tk.Label(corpo, bg=Tema.SCHEDA, font=font(13), padx=0)
        lbl_premio.pack(anchor="w", pady=(px(18), 0))
        lbl_bilancio = tk.Label(corpo, bg=Tema.SCHEDA, font=font(13, True), padx=0)
        lbl_bilancio.pack(anchor="w", pady=(px(2), 0))
        lbl_classe = tk.Label(corpo, bg=Tema.SCHEDA, font=font(12), fg=Tema.TESTO_2, padx=0)
        lbl_classe.pack(anchor="w", pady=(0, px(18)))

        def aggiorna_premio():
            if sel_v.valore is None:
                lbl_premio.configure(text=t("dlg_premio_vuoto"), fg=Tema.TESTO_3)
                lbl_bilancio.configure(text="")
                lbl_classe.configure(text="")
                return
            b = self.manager.bilancio_evento(sel_v.valore, sel_metodo.valore, var_data.get().strip())
            parti = [f"{b['gemme']} {t('dlg_gemme')}"]
            if b["buste"]:
                parti.append(self._parola_buste(b["buste"]))
            if b["pip"]:
                parti.append(f"{b['pip']} {t('dlg_pip')}")
            lbl_premio.configure(text=t("dlg_premio", parti=", ".join(parti)), fg=Tema.TESTO)
            colore = self.COLORI_CLASSE[b["classe"]]
            lbl_bilancio.configure(text=t("dlg_bilancio", s=self._parola_bilancio(b)), fg=colore)
            lbl_classe.configure(text=self._titolo_bilancio(b), fg=colore)

        def salva(_event=None):
            if dialog.in_chiusura:
                return
            v, s, metodo = sel_v.valore, sel_s.valore, sel_metodo.valore
            if v is None or s is None:
                self._mostra_popup_custom(
                    dialog, t("dlg_incompleto_tit"), t("dlg_incompleto_msg"), tipo="avviso")
                return
            giorno = EventManager._data(var_data.get().strip())
            if giorno is None or giorno.year < 2000 or giorno > datetime.now():
                self._mostra_popup_custom(dialog, t("dlg_data_tit"), t("dlg_data_msg"), tipo="avviso")
                return
            data = giorno.strftime("%d/%m/%Y")
            if not is_modifica and metodo == "gemme" and self.saldo_gemme < self.manager.costo_gemme:
                if not self._mostra_popup_custom(
                    dialog, t("dlg_saldo_tit"),
                    t("dlg_saldo_msg", g=self.saldo_gemme),
                    tipo="avviso", chiedi_conferma=True, testo_conferma=t("btn_registra")
                ):
                    return

            mazzo = var_mazzo.get()
            try:
                with _LOCK_DATI:
                    if is_modifica:
                        posizione = self.manager.modifica_evento(
                            evento_da_modificare["file"], evento_da_modificare["indice"], v, s, metodo,
                            mazzo=mazzo, data=data)
                    else:
                        posizione = self.manager.aggiungi_evento(v, s, metodo, data_custom=data, mazzo=mazzo)
            except OSError as errore:
                self._mostra_popup_custom(dialog, t("salva_err_tit"), str(errore), tipo="errore")
                return
            self.aggiorna_ui()
            indice = self._indice_evento(posizione)  # None se la run non rientra nel mese o nel mazzo mostrato
            if indice is not None:
                self.tabella.evidenzia(indice)
            self.avviso.mostra(t("avviso_modificato") if is_modifica else t("avviso_salvato"))
            dialog.chiudi()

        fila = tk.Frame(corpo, bg=Tema.SCHEDA)
        fila.pack(fill=tk.X)
        ui.Bottone(
            fila, self.anim, t("btn_salva_mod") if is_modifica else t("btn_salva_nuovo"), salva,
            stile="primario", sfondo=Tema.SCHEDA
        ).pack(side=tk.RIGHT)
        ui.Bottone(fila, self.anim, t("btn_annulla"), dialog.chiudi, sfondo=Tema.SCHEDA).pack(side=tk.RIGHT, padx=px(8))

        aggiorna_premio()
        dialog.bind("<Return>", salva)
        dialog.apri(sel_v)

    # =========================================================================
    # SPIEGAZIONE DEL BILANCIO DI UNA RUN (pulsante "?")
    # =========================================================================
    def _parola_buste(self, n):
        return f"{n} {t('busta') if n == 1 else t('buste')}"

    def _titolo_bilancio(self, b):
        if b["classe"] == "intermedio" and b["netto_eq"] == 0:
            return t("sp_h_pareggio")
        titolo = t("sp_h_" + b["classe"])
        return f"★  {titolo}" if b["classe"] == "massimo" else titolo

    def _testo_bilancio(self, b):
        """Spiegazione in parole della singola run, costruita sui numeri effettivi."""
        g, costo, buste = b["gemme"], b["costo_eq"], b["buste"]
        recuperato = round(g / costo * 100)
        frasi = []
        if b["metodo"] == "gemme":
            frasi.append(t("sp_g_rec", c=self._num(costo), g=self._num(g)))
            if b["liquido_eq"] >= 0:
                frasi.append(t("sp_g_avanzo", a=self._num(b["liquido_eq"])))
            else:
                frasi.append(t("sp_g_manca", m=self._num(-b["liquido_eq"])))
        else:
            frasi.append(t("sp_o_rec", o=self._num(b["costo_oro"]), c=self._num(costo), g=self._num(g)))
            frasi.append(t("sp_o_basta" if g >= self.manager.costo_gemme else "sp_o_nonbasta",
                           c=self._num(self.manager.costo_gemme)))
            if b["liquido_eq"] >= 0:
                frasi.append(t("sp_o_pari", g=self._num(g), o=self._num(b["costo_oro"])))
            else:
                manca = -b["liquido_eq"]
                frasi.append(t("sp_o_manca", p=recuperato, m=self._num(manca), g=self._num(g), c=self._num(costo),
                               mo=self._num(manca * self.manager.costo_oro // costo)))

        netto = b["netto_eq"]
        if buste:
            chiave = "sp_b_pos" if netto > 0 else ("sp_b_pari" if netto == 0 else "sp_b_neg")
            frasi.append(t(chiave, buste=self._parola_buste(buste), v=self._num(b["valore_buste_eq"]),
                           n=self._num(netto)))
            if b["liquido_eq"] < 0:
                frasi.append(t("sp_b_nota"))
        elif netto < 0:
            frasi.append(t("sp_b_nessuna", n=self._num(netto)))
        if b["pip"]:
            frasi.append(t("sp_pip", n=b["pip"]))
        return " ".join(frasi)

    def _spiega_evento(self, evento, parent=None):
        """Finestra con costo, ricompense e i due bilanci (valuta spendibile e con le buste) di una run."""
        parent = parent or self.root
        b = self.manager.bilancio_evento(evento["vittorie"], evento["metodo"], evento.get("data"))
        colore = self.COLORI_CLASSE[b["classe"]]

        def colore_segno(n):
            return Tema.VERDE if n > 0 else (Tema.ARANCIO if n == 0 else Tema.ROSSO)

        finestra = ui.Finestra(parent, self.anim, t("sp_titolo"), sfondo=Tema.SCHEDA)
        finestra.resizable(False, False)
        corpo = tk.Frame(finestra, bg=Tema.SCHEDA, padx=px(26), pady=px(22))
        corpo.pack(fill=tk.BOTH, expand=True)
        larghezza = px(470)

        tk.Label(corpo, text=t("sp_titolo"), bg=Tema.SCHEDA, fg=Tema.TESTO, font=font(18, True),
                 padx=0).pack(anchor="w")
        dettagli = [f"{evento['vittorie']} – {evento['sconfitte']}", evento.get("data", "")]
        if evento.get("mazzo"):
            dettagli.append(evento["mazzo"])
        tk.Label(corpo, text="  ·  ".join(d for d in dettagli if d), bg=Tema.SCHEDA, fg=Tema.TESTO_2,
                 font=font(13), padx=0).pack(anchor="w", pady=(px(2), px(12)))
        tk.Label(corpo, text=self._titolo_bilancio(b), bg=Tema.SCHEDA, fg=colore, font=font(15, True),
                 padx=0).pack(anchor="w", pady=(0, px(10)))

        griglia = tk.Frame(corpo, bg=Tema.SCHEDA)
        griglia.pack(fill=tk.X)
        griglia.columnconfigure(1, weight=1)
        riga = [0]

        def sezione(titolo):
            tk.Label(griglia, text=titolo.upper(), bg=Tema.SCHEDA, fg=Tema.TESTO_3, font=font(11, True),
                     padx=0).grid(row=riga[0], column=0, columnspan=2, sticky="w",
                                  pady=(px(10) if riga[0] else 0, px(3)))
            riga[0] += 1

        def voce(etichetta, valore, colore_valore=Tema.TESTO):
            tk.Label(griglia, text=etichetta, bg=Tema.SCHEDA, fg=Tema.TESTO_2, font=font(13),
                     padx=0).grid(row=riga[0], column=0, sticky="w", pady=px(1))
            tk.Label(griglia, text=valore, bg=Tema.SCHEDA, fg=colore_valore, font=font(13, True),
                     padx=0).grid(row=riga[0], column=1, sticky="e", padx=(px(24), 0), pady=px(1))
            riga[0] += 1

        sezione(t("sp_speso"))
        if b["metodo"] == "gemme":
            voce(t("sp_ingresso"), t("sp_ing_gemme", g=self._num(b["costo_gemme"])), Tema.GEMMA)
        else:
            voce(t("sp_ingresso"), t("sp_ing_oro", o=self._num(b["costo_oro"]), g=self._num(b["costo_eq"])),
                 Tema.ORO)

        sezione(t("sp_ricevuto"))
        voce(t("sp_gemme"), t("sp_val_gemme", g=self._num(b["gemme"])), Tema.GEMMA)
        if b["buste"]:
            voce(t("sp_buste"), t("sp_val_buste", buste=self._parola_buste(b["buste"]),
                                  v=self._num(b["valore_buste_eq"])), Tema.BUSTA)
        else:
            voce(t("sp_buste"), t("sp_nessuna"), Tema.TESTO_3)
        if b["pip"]:
            voce(t("sp_pip_lbl"), t("sp_val_pip", n=b["pip"]), Tema.PIP)
        else:
            voce(t("sp_pip_lbl"), t("sp_nessuna"), Tema.TESTO_3)

        sezione(t("sp_bilancio"))
        recuperato = round(b["gemme"] / b["costo_eq"] * 100)
        if b["metodo"] == "oro":
            voce(t("sp_movimenti"), t("sp_mov", o=self._num(b["costo_oro"]), g=self._num(b["gemme"])), Tema.TESTO)
        voce(t("sp_liquido"), t("sp_liq" if b["metodo"] == "gemme" else "sp_liq_eq",
                                s=self._segno(b["liquido_eq"]), p=recuperato),
             colore_segno(b["liquido_eq"]))
        voce(t("sp_netto"), t("sp_netto_val", s=self._segno(b["netto_eq"])), colore_segno(b["netto_eq"]))

        tk.Label(corpo, text=self._testo_bilancio(b), bg=Tema.SCHEDA, fg=Tema.TESTO, font=font(13),
                 justify="left", wraplength=larghezza, padx=0).pack(anchor="w", pady=(px(16), px(10)))
        tk.Label(corpo, text=t("sp_nota"), bg=Tema.SCHEDA, fg=Tema.TESTO_3, font=font(11),
                 justify="left", wraplength=larghezza, padx=0).pack(anchor="w", pady=(0, px(16)))

        btn = ui.Bottone(corpo, self.anim, t("btn_ok"), finestra.chiudi, stile="primario", sfondo=Tema.SCHEDA)
        btn.pack(anchor="e")
        finestra.bind("<Return>", lambda _e: finestra.chiudi())
        finestra.apri(btn)

    def _apri_riepilogo_mazzi(self):
        """Statistiche per mazzo nel periodo mostrato (mese o lifetime)."""
        finestra = ui.Finestra(self.root, self.anim, t("mazzi_titolo"), modale=False)
        finestra.minsize(px(760), px(360))
        corpo = tk.Frame(finestra, bg=Tema.SFONDO, padx=px(20), pady=px(18))
        corpo.pack(fill=tk.BOTH, expand=True)

        vista = "lifetime" if self.manager.modalita == "lifetime" else self.manager.mese_selezionato
        periodo = dict(self._opzioni_viste()).get(vista, "")
        tk.Label(
            corpo, text=f"{t('mazzi_titolo')} · {periodo}", bg=Tema.SFONDO, fg=Tema.TESTO,
            font=font(18, True), padx=0
        ).pack(anchor="w")
        tk.Label(
            corpo, text=t("mazzi_nota"), bg=Tema.SFONDO, fg=Tema.TESTO_3, font=font(12), padx=0,
            justify="left", wraplength=px(820)
        ).pack(anchor="w", pady=(px(4), px(12)))

        scheda = ui.Scheda(corpo, self.anim)
        scheda.pack(fill=tk.BOTH, expand=True)
        tabella = ui.Tabella(scheda, self.anim, [
            (t("col_mazzo"), 2.4, "w", "testo"),
            (t("col_run"), 0.6, "e", "testo"),
            (t("mazzi_partite"), 1.1, "e", "testo"),
            (t("mazzi_wr"), 0.9, "e", "testo"),
            (t("wr_eventi"), 1.0, "e", "testo"),
            (t("col_buste"), 0.7, "e", "testo"),
            (t("mazzi_vs_shop"), 0.9, "e", "testo"),
            (t("col_gemme"), 0.9, "e", "testo"),
        ], vuoto=t("mazzi_vuoto"))
        tabella.pack(fill=tk.BOTH, expand=True, padx=px(6), pady=px(8))

        l_w, l_l = ("W", "L") if i18n.lingua() == "en" else ("V", "S")
        soglia = self.manager.soglia_convenienza()
        righe = []
        with _LOCK_DATI:
            eventi_periodo = self.manager.get_storico_eventi(filtra=False)  # tutti i mazzi, anche col filtro attivo
        for g in self.manager.riepilogo_mazzi(eventi_periodo):
            colore_wr = self._colore_wr(g["wr"], soglia)
            vs = g["vs_shop"]
            righe.append({"v": 0, "s": 0, "celle": [
                (self._accorcia(g["mazzo"], 34), Tema.TESTO) if g["mazzo"] else (t("mazzi_senza"), Tema.TESTO_3),
                (str(g["run"]), Tema.TESTO),
                (f"{g['vittorie']}{l_w} – {g['sconfitte']}{l_l}", Tema.TESTO_2),
                (f"{g['wr']:.1f}%", colore_wr),
                (f"{g['wr_eventi']:.1f}%", Tema.VERDE if g["wr_eventi"] >= 50 else Tema.ROSSO),
                (str(g["buste"]), Tema.BUSTA),
                (self._segno_dec(vs), Tema.VERDE if vs > 0 else (Tema.ORO if vs == 0 else Tema.ROSSO)),
                (f"{'+' if g['gemme_nette'] > 0 else ''}{g['gemme_nette']}", Tema.GEMMA),
            ]})
        finestra.apri(tabella, dimensioni=(px(880), px(460)))
        tabella.imposta_righe(righe, cascata=True)

    def _apri_tabella_winrate(self, parent, wr_attuale=None):
        """Buste medie ogni 10.000 oro per ogni win rate, contro lo shop: valori esatti, nessuna simulazione."""
        oro = 10000
        righe, shop, autosufficiente = self.manager.tabella_winrate(oro=oro)
        soglia = self.manager.soglia_convenienza()
        wr_tu = round(wr_attuale) if wr_attuale is not None else None

        finestra = ui.Finestra(parent, self.anim, t("tab_wr_titolo"), sfondo=Tema.SCHEDA)
        finestra.resizable(False, False)
        interno = tk.Frame(finestra, bg=Tema.SCHEDA, padx=px(26), pady=px(22))
        interno.pack(fill=tk.BOTH, expand=True)
        tk.Label(interno, text=t("tab_wr_titolo"), bg=Tema.SCHEDA, fg=Tema.TESTO, font=font(18, True),
                 padx=0).pack(anchor="w")
        tk.Label(interno, text=t("tab_wr_sotto", oro=self._num(oro), n=self._num(oro // self.manager.costo_oro),
                                 shop=self._dec(shop)),
                 bg=Tema.SCHEDA, fg=Tema.TESTO_2, font=font(12), justify="left", wraplength=px(560),
                 padx=0).pack(anchor="w", pady=(px(4), px(14)))

        alto_riga, testa = px(25), px(24)
        w = px(580)
        h = testa + alto_riga * len(righe)
        tela = tk.Canvas(interno, bg=Tema.SCHEDA, width=w, height=h, highlightthickness=0, bd=0)
        tela.pack(anchor="w")

        x_wr, x_buste, x_diff, x_barra, x_fine = 0, px(120), px(200), px(220), w - px(96)
        for x, testo, anchor in ((x_wr, t("tab_wr_col_wr"), "w"), (x_buste, t("tab_wr_col_buste"), "e"),
                                 (x_diff, t("tab_wr_col_diff"), "e")):
            tela.create_text(x, testa // 2, text=testo, anchor=anchor, font=font(11), fill=Tema.TESTO_3)
        tela.create_line(0, testa - px(2), w, testa - px(2), fill=Tema.BORDO)

        negativo = max(0.0, -min(d for _wr, _b, d in righe))
        positivo = max(0.1, max(d for _wr, _b, d in righe))
        zero = x_barra + (x_fine - x_barra) * negativo / (negativo + positivo)
        scala = (x_fine - x_barra) / (negativo + positivo)
        tela.create_line(zero, testa, zero, h, fill=Tema.BORDO)

        def segno(d):
            testo = self._dec(abs(round(d, 1)))
            return ("+" if d > 0 else "−") + testo if round(d, 1) != 0 else "0"

        for i, (wr, buste, diff) in enumerate(righe):
            y0 = testa + i * alto_riga
            cy = y0 + alto_riga // 2
            evidenzia = wr == soglia or wr == wr_tu
            if evidenzia:
                tela.create_rectangle(0, y0 + px(1), w, y0 + alto_riga - px(1), fill="#1F2A3F", outline="")
            colore = Tema.VERDE if diff > 0.05 else (Tema.ROSSO if diff < -0.05 else Tema.ARANCIO)
            tela.create_text(x_wr + px(8), cy, text=f"{wr}%", anchor="w", font=font(12, evidenzia),
                             fill=Tema.TESTO)
            tela.create_text(x_buste, cy, text=self._dec(round(buste, 1)), anchor="e", font=font(12),
                             fill=Tema.BUSTA)
            tela.create_text(x_diff, cy, text=segno(diff), anchor="e", font=font(12, True), fill=colore)
            lungo = max(px(2), abs(diff) * scala)
            x1, x2 = (zero, zero + lungo) if diff >= 0 else (zero - lungo, zero)
            tela.create_rectangle(x1, cy - px(5), x2, cy + px(5), fill=colore, outline="")
            etichette = [t("tab_wr_soglia")] if wr == soglia else []
            if wr == wr_tu:
                etichette.append(t("tab_wr_tu"))
            if etichette:
                tela.create_text(w - px(4), cy, text=" · ".join(etichette), anchor="e", font=font(11),
                                 fill=Tema.ORO if wr == wr_tu else Tema.TESTO_2)

        note = [t("tab_wr_nota")]
        if autosufficiente:
            note.insert(0, t("tab_wr_auto", p=autosufficiente))
        for i, testo in enumerate(note):
            tk.Label(interno, text=testo, bg=Tema.SCHEDA, fg=Tema.TESTO_2 if i == 0 and autosufficiente else Tema.TESTO_3,
                     font=font(12 if i == 0 and autosufficiente else 11), justify="left", wraplength=px(560),
                     padx=0).pack(anchor="w", pady=(px(14) if i == 0 else px(6), 0))

        ok = ui.Bottone(interno, self.anim, t("btn_ok"), finestra.chiudi, stile="primario", sfondo=Tema.SCHEDA)
        ok.pack(anchor="e", pady=(px(16), 0))
        finestra.bind("<Return>", lambda _e: finestra.chiudi())
        finestra.bind("<Escape>", lambda _e: finestra.chiudi())
        finestra.apri(ok)

    def _apri_dialog_simulazione(self):
        """Simulatore Monte Carlo con reinvestimento automatico delle gemme."""
        sim = ui.Finestra(self.root, self.anim, t("sim_titolo"), modale=False)
        sim.minsize(px(880), px(560))
        corpo = tk.Frame(sim, bg=Tema.SFONDO, padx=px(20), pady=px(18))
        corpo.pack(fill=tk.BOTH, expand=True)

        comandi = tk.Frame(corpo, bg=Tema.SFONDO)
        comandi.pack(fill=tk.X, pady=(0, px(14)))
        var_quantita = tk.StringVar(sim, value="")
        wr_iniziale = self.manager.calcola_winrate() if self.manager.eventi_tot > 0 else 55.0
        var_wr = tk.StringVar(sim, value=str(wr_iniziale))

        def cambia_modo(modo):
            var_quantita.set("")
            campo_qta.entry.focus_set()

        sel_modo = ui.Segmento(
            comandi, self.anim, [("oro", t("sim_oro_iniz")), ("eventi", t("sim_n_eventi"))], "oro", cambia_modo,
            larghezza=112, colori={"oro": Tema.ORO, "eventi": Tema.GEMMA}
        )
        sel_modo.pack(side=tk.LEFT)
        campo_qta = ui.Campo(comandi, self.anim, var_quantita, 104, Tema.SFONDO)
        campo_qta.pack(side=tk.LEFT, padx=(px(10), px(24)))
        tk.Label(
            comandi, text=t("sim_wr_pct"), bg=Tema.SFONDO, fg=Tema.TESTO_2, font=font(13)
        ).pack(side=tk.LEFT, padx=(0, px(8)))
        ui.Campo(comandi, self.anim, var_wr, 76, Tema.SFONDO).pack(side=tk.LEFT)

        fila = tk.Frame(corpo, bg=Tema.SFONDO)
        fila.pack(fill=tk.X, pady=(0, px(10)))
        riquadri = self._crea_riquadri(fila, (
            ("buste", "buste", t("sim_buste"), Tema.BUSTA),
            ("gemme", "gemme", t("sim_gemme_rim"), Tema.GEMMA),
            ("pip", "pip", t("sim_pip"), Tema.PIP),
            ("oro", "oro", t("sim_oro_speso"), Tema.ORO),
        ))

        # Riepilogo: in grande la risposta (media delle simulazioni), sotto pochi dati; i perché nel "?"
        soglia = self.manager.soglia_convenienza()
        riepilogo = ui.Scheda(corpo, self.anim, height=px(146))
        riepilogo.pack(fill=tk.X, pady=(0, px(10)))
        x0 = px(20)
        col_x = (x0, px(400))
        r_domanda = riepilogo.create_text(x0, px(22), anchor="w", font=font(13), fill=Tema.TESTO_2,
                                          text=t("sim_domanda"))
        r_verdetto = riepilogo.create_text(x0, px(50), anchor="w", font=font(15), fill=Tema.TESTO_3,
                                           text=t("sim_intro"))
        r_media = riepilogo.create_text(0, px(54), anchor="w", font=font(12), fill=Tema.TESTO_2, text="")
        r_range = riepilogo.create_text(x0, px(77), anchor="w", font=font(12), fill=Tema.TESTO_2, text="")
        # Accanto al range: wildcard medie della ruota (icona + numero), per rispondere a "quante ne faccio?"
        icone_wc = [ui.icona(tipo, px(20), Tema.SCHEDA) for tipo in ("wc_rara", "wc_mitica")]
        r_wc = [(riepilogo.create_image(0, px(77), image=img, anchor="w", state="hidden"),
                 riepilogo.create_text(0, px(77), anchor="w", font=font(12, True), fill=colore, text="", state="hidden"))
                for img, colore in zip(icone_wc, ("#F2C75C", "#FF8A4C"))]
        r_linea = riepilogo.create_line(x0, px(96), x0, px(96), fill=Tema.BORDO)
        r_valori = [riepilogo.create_text(x, px(114), anchor="w", font=font(14, True), fill=Tema.TESTO, text="")
                    for x in col_x]
        r_etichette = [riepilogo.create_text(x, px(132), anchor="w", font=font(12), fill=Tema.TESTO_2, text="")
                       for x in col_x]
        r_gemme = riepilogo.create_text(0, px(132), anchor="w", font=font(12), fill=Tema.GEMMA, text="")
        r_aiuto = (riepilogo.create_oval(0, 0, 0, 0, outline="#3F4A60", width=max(1, px(1)), state="hidden",
                                         tags="aiuto_sim"),
                   riepilogo.create_text(0, 0, text="?", font=font(11, True), fill=Tema.TESTO_3, state="hidden",
                                         tags="aiuto_sim"))

        def disponi_riepilogo(w, _h):
            riepilogo.coords(r_linea, x0, px(96), w - x0, px(96))
            cx, cy, r = w - px(26), px(24), px(10)
            riepilogo.coords(r_aiuto[0], cx - r, cy - r, cx + r, cy + r)
            riepilogo.coords(r_aiuto[1], cx, cy)

        def accoda(item, dopo, spazio):
            """Mette `item` subito a destra del testo `dopo`."""
            bbox = riepilogo.bbox(dopo)
            if bbox:
                riepilogo.coords(item, bbox[2] + spazio, riepilogo.coords(item)[1])

        riepilogo.disponi = disponi_riepilogo
        riepilogo.tag_bind("aiuto_sim", "<Enter>", lambda _e: (
            riepilogo.configure(cursor="hand2"),
            riepilogo.itemconfigure(r_aiuto[0], outline=Tema.TESTO_2, fill=Tema.CONTROLLO_HOVER),
            riepilogo.itemconfigure(r_aiuto[1], fill=Tema.TESTO)))
        riepilogo.tag_bind("aiuto_sim", "<Leave>", lambda _e: (
            riepilogo.configure(cursor=""),
            riepilogo.itemconfigure(r_aiuto[0], outline="#3F4A60", fill=""),
            riepilogo.itemconfigure(r_aiuto[1], fill=Tema.TESTO_3)))
        riepilogo.tag_bind("aiuto_sim", "<Button-1>", lambda _e: spiega_simulazione())

        scheda = ui.Scheda(corpo, self.anim)
        scheda.pack(fill=tk.BOTH, expand=True)
        stato = {"occupato": False, "storico": [], "res": None, "wr": None}

        def spiega_simulazione():
            res = stato["res"]
            if res is None:
                return
            m = res["media_diff_buste"]
            paragrafi = [t("sim_sp_shop", oro=self._num(res["oro_speso"]), shop=res["buste_shop"])]
            if res["golden_pack_shop"]:
                paragrafi[0] += " " + t("sim_sp_golden", n=res["golden_pack_shop"],
                                         tot=res["buste_shop"] + res["golden_pack_shop"])
            paragrafi += [
                t("sim_sp_eventi", n=res["num_eventi"], ro=res["ingressi_oro"], rg=res["ingressi_gemme"],
                  vinte=res["tot_buste"], diff=self._segno(res["differenza_buste"])),
                t("sim_sp_media", c=res["media_cicli"], wr=self._wr(stato["wr"]),
                  mb=self._dec(res["media_buste"]), md=("+" if m > 0 else ("−" if m < 0 else "")) + self._dec(abs(m))),
                t("sim_sp_soglia", p=soglia, wr=self._wr(stato["wr"]),
                  verdetto=t("sim_sopra" if stato["wr"] >= soglia else "sim_sotto")),
                t("sim_sp_wc", r=stato["wc"][0], m=stato["wc"][1]),
                t("sim_sp_nota"),
            ]
            finestra = ui.Finestra(sim, self.anim, t("sim_aiuto_titolo"), sfondo=Tema.SCHEDA)
            finestra.resizable(False, False)
            interno = tk.Frame(finestra, bg=Tema.SCHEDA, padx=px(26), pady=px(22))
            interno.pack(fill=tk.BOTH, expand=True)
            tk.Label(interno, text=t("sim_aiuto_titolo"), bg=Tema.SCHEDA, fg=Tema.TESTO, font=font(18, True),
                     padx=0).pack(anchor="w", pady=(0, px(12)))
            for i, testo in enumerate(paragrafi):
                ultimo = i == len(paragrafi) - 1
                tk.Label(interno, text=testo, bg=Tema.SCHEDA, fg=Tema.TESTO_3 if ultimo else Tema.TESTO,
                         font=font(11 if ultimo else 13), justify="left", wraplength=px(480),
                         padx=0).pack(anchor="w", pady=(0, px(16) if ultimo else px(10)))
            ok = ui.Bottone(interno, self.anim, t("btn_ok"), finestra.chiudi, stile="primario", sfondo=Tema.SCHEDA)
            ok.pack(anchor="e")
            finestra.bind("<Return>", lambda _e: finestra.chiudi())
            finestra.apri(ok)

        def spiega_run(i):
            r = stato["storico"][i]
            self._spiega_evento(
                {"data": f"Run #{r['numero']}", "vittorie": r["vittorie"], "sconfitte": r["sconfitte"],
                 "metodo": r["metodo"]}, parent=sim)

        tabella = ui.Tabella(
            scheda, self.anim, [(t("col_run"), 0.8, "w", "testo")] + self._colonne(con_mazzo=False)[1:],
            vuoto=t("sim_vuota"), al_aiuto=spiega_run
        )
        tabella.pack(fill=tk.BOTH, expand=True, padx=px(6), pady=px(8))

        def esegui(_event=None):
            if stato["occupato"] or sim.in_chiusura:
                return
            if not var_quantita.get().strip():
                self._mostra_popup_custom(
                    sim, t("sim_err_vuoto_tit"),
                    t("sim_err_vuoto_oro" if sel_modo.valore == "oro" else "sim_err_vuoto_ev"), tipo="avviso")
                return
            try:
                qta = int(var_quantita.get().strip().replace(".", "").replace(",", ""))
                wr = float(var_wr.get().strip().replace(",", "."))
            except ValueError:
                self._mostra_popup_custom(sim, t("sim_err_val_tit"), t("sim_err_val_msg"), tipo="errore")
                return
            if not (0.0 <= wr <= 100.0):
                self._mostra_popup_custom(sim, t("sim_err_wr_tit"), t("sim_err_wr_msg"), tipo="avviso")
                return
            modo = sel_modo.valore
            if modo == "oro":
                if not (2500 <= qta <= 2000000):
                    self._mostra_popup_custom(sim, t("sim_err_oro_tit"), t("sim_err_oro_msg"), tipo="avviso")
                    return
                parametri = {"oro_iniziale": qta}
            else:
                if not (1 <= qta <= 5000):
                    self._mostra_popup_custom(sim, t("sim_err_ev_tit"), t("sim_err_ev_msg"), tipo="avviso")
                    return
                parametri = {"num_eventi": qta}

            stato["occupato"] = True
            stato["wr_in_corso"] = wr
            btn_simula.configura(testo=t("btn_simulo"), attivo=False)
            ui.esegui_in_background(
                sim, lambda: self.manager.simula_eventi(wr, cicli_media=500, **parametri), mostra)

        def mostra(res, errore):
            stato["occupato"] = False
            btn_simula.configura(testo=t("btn_simula_ok"), attivo=True)
            if errore is not None:
                self._mostra_popup_custom(sim, t("sim_err_run_tit"), str(errore), tipo="errore")
                return

            riquadri["buste"].imposta(res["tot_buste"])
            riquadri["gemme"].imposta(res["saldo_gemme"])
            riquadri["pip"].imposta(res["tot_pip"])
            riquadri["oro"].imposta(res["oro_speso"])

            # In grande le buste che farai in media (una sola simulazione dipende troppo dalla fortuna);
            # accanto, in piccolo, il confronto con lo shop
            def vs_shop(d):
                if d == 0:
                    return t("sim_come_shop")
                return t("sim_vs_shop", d=("+" if d > 0 else "−") + self._num(abs(d)))

            m = round(res["media_diff_buste"])
            colore = Tema.VERDE if m > 0 else (Tema.ROSSO if m < 0 else Tema.ARANCIO)
            riepilogo.itemconfigure(r_verdetto, text=t("sim_buste_medie", n=self._num(round(res["media_buste"]))),
                                    fill=Tema.BUSTA, font=font(22, True))
            riepilogo.itemconfigure(r_media, text=vs_shop(m), fill=colore, font=font(13, True))
            accoda(r_media, r_verdetto, px(12))
            basso, alto = res["range_buste"]
            riepilogo.itemconfigure(r_range, text=t("sim_range", a=self._num(basso), b=self._num(alto)))
            riepilogo.itemconfigure(
                r_domanda, **({"text": t("sim_limite", n=self._num(self.manager.limite_run_simulate)),
                               "fill": Tema.ARANCIO} if res["cicli_interrotti"]
                              else {"text": t("sim_domanda"), "fill": Tema.TESTO_2}))
            stato["wc"] = self.manager.stima_wildcard_ruota(round(res["media_buste"]))
            precedente, spazio = r_range, px(18)
            for (img, testo), n in zip(r_wc, stato["wc"]):
                riepilogo.itemconfigure(img, state="normal")
                riepilogo.itemconfigure(testo, text=f"~{n}" if n else "0", state="normal")
                accoda(img, precedente, spazio)
                accoda(testo, img, px(4))
                precedente, spazio = testo, px(12)

            # Le buste vinte sono già nel riquadro in alto: qui solo come è andata rispetto allo shop
            riepilogo.itemconfigure(r_valori[0], text=vs_shop(res["differenza_buste"]))
            riepilogo.itemconfigure(r_etichette[0], text=t("sim_questa_lbl"))
            riepilogo.itemconfigure(r_valori[1], text=t("sim_run_val", n=self._num(res["num_eventi"])))
            riepilogo.itemconfigure(r_etichette[1], text=t("sim_run_oro", n=self._num(res["ingressi_oro"])),
                                    fill=Tema.ORO)
            riepilogo.itemconfigure(r_gemme, text=t("sim_run_gemme", n=self._num(res["ingressi_gemme"])))
            accoda(r_gemme, r_etichette[1], 0)
            for item in r_aiuto:
                riepilogo.itemconfigure(item, state="normal")
            stato["res"], stato["wr"] = res, stato["wr_in_corso"]
            stato["storico"] = res["storico"]
            tabella.imposta_righe([
                self._riga_tabella(f"#{r['numero']}", r["vittorie"], r["sconfitte"], r["metodo"])
                for r in res["storico"]
            ], cascata=True)

        btn_simula = ui.Bottone(comandi, self.anim, t("btn_simula_ok"), esegui, stile="primario", margine=26)
        btn_simula.pack(side=tk.RIGHT)

        def apri_tabella():
            try:
                wr = float(var_wr.get().strip().replace(",", "."))
            except ValueError:
                wr = None
            self._apri_tabella_winrate(sim, wr)

        ui.Bottone(comandi, self.anim, t("btn_tab_wr"), apri_tabella).pack(side=tk.RIGHT, padx=(0, px(10)))

        sim.bind("<Return>", esegui)
        sim.apri(campo_qta.entry, dimensioni=(px(940), px(650)))
        campo_qta.seleziona()


if __name__ == "__main__":
    sys.setswitchinterval(0.001)  # i thread di calcolo cedono subito il passo alle animazioni
    _imposta_app_id_windows()
    ui.abilita_dpi()
    root = tk.Tk(className="MTGA Event Manager")
    blocco = _blocca_istanza()
    if blocco is None:
        root.withdraw()
        messagebox.showinfo(t("titolo_app"), t("gia_aperta"))
        sys.exit()
    app = MTGAEventApp(root)
    root.mainloop()
