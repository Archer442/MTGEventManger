"""Componenti grafici animati per Tkinter, senza dipendenze esterne.

Tkinter non smussa i bordi delle forme: qui angoli, icone e anelli vengono calcolati
con l'antialiasing in Python e passati a Tk come piccole immagini.
"""
import ctypes
import math
import os
import queue
import struct
import sys
import threading
import time
import tkinter as tk
import tkinter.font as tkfont
import zlib
from functools import lru_cache

import i18n


# =============================================================================
# TEMA
# =============================================================================
class Tema:
    SFONDO = "#0C0F16"
    SCHEDA = "#141924"
    CONTROLLO = "#1D2433"
    CONTROLLO_HOVER = "#29334A"
    BORDO = "#212938"
    PISTA = "#232C3D"

    TESTO = "#EDF0F7"
    TESTO_2 = "#9CA7BC"
    TESTO_3 = "#76839C"
    INCHIOSTRO = "#1A1305"

    ORO = "#F0B95B"
    GEMMA = "#5CC8F5"
    BUSTA = "#B58CFF"
    PIP = "#FF9D5C"
    VERDE = "#4FD69C"
    ROSSO = "#FF7A7A"
    # Bilancio delle run: arancione per "a metà", giallo oro acceso per il massimo
    ARANCIO = "#FA9A4A"
    TROFEO = "#FFD84A"


_scala = 1.0
_famiglie = {"testo": "Segoe UI", "forte": "Segoe UI Semibold"}


def abilita_dpi():
    """Evita che Windows ingrandisca la finestra sfocandola. Va chiamata prima di tk.Tk()."""
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(1)
    except Exception:
        pass


def inizializza(root):
    global _scala
    _scala = max(1.0, root.winfo_fpixels("1i") / 96)
    disponibili = set(tkfont.families(root))
    for ruolo, candidati in {
        "testo": ("Segoe UI Variable Text", "Segoe UI"),
        "forte": ("Segoe UI Variable Text Semibold", "Segoe UI Variable Text Semibol", "Segoe UI Semibold"),
    }.items():
        _famiglie[ruolo] = next((f for f in candidati if f in disponibili), "Segoe UI")


def px(valore):
    """Converte una misura logica in pixel reali secondo lo zoom di Windows."""
    return int(round(valore * _scala))


def font(dimensione, forte=False):
    return (_famiglie["forte" if forte else "testo"], -px(dimensione))


# =============================================================================
# COLORI
# =============================================================================
@lru_cache(maxsize=4096)
def _rgb(colore):
    return int(colore[1:3], 16), int(colore[3:5], 16), int(colore[5:7], 16)


def mescola(a, b, t):
    """Sfuma da a verso b. I passi sono discreti per riutilizzare le immagini in cache."""
    t = round(max(0.0, min(1.0, t)) * 16) / 16
    if t == 0:
        return a
    if t == 1:
        return b
    return "#%02x%02x%02x" % tuple(round(x + (y - x) * t) for x, y in zip(_rgb(a), _rgb(b)))


# =============================================================================
# ANIMAZIONI
# =============================================================================
def lineare(t):
    return t


def esci_cubico(t):
    return 1 - (1 - t) ** 3


def esci_quinto(t):
    return 1 - (1 - t) ** 5


def _animazioni_attive_in_windows():
    """Rispetta l'impostazione di accessibilità 'Effetti animazione' di Windows."""
    try:
        attive = ctypes.c_int(1)
        ctypes.windll.user32.SystemParametersInfoW(0x1042, 0, ctypes.byref(attive), 0)
        return bool(attive.value)
    except Exception:
        return True


class Animatore:
    """Un unico ciclo a ~60 fps per tutte le animazioni; a riposo non consuma nulla."""

    def __init__(self, root):
        self.root = root
        self.ridotto = not _animazioni_attive_in_windows()
        self._attive = {}
        self._in_coda = False

    def avvia(self, chiave, durata, passo, ease=esci_cubico, fine=None, ritardo=0):
        """Anima passo(0..1) per `durata` ms. Una nuova animazione con la stessa chiave sostituisce la vecchia."""
        if self.ridotto:
            passo(1.0)
            if fine:
                fine()
            return
        inizio = time.perf_counter() + ritardo / 1000
        self._attive[chiave] = (inizio, max(0.001, durata / 1000), passo, ease, fine)
        if not self._in_coda:
            self._in_coda = True
            self.root.after(1, self._ciclo)

    def ferma(self, chiave):
        self._attive.pop(chiave, None)

    def _ciclo(self):
        self._in_coda = False
        inizio_ciclo = time.perf_counter()
        for chiave, anim in list(self._attive.items()):
            if self._attive.get(chiave) is not anim:
                continue
            inizio, durata, passo, ease, fine = anim
            t = (time.perf_counter() - inizio) / durata
            if t < 0:
                continue
            try:
                passo(ease(min(1.0, t)))
            except tk.TclError:
                # Il widget è stato chiuso mentre si animava
                if self._attive.get(chiave) is anim:
                    del self._attive[chiave]
                continue
            if t >= 1 and self._attive.get(chiave) is anim:
                del self._attive[chiave]
                if fine:
                    fine()
        if self._attive and not self._in_coda:
            self._in_coda = True
            speso = (time.perf_counter() - inizio_ciclo) * 1000
            self.root.after(max(1, int(15 - speso)), self._ciclo)


def esegui_in_background(widget, lavoro, al_termine, daemon=True):
    """Esegue lavoro() in un thread e consegna (risultato, errore) nel thread della UI."""
    esito = queue.Queue()

    def corpo():
        try:
            esito.put((lavoro(), None))
        except Exception as e:
            esito.put((None, e))

    def controlla():
        try:
            risultato, errore = esito.get_nowait()
        except queue.Empty:
            widget.after(25, controlla)
            return
        al_termine(risultato, errore)

    threading.Thread(target=corpo, daemon=daemon).start()
    widget.after(25, controlla)


# =============================================================================
# DISEGNO CON ANTIALIASING
# =============================================================================
def _immagine_ppm(w, h, dati):
    return tk.PhotoImage(data=b"P6 %d %d 255\n" % (w, h) + bytes(dati), format="ppm")


@lru_cache(maxsize=256)
def _copertura_angolo(r):
    """Per ogni pixel dell'angolo in alto a sinistra: (copertura esterna, copertura interna al bordo)."""
    celle = []
    spessore = max(1, px(1))
    for y in range(r):
        for x in range(r):
            d = math.hypot(r - x - 0.5, r - y - 0.5)
            celle.append((max(0.0, min(1.0, r - d + 0.5)), max(0.0, min(1.0, r - spessore - d + 0.5))))
    return celle


@lru_cache(maxsize=3000)
def _immagini_angolo(r, riempimento, bordo, sfondo):
    """Le quattro immagini d'angolo: alto-sx, alto-dx, basso-sx, basso-dx."""
    f, b, s = _rgb(riempimento), _rgb(bordo or riempimento), _rgb(sfondo)
    pixel = []
    for esterna, interna in _copertura_angolo(r):
        pixel.append(bytes(
            int(s[i] + ((b[i] + (f[i] - b[i]) * interna) - s[i]) * esterna + 0.5) for i in range(3)
        ))
    righe = [pixel[y * r:(y + 1) * r] for y in range(r)]
    specchio = [riga[::-1] for riga in righe]
    return tuple(
        _immagine_ppm(r, r, b"".join(b"".join(riga) for riga in blocco))
        for blocco in (righe, specchio, righe[::-1], specchio[::-1])
    )


class Rettangolo:
    """Rettangolo arrotondato su un canvas: costa pochissimo spostarlo, ridimensionarlo o ricolorarlo."""

    def __init__(self, tela, raggio, colore, sfondo, bordo=None, tag=()):
        self.tela = tela
        self.raggio = raggio
        self.colore, self.sfondo, self.bordo = colore, sfondo, bordo
        self._r = None
        self._stile = None
        self._visibile = True
        self.corpo = [tela.create_rectangle(0, 0, 0, 0, outline="", fill=colore, tags=tag) for _ in range(3)]
        self.lati = [tela.create_rectangle(0, 0, 0, 0, outline="", tags=tag) for _ in range(4)]
        self.angoli = [tela.create_image(0, 0, anchor="nw", tags=tag) for _ in range(4)]
        self.tutti = self.corpo + self.lati + self.angoli

    def posiziona(self, x, y, w, h):
        x, y, w, h = int(x), int(y), max(2, int(w)), max(2, int(h))
        r = max(1, min(self.raggio, w // 2, h // 2))
        x2, y2, s = x + w, y + h, max(1, px(1))
        c = self.tela.coords
        c(self.corpo[0], x + r, y, x2 - r, y2)
        c(self.corpo[1], x, y + r, x + r, y2 - r)
        c(self.corpo[2], x2 - r, y + r, x2, y2 - r)
        c(self.lati[0], x + r, y, x2 - r, y + s)
        c(self.lati[1], x + r, y2 - s, x2 - r, y2)
        c(self.lati[2], x, y + r, x + s, y2 - r)
        c(self.lati[3], x2 - s, y + r, x2, y2 - r)
        for item, (ax, ay) in zip(self.angoli, ((x, y), (x2 - r, y), (x, y2 - r), (x2 - r, y2 - r))):
            c(item, ax, ay)
        if r != self._r:
            self._r = r
            self._applica()

    def colora(self, colore=None, sfondo=None, bordo=False):
        self.colore = colore or self.colore
        self.sfondo = sfondo or self.sfondo
        if bordo is not False:
            self.bordo = bordo
        self._applica()

    def _applica(self):
        stile = (self._r, self.colore, self.bordo, self.sfondo)
        if self._r is None or stile == self._stile:
            return
        self._stile = stile
        cfg = self.tela.itemconfigure
        for item in self.corpo:
            cfg(item, fill=self.colore)
        for item in self.lati:
            cfg(item, fill=self.bordo or self.colore)
        self._immagini = _immagini_angolo(*stile)  # riferimento: senza, Tk cancella le immagini
        for item, img in zip(self.angoli, self._immagini):
            cfg(item, image=img)

    def mostra(self, visibile):
        if visibile != self._visibile:
            self._visibile = visibile
            for item in self.tutti:
                self.tela.itemconfigure(item, state="normal" if visibile else "hidden")


def _rasterizza(w, h, sfondo, forme):
    """Riempie poligoni [(punti, colore)] con antialiasing a scanline."""
    sub = 4
    pixel = [list(_rgb(sfondo)) for _ in range(w * h)]
    for punti, colore in forme:
        col = _rgb(colore)
        lati = list(zip(punti, punti[1:] + punti[:1]))
        y_min = max(0, int(min(p[1] for p in punti)))
        y_max = min(h, int(max(p[1] for p in punti)) + 1)
        for riga in range(y_min, y_max):
            coperture = [0.0] * w
            for k in range(sub):
                y = riga + (k + 0.5) / sub
                incroci = sorted(
                    x1 + (y - y1) * (x2 - x1) / (y2 - y1)
                    for (x1, y1), (x2, y2) in lati if (y1 <= y) != (y2 <= y)
                )
                for a, b in zip(incroci[::2], incroci[1::2]):
                    a, b = max(0.0, a), min(float(w), b)
                    for x in range(int(a), min(w, int(b) + 1)):
                        coperture[x] += max(0.0, min(b, x + 1) - max(a, x)) / sub
            for x, c in enumerate(coperture):
                if c > 0:
                    p = pixel[riga * w + x]
                    for i in range(3):
                        p[i] += (col[i] - p[i]) * min(1.0, c)
    return _immagine_ppm(w, h, bytes(int(v + 0.5) for p in pixel for v in p))


def _cerchio(cx, cy, r, n=40):
    return [(cx + r * math.cos(2 * math.pi * i / n), cy + r * math.sin(2 * math.pi * i / n)) for i in range(n)]


def _coppie(*valori):
    return list(zip(valori[::2], valori[1::2]))


def _forme_icona(tipo):
    """Icone in stile MTG Arena su una griglia 26x26."""
    if tipo == "oro":
        return [
            (_cerchio(13, 13, 12), "#A8620F"),
            (_cerchio(13, 13, 11), "#FFC94D"),
            (_cerchio(13, 13, 8.6), "#C27A14"),
            (_cerchio(13, 13, 7.8), "#F7B733"),
            (_coppie(13, 6.5, 15, 11, 19.5, 13, 15, 15, 13, 19.5, 11, 15, 6.5, 13, 11, 11), "#7A3E0A"),
            (_coppie(13, 9.5, 14, 12, 16.5, 13, 14, 14, 13, 16.5, 12, 14, 9.5, 13, 12, 12), "#FFE9AE"),
        ]
    if tipo == "gemme":
        return [
            (_coppie(13, 1, 22, 7, 22, 18, 13, 25, 4, 18, 4, 7), "#0A6FB0"),
            (_coppie(13, 1, 4, 7, 9, 10, 13, 6), "#C4ECFF"),
            (_coppie(13, 1, 22, 7, 17, 10, 13, 6), "#5CC8F5"),
            (_coppie(4, 7, 9, 10, 9, 16, 4, 18), "#8AD9FA"),
            (_coppie(22, 7, 17, 10, 17, 16, 22, 18), "#0B659F"),
            (_coppie(4, 18, 9, 16, 13, 19, 17, 16, 22, 18, 13, 25), "#07517F"),
            (_coppie(13, 6, 17, 10, 17, 16, 13, 19, 9, 16, 9, 10), "#3DB8F0"),
        ]
    if tipo == "ingressi":
        return [
            (_coppie(1, 6, 25, 6, 25, 11, 23, 13, 25, 15, 25, 20, 1, 20, 1, 15, 3, 13, 1, 11), "#4FD69C"),
            (_coppie(2.4, 7.4, 23.6, 7.4, 23.6, 10.5, 21.2, 13, 23.6, 15.5, 23.6, 18.6,
                     2.4, 18.6, 2.4, 15.5, 4.8, 13, 2.4, 10.5), "#0F4B39"),
            (_coppie(13, 8.5, 17, 11, 17, 15, 13, 17.5, 9, 15, 9, 11), "#5CC8F5"),
        ]
    if tipo == "buste":
        return [
            (_coppie(5, 1.5, 21, 1.5, 21, 24.5, 5, 24.5), "#8A5BE0"),
            (_coppie(6.2, 6, 19.8, 6, 19.8, 20, 6.2, 20), "#5B2FA8"),
            (_coppie(5, 1.5, 21, 1.5, 21, 5.5, 5, 5.5), "#F0B95B"),
            (_coppie(5, 20.5, 21, 20.5, 21, 24.5, 5, 24.5), "#F0B95B"),
            (_coppie(13, 8.5, 17.5, 13, 13, 17.5, 8.5, 13), "#FFE0A0"),
        ]
    if tipo in ("wc_rara", "wc_mitica"):
        # Wildcard: carta con il bordo del colore della rarità e la gemma della rarità al centro
        chiaro, scuro, gemma = (
            ("#F2C75C", "#8A6414", "#FFE7A3") if tipo == "wc_rara" else ("#FF8A4C", "#9A3412", "#FFD0B0"))
        carta = _coppie(7, 1.5, 19, 1.5, 21.5, 4, 21.5, 22, 19, 24.5, 7, 24.5, 4.5, 22, 4.5, 4)
        interno = _coppie(7.8, 3.6, 18.2, 3.6, 19.6, 5, 19.6, 21, 18.2, 22.4, 7.8, 22.4, 6.4, 21, 6.4, 5)
        return [
            (carta, chiaro),
            (interno, "#1A1F2E"),
            (_coppie(13, 6.5, 18, 13, 13, 19.5, 8, 13), scuro),
            (_coppie(13, 7.8, 16.8, 13, 13, 18.2, 9.2, 13), chiaro),
            (_coppie(13, 9.6, 15.2, 13, 13, 13, 10.8, 13), gemma),
        ]
    if tipo in ("cartella", "cartella_hover"):
        colore = "#C3CAD9" if tipo == "cartella" else "#FFFFFF"
        return [
            (_coppie(3, 6, 10, 6, 12, 8.5, 23, 8.5, 23, 21, 3, 21), colore),
            (_coppie(4.6, 11.5, 21.4, 11.5, 21.4, 19.4, 4.6, 19.4), "#2A3347" if tipo == "cartella" else "#3A4560"),
        ]
    stella = []
    for i in range(10):
        a, r = -math.pi / 2 + i * math.pi / 5, 7 if i % 2 == 0 else 3
        stella.append((13 + r * math.cos(a), 13 + r * math.sin(a)))
    return [(_cerchio(13, 13, 12), "#FF9D5C"), (_cerchio(13, 13, 10.6), "#C9541A"), (stella, "#FFF0A8")]


# Con PyInstaller i file aggiunti stanno in sys._MEIPASS
CARTELLA_ICONE = os.path.join(
    getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(__file__))), "icone"
)


def _leggi_png(percorso):
    """Decodifica un PNG a 8 bit RGB/RGBA non interlacciato: (w, h, righe di pixel RGBA)."""
    with open(percorso, "rb") as f:
        dati = f.read()
    if dati[:8] != b"\x89PNG\r\n\x1a\n":
        raise ValueError("non è un PNG")
    pos, compressi, w, h, canali = 8, b"", 0, 0, 0
    while pos < len(dati):
        lungo, tipo = struct.unpack(">I4s", dati[pos:pos + 8])
        blocco = dati[pos + 8:pos + 8 + lungo]
        pos += 12 + lungo
        if tipo == b"IHDR":
            w, h, bit, colore, _, _, interlacciato = struct.unpack(">IIBBBBB", blocco)
            if bit != 8 or colore not in (2, 6) or interlacciato or w * h > 1_000_000:
                raise ValueError("formato PNG non supportato")
            canali = 4 if colore == 6 else 3
        elif tipo == b"IDAT":
            compressi += blocco
    grezzi = zlib.decompress(compressi)
    passo = w * canali
    sopra, righe = bytearray(passo), []
    for y in range(h):
        inizio = y * (passo + 1)
        filtro, riga = grezzi[inizio], bytearray(grezzi[inizio + 1:inizio + 1 + passo])
        if filtro:
            for i in range(passo):
                a = riga[i - canali] if i >= canali else 0
                b = sopra[i]
                if filtro == 1:
                    previsto = a
                elif filtro == 2:
                    previsto = b
                elif filtro == 3:
                    previsto = (a + b) // 2
                else:
                    c = sopra[i - canali] if i >= canali else 0
                    pa, pb, pc = abs(b - c), abs(a - c), abs(a + b - 2 * c)
                    previsto = a if pa <= pb and pa <= pc else (b if pb <= pc else c)
                riga[i] = (riga[i] + previsto) & 255
        sopra = riga
        righe.append([
            (riga[i], riga[i + 1], riga[i + 2], riga[i + 3] if canali == 4 else 255) for i in range(0, passo, canali)
        ])
    return w, h, righe


def _pesi(origine, arrivo):
    """Per ogni pixel di arrivo: i pixel di origine che copre e quanto pesano."""
    k = origine / arrivo
    tutti = []
    for i in range(arrivo):
        a, b = i * k, (i + 1) * k
        tutti.append([(j, min(b, j + 1) - max(a, j)) for j in range(int(a), min(origine, math.ceil(b)))])
    return tutti


def _icona_da_file(tipo, lato, sfondo):
    """Carica icone/<tipo>.png, la adatta al riquadro e la fonde con lo sfondo."""
    w, h, righe = _leggi_png(os.path.join(CARTELLA_ICONE, tipo + ".png"))
    k = lato / max(w, h)
    nw, nh = max(1, round(w * k)), max(1, round(h * k))
    px_x, px_y = _pesi(w, nw), _pesi(h, nh)
    s = _rgb(sfondo)
    dati = bytearray(bytes(s) * (lato * lato))
    ox, oy = (lato - nw) // 2, (lato - nh) // 2
    for y, vy in enumerate(px_y):
        for x, vx in enumerate(px_x):
            rosso = verde = blu = alfa = area = 0.0
            for j, pj in vy:
                riga = righe[j]
                for i, pi in vx:
                    r, g, b, a = riga[i]
                    peso = pi * pj
                    area += peso
                    peso *= a / 255
                    alfa += peso
                    rosso += r * peso
                    verde += g * peso
                    blu += b * peso
            resto = 1 - alfa / area
            pos = 3 * ((y + oy) * lato + x + ox)
            for c, v in enumerate((rosso, verde, blu)):
                dati[pos + c] = max(0, min(255, int(v / area + s[c] * resto + 0.5)))
    return _immagine_ppm(lato, lato, dati)


@lru_cache(maxsize=64)
def icona(tipo, lato, sfondo):
    """Usa il PNG nella cartella icone; se manca o non è leggibile, l'icona disegnata."""
    try:
        return _icona_da_file(tipo, lato, sfondo)
    except (OSError, ValueError, IndexError, struct.error, zlib.error):
        pass
    k = lato / 26
    return _rasterizza(lato, lato, sfondo, [
        ([(x * k, y * k) for x, y in punti], colore) for punti, colore in _forme_icona(tipo)
    ])


def _banda(x1, y1, x2, y2, da, a):
    """Striscia lungo il segmento (x1,y1)-(x2,y2), tra le distanze `da` e `a` dalla linea centrale."""
    lungo = math.hypot(x2 - x1, y2 - y1)
    nx, ny = -(y2 - y1) / lungo, (x2 - x1) / lungo
    return [(x1 + nx * da, y1 + ny * da), (x2 + nx * da, y2 + ny * da),
            (x2 + nx * a, y2 + ny * a), (x1 + nx * a, y1 + ny * a)]


@lru_cache(maxsize=16)
def bandiera(codice, w, h):
    """Bandiera con antialiasing: 'it' tricolore, altrimenti Union Jack (proporzioni ufficiali su altezza 30)."""
    if codice == "it":
        terzo = round(w / 3)
        return _rasterizza(w, h, "#F4F5F0", [
            (_coppie(0, 0, terzo, 0, terzo, h, 0, h), "#009246"),
            (_coppie(w - terzo, 0, w, 0, w, h, w - terzo, h), "#CE2B37"),
        ])

    def nitida(larghezza, totale):
        """Da piccola, la croce va allineata ai pixel: larghezza intera e con la stessa parità del lato."""
        if h >= 60:
            return larghezza
        n = max(2, round(larghezza))
        if (totale - n) % 2:
            n += 1 if n < larghezza or n == 2 else -1
        return n

    u = h / 30  # unità della costruzione ufficiale (bandiera alta 30)
    cx, cy = w / 2, h / 2
    rosso, bianco = "#C8102E", "#FFFFFF"
    forme = [(_coppie(0, 0, w, 0, w, h, 0, h), "#012169")]
    # Diagonali bianche (larghe 6)
    forme += [(_banda(0, 0, w, h, -3 * u, 3 * u), bianco), (_banda(0, h, w, 0, -3 * u, 3 * u), bianco)]
    # Diagonali rosse (larghe 2) sfalsate a girandola: in ogni quarto stanno dal lato indicato
    for (ax, ay), (lx, ly) in (((0, 0), (0, cy)), ((w, 0), (cx, 0)), ((w, h), (w, cy)), ((0, h), (cx, h))):
        nx, ny = -(ay - cy), (ax - cx)
        verso = 1 if (lx - cx) * nx + (ly - cy) * ny > 0 else -1
        forme.append((_banda(cx, cy, ax, ay, 0, verso * 2 * u), rosso))
    # Croce di San Giorgio (rossa, larga 6) bordata di bianco (larga 10)
    bordo = 2 * u if h >= 60 else max(1, round(2 * u))
    rossa_v, rossa_o = nitida(6 * u, w), nitida(6 * u, h)
    for extra, colore in ((bordo, bianco), (0, rosso)):
        mv, mo = rossa_v / 2 + extra, rossa_o / 2 + extra
        forme.append((_coppie(cx - mv, 0, cx + mv, 0, cx + mv, h, cx - mv, h), colore))
        forme.append((_coppie(0, cy - mo, w, cy - mo, w, cy + mo, 0, cy + mo), colore))
    return _rasterizza(w, h, "#012169", forme)


class Anello:
    """Indicatore circolare con estremità arrotondate."""

    def __init__(self, tela, diametro, spessore, sfondo):
        self.tela = tela
        self.d = diametro
        self.semi = spessore / 2
        self.rc = diametro / 2 - self.semi - 0.5
        self._punti = []
        base = bytearray()
        s, p = _rgb(sfondo), _rgb(Tema.PISTA)
        for y in range(diametro):
            for x in range(diametro):
                dx, dy = x + 0.5 - diametro / 2, y + 0.5 - diametro / 2
                cop = max(0.0, min(1.0, self.semi - abs(math.hypot(dx, dy) - self.rc) + 0.5))
                base.extend(int(s[i] + (p[i] - s[i]) * cop + 0.5) for i in range(3))
                if cop > 0:
                    self._punti.append((3 * (y * diametro + x), cop, math.atan2(dx, -dy) % (2 * math.pi), dx, dy))
        self._base = bytes(base)
        self._testa = b"P6 %d %d 255\n" % (diametro, diametro)
        self._img = tk.PhotoImage(data=self._testa + self._base, format="ppm")
        self.item = tela.create_image(0, 0, image=self._img, anchor="nw")

    def disegna(self, frazione, colore):
        dati = bytearray(self._base)
        if frazione > 0:
            fine = min(1.0, frazione) * 2 * math.pi
            col = _rgb(colore)
            pieno = bytes(col)
            fx, fy = self.rc * math.sin(fine), -self.rc * math.cos(fine)
            limite = self.semi + 0.5
            for pos, cop, ang, dx, dy in self._punti:
                if ang > fine:
                    dist = min(math.hypot(dx, dy + self.rc), math.hypot(dx - fx, dy - fy))
                    if dist >= limite:
                        continue
                    cop = min(cop, limite - dist)
                if cop >= 0.99:
                    dati[pos:pos + 3] = pieno
                else:
                    for i in range(3):
                        v = dati[pos + i]
                        dati[pos + i] = int(v + (col[i] - v) * cop)
        self._img.configure(data=self._testa + bytes(dati), format="ppm")


# =============================================================================
# CONTROLLI
# =============================================================================
class Tela(tk.Canvas):
    """Canvas senza bordi, collegato all'animatore condiviso."""

    def __init__(self, parent, anim, sfondo, **kw):
        super().__init__(parent, bg=sfondo, highlightthickness=0, bd=0, **kw)
        self.anim = anim
        self.sfondo = sfondo

    def anima(self, nome, durata, passo, **kw):
        self.anim.avvia((str(self), nome), durata, passo, **kw)


class Scheda(Tela):
    """Pannello arrotondato che può contenere altri widget."""

    def __init__(self, parent, anim, sfondo=Tema.SFONDO, **kw):
        super().__init__(parent, anim, sfondo, **kw)
        self._pannello = Rettangolo(self, px(14), Tema.SCHEDA, sfondo, Tema.BORDO)
        self.bind("<Configure>", self._su_ridimensiona)

    def _su_ridimensiona(self, e):
        self._pannello.posiziona(0, 0, e.width, e.height)
        self.disponi(e.width, e.height)

    def disponi(self, w, h):
        """Da ridefinire per posizionare il contenuto disegnato."""


class Bottone(Tela):
    STILI = {
        "primario": (Tema.ORO, "#FFD38A", Tema.INCHIOSTRO),
        "neutro": (Tema.CONTROLLO, Tema.CONTROLLO_HOVER, Tema.TESTO),
        "pericolo": ("#3B212B", "#5A2C37", Tema.ROSSO),
    }

    def __init__(self, parent, anim, testo, command, stile="neutro", sfondo=Tema.SFONDO, altezza=36, dim=13, margine=16):
        self._font = tkfont.Font(font=font(dim, True))
        self._margine = px(margine)
        super().__init__(
            parent, anim, sfondo, height=px(altezza),
            width=self._font.measure(testo) + 2 * self._margine, cursor="hand2", takefocus=1
        )
        self.command = command
        self._base, self._acceso, self._inchiostro = self.STILI[stile]
        self._hover = self._premuto = 0.0
        self._vista = 1.0
        self._fuoco = False
        self._attivo = True
        self._rett = Rettangolo(self, px(9), self._base, sfondo)
        self._testo = self.create_text(0, 0, text=testo, font=self._font, fill=self._inchiostro)
        self.bind("<Configure>", lambda _e: self._disponi())
        self.bind("<Enter>", lambda _e: self._verso("_hover", 1.0, 140))
        self.bind("<Leave>", lambda _e: self._verso("_hover", 0.0, 220))
        self.bind("<ButtonPress-1>", lambda _e: self._verso("_premuto", 1.0, 60))
        self.bind("<ButtonRelease-1>", self._rilascia)
        self.bind("<FocusIn>", lambda _e: self._imposta_fuoco(True))
        self.bind("<FocusOut>", lambda _e: self._imposta_fuoco(False))
        self.bind("<space>", self._da_tastiera)
        self.bind("<Return>", self._da_tastiera)

    def _disponi(self):
        w, h = self.winfo_width(), self.winfo_height()
        self._rett.posiziona(0, 0, w, h)
        self.coords(self._testo, w // 2, h // 2 + (1 if self._premuto > 0.5 else 0))

    def _verso(self, campo, arrivo, durata):
        partenza = getattr(self, campo)

        def passo(t):
            setattr(self, campo, partenza + (arrivo - partenza) * t)
            self._colora()

        self.anima(campo, durata, passo)

    def _colora(self):
        fondo = mescola(mescola(self._base, self._acceso, self._hover), "#000000", self._premuto * 0.19)
        visibile = self._vista * (1.0 if self._attivo else 0.5)
        fondo = mescola(self.sfondo, fondo, visibile)
        self._rett.colora(fondo, bordo=Tema.TESTO if self._fuoco else None)
        self.itemconfigure(self._testo, fill=mescola(fondo, self._inchiostro, visibile))
        self._disponi()

    def _imposta_fuoco(self, fuoco):
        self._fuoco = fuoco
        self._colora()

    def _rilascia(self, e):
        self._verso("_premuto", 0.0, 180)
        if 0 <= e.x < self.winfo_width() and 0 <= e.y < self.winfo_height():
            self._esegui()

    def _da_tastiera(self, _e):
        self._esegui()
        return "break"

    def _esegui(self):
        if self._attivo:
            self.command()

    def configura(self, testo=None, attivo=None):
        if testo is not None:
            self.itemconfigure(self._testo, text=testo)
        if attivo is not None:
            self._attivo = attivo
            self.configure(cursor="hand2" if attivo else "arrow")
            self._colora()

    def appari(self):
        self._vista = 0.0
        self._colora()
        self._verso("_vista", 1.0, 200)


class Segmento(Tela):
    """Scelta esclusiva con cursore che scivola. `opzioni` è una lista di (valore, testo)."""

    def __init__(self, parent, anim, opzioni, valore, command=None, sfondo=Tema.SFONDO,
                 larghezza=110, altezza=36, dim=13, colori=None, cifre=False):
        self.opzioni = opzioni
        self._passo_x = px(larghezza)
        self._m = px(3)
        super().__init__(
            parent, anim, sfondo, width=self._passo_x * len(opzioni) + 2 * self._m,
            height=px(altezza), cursor="hand2", takefocus=1
        )
        self.valore = valore
        self.command = command
        self.disabilitate = set()
        self._colori = colori or {}
        self._hover = None
        h = px(altezza)
        self._alto = h - 2 * self._m
        self._fondo = Rettangolo(self, px(10), Tema.CONTROLLO, sfondo)
        self._fondo.posiziona(0, 0, self._passo_x * len(opzioni) + 2 * self._m, h)
        self._cursore = Rettangolo(self, px(8), "#35415C", Tema.CONTROLLO)
        self._x = self._m + max(0, self._indice(valore)) * self._passo_x
        self._testi = [
            self.create_text(self._m + (i + 0.5) * self._passo_x, h // 2, text=t, font=font(dim, True))
            for i, (_v, t) in enumerate(opzioni)
        ]
        self._disegna()
        self.bind("<Button-1>", lambda e: self._scegli_indice(self._sotto(e.x)))
        self.bind("<Motion>", lambda e: self._imposta_hover(self._sotto(e.x)))
        self.bind("<Leave>", lambda _e: self._imposta_hover(None))
        self.bind("<Left>", lambda _e: self._sposta(-1))
        self.bind("<Right>", lambda _e: self._sposta(1))
        self.bind("<FocusIn>", lambda _e: self._fondo.colora(bordo=Tema.TESTO_3))
        self.bind("<FocusOut>", lambda _e: self._fondo.colora(bordo=None))
        if cifre:
            self.bind("<Key>", self._su_cifra)

    def _indice(self, valore):
        return next((i for i, (v, _t) in enumerate(self.opzioni) if v == valore), -1)

    def _sotto(self, x):
        return max(0, min(len(self.opzioni) - 1, (x - self._m) // self._passo_x))

    def _imposta_hover(self, i):
        if i != self._hover:
            self._hover = i
            self._disegna()

    def _su_cifra(self, e):
        if e.char and e.char in "0123456789":
            i = self._indice(int(e.char))
            if i >= 0:
                self._scegli_indice(i)

    def _sposta(self, verso):
        i = self._indice(self.valore) + verso
        while 0 <= i < len(self.opzioni):
            if self.opzioni[i][0] not in self.disabilitate:
                self._scegli_indice(i)
                break
            i += verso
        return "break"

    def _scegli_indice(self, i):
        valore = self.opzioni[i][0]
        if valore in self.disabilitate or valore == self.valore:
            return
        self.imposta(valore)
        if self.command:
            self.command(valore)

    def imposta(self, valore, disabilitate=None):
        if disabilitate is not None:
            self.disabilitate = set(disabilitate)
        prima_scelta = self.valore is None
        self.valore = valore
        i = self._indice(valore)
        if i < 0:
            self._disegna()
            return
        arrivo = self._m + i * self._passo_x
        partenza = arrivo if prima_scelta else self._x

        def passo(t):
            self._x = partenza + (arrivo - partenza) * t
            self._disegna()

        self.anima("cursore", 260, passo, ease=esci_quinto)

    def _disegna(self):
        self._cursore.mostra(self.valore is not None)
        self._cursore.posiziona(self._x, self._m, self._passo_x, self._alto)
        for i, ((valore, _t), item) in enumerate(zip(self.opzioni, self._testi)):
            vicinanza = 0.0 if self.valore is None else max(
                0.0, 1 - abs(self._m + i * self._passo_x - self._x) / self._passo_x)
            spento = Tema.TESTO if i == self._hover else Tema.TESTO_2
            if valore in self.disabilitate:
                spento = "#3F4A60"
            self.itemconfigure(item, fill=mescola(spento, self._colori.get(valore, Tema.TESTO), vicinanza))


class Interruttore(Tela):
    def __init__(self, parent, anim, testo, acceso, command, sfondo=Tema.SCHEDA):
        self._font = tkfont.Font(font=font(12))
        self._largo, self._alto = px(34), px(20)
        super().__init__(
            parent, anim, sfondo, height=px(32), cursor="hand2", takefocus=1,
            width=self._largo + px(10) + self._font.measure(testo)
        )
        self.acceso = acceso
        self.command = command
        self._t = 1.0 if acceso else 0.0
        self._y = (px(32) - self._alto) // 2
        self._pista = Rettangolo(self, self._alto // 2, Tema.PISTA, sfondo)
        self._pomello = Rettangolo(self, self._alto, Tema.TESTO, Tema.PISTA)
        self._testo = self.create_text(self._largo + px(10), px(16), text=testo, anchor="w", font=self._font)
        self._disegna()
        self.bind("<Button-1>", self._cambia)
        self.bind("<space>", self._cambia)
        self.bind("<FocusIn>", lambda _e: self._pista.colora(bordo=Tema.TESTO))
        self.bind("<FocusOut>", lambda _e: self._pista.colora(bordo=None))

    def _cambia(self, _e):
        self.acceso = not self.acceso
        partenza, arrivo = self._t, 1.0 if self.acceso else 0.0

        def passo(t):
            self._t = partenza + (arrivo - partenza) * t
            self._disegna()

        self.anima("stato", 240, passo)
        self.command(self.acceso)

    def _disegna(self):
        colore = mescola(Tema.PISTA, "#2FA876", self._t)
        self._pista.colora(colore)
        self._pista.posiziona(0, self._y, self._largo, self._alto)
        m = px(3)
        d = self._alto - 2 * m
        self._pomello.colora(mescola(Tema.TESTO_2, "#FFFFFF", self._t), colore)
        self._pomello.posiziona(m + (self._largo - 2 * m - d) * self._t, self._y + m, d, d)
        self.itemconfigure(self._testo, fill=mescola(Tema.TESTO_3, Tema.TESTO, self._t))


class Campo(Tela):
    """Casella di testo arrotondata con bordo che si accende quando è attiva."""

    def __init__(self, parent, anim, variabile, larghezza=100, sfondo=Tema.SCHEDA, allinea="center", forte=True):
        super().__init__(parent, anim, sfondo, width=px(larghezza), height=px(36))
        self._rett = Rettangolo(self, px(9), Tema.CONTROLLO, sfondo, Tema.BORDO)
        self._rett.posiziona(0, 0, px(larghezza), px(36))
        self.entry = tk.Entry(
            self, textvariable=variabile, font=font(14, forte), justify=allinea, relief="flat", bd=0,
            highlightthickness=0, bg=Tema.CONTROLLO, fg=Tema.TESTO, insertbackground=Tema.ORO,
            selectbackground="#4A5878", selectforeground=Tema.TESTO
        )
        self.create_window(px(larghezza) // 2, px(18), window=self.entry, width=px(larghezza - 16), height=px(24))
        self._t = 0.0
        self.entry.bind("<FocusIn>", lambda _e: self._fuoco(1.0))
        self.entry.bind("<FocusOut>", lambda _e: self._fuoco(0.0))

    def _fuoco(self, arrivo):
        partenza = self._t

        def passo(t):
            self._t = partenza + (arrivo - partenza) * t
            self._rett.colora(bordo=mescola(Tema.BORDO, Tema.ORO, self._t))

        self.anima("fuoco", 160, passo)

    def seleziona(self):
        self.entry.focus_set()
        self.entry.select_range(0, tk.END)


def formatta(numero):
    """Separatore delle migliaia della lingua attiva: 45.000 in italiano, 45,000 in inglese."""
    testo = f"{int(round(numero)):,}"
    return testo if i18n.lingua() == "en" else testo.replace(",", ".")


class Riquadro(Scheda):
    """Risorsa con icona e numero che scorre fino al nuovo valore."""

    def __init__(self, parent, anim, tipo_icona, titolo, colore):
        super().__init__(parent, anim, height=px(72), width=px(120))
        lato = px(36)
        self._icona_ref = icona(tipo_icona, lato, Tema.SCHEDA)
        self._icona = self.create_image(0, 0, image=self._icona_ref, anchor="w")
        self._numero = self.create_text(0, 0, text="0", anchor="w", font=font(21, True), fill=colore)
        self._titolo = self.create_text(0, 0, text=titolo, anchor="w", font=font(12), fill=Tema.TESTO_2)
        self._valore = 0

    def disponi(self, _w, h):
        self.coords(self._icona, px(13), h // 2)
        self.coords(self._numero, px(60), h // 2 - px(9))
        self.coords(self._titolo, px(60), h // 2 + px(14))

    def imposta(self, valore):
        partenza = self._valore

        def passo(t):
            self._valore = partenza + (valore - partenza) * t
            self.itemconfigure(self._numero, text=formatta(self._valore))

        self.anima("numero", 650, passo, ease=esci_quinto)


# =============================================================================
# TABELLA
# =============================================================================
class Tabella(Tela):
    """Tabella con scorrimento al pixel. Disegna solo le righe visibili, quindi regge migliaia di run.

    Ogni riga è un dizionario: {"celle": [(testo, colore), ...]}.
    La colonna di tipo "score" usa il grassetto.
    La colonna di tipo "aiuto" mostra accanto al testo un piccolo "?" che chiama al_aiuto(indice).
    """

    def __init__(self, parent, anim, colonne, vuoto, al_cambio=None, al_doppio=None, al_canc=None, al_aiuto=None):
        super().__init__(parent, anim, Tema.SCHEDA, height=px(120), takefocus=1)
        self.colonne = colonne  # (titolo, peso, allineamento, tipo)
        self.righe = []
        self.selezionata = None
        self.al_cambio = al_cambio
        self.al_doppio = al_doppio
        self.al_canc = al_canc
        self.al_aiuto = al_aiuto
        self._col_aiuto = next((i for i, c in enumerate(colonne) if c[3] == "aiuto"), None)
        self._aiuto_sotto = None

        self.alt = px(40)
        self.testa = px(34)
        self._y = self._meta = 0.0
        self._ultimo = 0.0
        self._slot = []
        self._x_col = []
        self._hover = None
        self._hover_y = 0.0
        self._hover_t = 0.0
        self._lampo = (None, 0.0)
        self._cascata = 1.0
        self._barra_t = 0.0
        self._presa = None
        self._mouse = None

        self._r_hover = Rettangolo(self, px(8), Tema.SCHEDA, Tema.SCHEDA)
        self._r_sel = Rettangolo(self, px(8), "#26304A", Tema.SCHEDA)
        self._r_lampo = Rettangolo(self, px(8), Tema.SCHEDA, Tema.SCHEDA)
        for r in (self._r_hover, self._r_sel, self._r_lampo):
            r.mostra(False)
        self._copri = self.create_rectangle(0, 0, 0, 0, fill=Tema.SCHEDA, outline="", tags="testa")
        self._linea = self.create_rectangle(0, 0, 0, 0, fill=Tema.BORDO, outline="", tags="testa")
        self._titoli = [
            self.create_text(0, 0, text=c[0], anchor=c[2], font=font(12), fill=Tema.TESTO_3, tags="testa")
            for c in colonne
        ]
        self._vuoto = self.create_text(0, 0, text=vuoto, font=font(13), fill=Tema.TESTO_2, justify="center")
        self._barra = Rettangolo(self, px(4), Tema.PISTA, Tema.SCHEDA, tag=("barra",))

        self.bind("<Configure>", self._su_ridimensiona)
        self.bind("<MouseWheel>", lambda e: self._scorri(-e.delta / 120 * self.alt * 1.8))
        try:
            self.bind("<TouchpadScroll>", self._su_touchpad)  # solo Tk 9
        except tk.TclError:
            pass
        self.bind("<Motion>", self._su_movimento)
        self.bind("<Leave>", self._su_uscita)
        self.bind("<ButtonPress-1>", self._su_click)
        self.bind("<B1-Motion>", self._su_trascina)
        self.bind("<ButtonRelease-1>", self._su_rilascio)
        self.bind("<Double-Button-1>", self._su_doppio)
        self.bind("<Up>", lambda _e: self._muovi_selezione(-1))
        self.bind("<Down>", lambda _e: self._muovi_selezione(1))
        self.bind("<Prior>", lambda _e: self._scorri(-self._alt_vista()))
        self.bind("<Next>", lambda _e: self._scorri(self._alt_vista()))
        self.bind("<Home>", lambda _e: self._scorri(-1e9))
        self.bind("<End>", lambda _e: self._scorri(1e9))
        self.bind("<Escape>", lambda _e: self.seleziona(None))
        self.bind("<Return>", lambda _e: self._attiva(self.al_doppio))
        self.bind("<Delete>", lambda _e: self._attiva(self.al_canc))
        self.bind("<question>", lambda _e: self._apri_aiuto(self.selezionata))

    # ---------- dati ----------
    def imposta_righe(self, righe, cascata=False, selezionata=None):
        self.righe = righe
        if self._col_aiuto is not None:
            # Il "?" va subito dopo il testo più largo della colonna, uguale per tutte le righe
            misura = tkfont.Font(font=font(13, True))
            self._largo_aiuto = max(
                [misura.measure(r["celle"][self._col_aiuto][0]) for r in righe] + [px(40)])
        self._hover = None
        self._hover_t = 0.0
        for s in self._slot:
            s["idx"] = None
        self._y = self._meta = 0.0 if cascata else self._limita(self._meta)
        self.anim.ferma((str(self), "scorri"))
        if cascata:
            self._cascata = 0.0

            def passo(t):
                self._cascata = t
                self._disegna()

            self.anima("cascata", 620, passo, ease=lineare)
        self.seleziona(selezionata)

    def evidenzia(self, indice):
        """Porta in vista una riga e la fa lampeggiare una volta."""
        self._mostra_riga(indice)

        def passo(t):
            self._lampo = (indice, 1 - t)
            self._disegna()

        self.anima("lampo", 1300, passo, ease=lineare)

    def seleziona(self, indice):
        self.selezionata = indice
        self._disegna()
        if self.al_cambio:
            self.al_cambio(indice)

    def _attiva(self, azione):
        if azione and self.selezionata is not None:
            azione()

    # ---------- scorrimento ----------
    def _alt_vista(self):
        return max(1, self.winfo_height() - self.testa)

    def _max_y(self):
        return max(0, len(self.righe) * self.alt - self._alt_vista())

    def _limita(self, y):
        return max(0.0, min(float(self._max_y()), y))

    def _su_touchpad(self, e):
        dy = ((e.delta & 0xFFFF) ^ 0x8000) - 0x8000
        self._scorri(-dy)

    def _scorri(self, delta):
        self._vai_a(self._meta + delta)
        return "break"

    def _vai_a(self, y, subito=False):
        self._meta = self._limita(y)
        if subito or self.anim.ridotto:
            self._y = self._meta
            self._disegna()
            return
        if abs(self._meta - self._y) < 0.5:
            return
        self._ultimo = time.perf_counter()

        def passo(_t):
            ora = time.perf_counter()
            self._y += (self._meta - self._y) * (1 - math.exp(-(ora - self._ultimo) * 14))
            self._ultimo = ora
            if abs(self._meta - self._y) < 0.5:
                self._y = self._meta
                self.anim.ferma((str(self), "scorri"))
            # L'evidenza resta sotto il puntatore anche mentre le righe scorrono
            if self._mouse and self._hover is not None:
                i = self._riga_sotto(*self._mouse)
                if i is not None and i != self._hover:
                    self.anim.ferma((str(self), "hover"))
                    self._hover, self._hover_y, self._hover_t = i, i * self.alt, 1.0
            self._disegna()

        self.anima("scorri", 60000, passo)

    def _mostra_riga(self, i):
        alto = i * self.alt
        if alto < self._meta:
            self._vai_a(alto)
        elif alto + self.alt > self._meta + self._alt_vista():
            self._vai_a(alto + self.alt - self._alt_vista())

    # ---------- mouse e tastiera ----------
    def _riga_sotto(self, x, y):
        if y < self.testa or x > self.winfo_width() - px(14):
            return None
        i = int((y - self.testa + self._y) // self.alt)
        return i if 0 <= i < len(self.righe) else None

    def _su_movimento(self, e):
        self._mouse = (e.x, e.y)
        self._imposta_barra(e.x > self.winfo_width() - px(16))
        self._imposta_hover(self._riga_sotto(e.x, e.y))
        self._imposta_aiuto_sotto(self._aiuto_in(e.x, e.y))

    def _su_uscita(self, _e):
        self._mouse = None
        self._imposta_hover(None)
        self._imposta_aiuto_sotto(None)

    # ---------- pulsante "?" ----------
    def _centro_aiuto(self):
        """Ascissa del "?": subito dopo il testo della colonna di tipo "aiuto"."""
        return self._x_col[self._col_aiuto] + getattr(self, "_largo_aiuto", px(40)) + px(16)

    def _aiuto_in(self, x, y):
        """Indice della riga se il puntatore è sul testo del bilancio o sul suo "?"."""
        if self._col_aiuto is None or self.al_aiuto is None or not self._x_col:
            return None
        if not (self._x_col[self._col_aiuto] - px(4) <= x <= self._centro_aiuto() + px(12)):
            return None
        return self._riga_sotto(x, y)

    def _imposta_aiuto_sotto(self, i):
        if i == self._aiuto_sotto:
            return
        self._aiuto_sotto = i
        self.configure(cursor="hand2" if i is not None else "")
        for slot in self._slot:
            self._colora_aiuto(slot)

    def _colora_aiuto(self, slot):
        if "aiuto" not in slot or slot["idx"] is None:
            return
        cerchio, segno = slot["aiuto"]
        fade = slot["fade"] or 0.0
        acceso = slot["idx"] == self._aiuto_sotto
        self.itemconfigure(
            cerchio, outline=mescola(Tema.SCHEDA, Tema.TESTO_2 if acceso else "#3F4A60", fade),
            fill=mescola(Tema.SCHEDA, Tema.CONTROLLO_HOVER, fade) if acceso else "")
        self.itemconfigure(segno, fill=mescola(Tema.SCHEDA, Tema.TESTO if acceso else Tema.TESTO_3, fade))

    def _apri_aiuto(self, i):
        if self.al_aiuto is not None and i is not None and 0 <= i < len(self.righe):
            self.al_aiuto(i)

    def _imposta_barra(self, accesa):
        arrivo = 1.0 if accesa or self._presa is not None else 0.0
        if getattr(self, "_barra_meta", 0.0) == arrivo:
            return
        self._barra_meta = arrivo
        partenza = self._barra_t

        def passo(t):
            self._barra_t = partenza + (arrivo - partenza) * t
            self._disegna_barra()

        self.anima("barra", 160, passo)

    def _imposta_hover(self, i):
        if i is None:
            self._imposta_barra(False)
        if i == self._hover:
            return
        visibile = self._hover is not None
        self._hover = i
        t0 = self._hover_t
        t1 = 0.0 if i is None else 1.0
        y1 = self._hover_y if i is None else i * self.alt
        y0 = self._hover_y if visibile else y1

        def passo(t):
            self._hover_t = t0 + (t1 - t0) * t
            self._hover_y = y0 + (y1 - y0) * t
            self._disegna_evidenze()

        self.anima("hover", 170, passo)

    def _su_click(self, e):
        self.focus_set()
        if e.x > self.winfo_width() - px(16) and self._max_y() > 0:
            alto, lungo = self._geometria_barra()
            self._presa = e.y - alto if alto <= e.y <= alto + lungo else lungo / 2
            self._su_trascina(e)
            return
        i = self._riga_sotto(e.x, e.y)
        if i is not None:
            self.seleziona(i)
            if self._aiuto_in(e.x, e.y) is not None:
                self._apri_aiuto(i)

    def _su_trascina(self, e):
        if self._presa is None:
            return
        _alto, lungo = self._geometria_barra()
        corsa = max(1, self._alt_vista() - px(8) - lungo)
        self._vai_a((e.y - self._presa - self.testa - px(4)) / corsa * self._max_y(), subito=True)

    def _su_rilascio(self, e):
        if self._presa is not None:
            self._presa = None
            self._imposta_barra(e.x > self.winfo_width() - px(16))

    def _su_doppio(self, e):
        if self._riga_sotto(e.x, e.y) is not None:
            self._attiva(self.al_doppio)

    def _muovi_selezione(self, verso):
        if self.righe:
            i = 0 if self.selezionata is None else max(0, min(len(self.righe) - 1, self.selezionata + verso))
            self.seleziona(i)
            self._mostra_riga(i)
        return "break"

    # ---------- disegno ----------
    def _su_ridimensiona(self, e):
        m, totale = px(14), sum(c[1] for c in self.colonne)
        utile = e.width - 2 * m - px(16)
        self._x_col = []
        x = m
        for (_t, peso, anc, _tipo), item in zip(self.colonne, self._titoli):
            largo = utile * peso / totale
            xc = int(x if anc == "w" else x + largo)
            self._x_col.append(xc)
            self.coords(item, xc, self.testa // 2 - px(2))
            x += largo
        self.coords(self._copri, 0, 0, e.width, self.testa)
        self.coords(self._linea, m, self.testa - max(1, px(1)), e.width - m, self.testa)
        self.coords(self._vuoto, e.width // 2, self.testa + (e.height - self.testa) // 2)

        servono = self._alt_vista() // self.alt + 2
        while len(self._slot) < servono:
            self._slot.append(self._crea_slot())
        for s in self._slot:
            s["idx"] = None
        self.tag_raise("testa")
        self.tag_raise("barra")
        self._y = self._meta = self._limita(self._meta)
        self._disegna()

    def _crea_slot(self):
        testi = [
            self.create_text(0, 0, anchor=c[2], font=font(13, c[3] in ("score", "aiuto")), state="hidden")
            for c in self.colonne
        ]
        slot = {"idx": None, "y": None, "fade": None, "testi": testi, "mostrato": False}
        if self._col_aiuto is not None and self.al_aiuto is not None:
            slot["aiuto"] = (
                self.create_oval(0, 0, 0, 0, width=max(1, px(1)), fill="", state="hidden"),
                self.create_text(0, 0, text="?", font=font(11, True), state="hidden"),
            )
        return slot

    def _oggetti_slot(self, slot):
        return slot["testi"] + list(slot.get("aiuto", ()))

    def _disegna(self):
        if not self._x_col:
            return
        self.itemconfigure(self._vuoto, state="hidden" if self.righe else "normal")
        n = len(self._slot)
        prima = int(self._y // self.alt)
        visibili = set()
        for i in range(prima, min(len(self.righe), prima + n)):
            slot = self._slot[i % n]
            visibili.add(i % n)
            # Ogni riga entra poco dopo la precedente
            t = 1.0
            if self._cascata < 1.0:
                t = esci_cubico(max(0.0, min(1.0, (self._cascata * 620 - (i - prima) * 26) / 300)))
            self._disegna_riga(slot, i, int(self.testa + i * self.alt - self._y + (1 - t) * px(16)), round(t * 8) / 8)
        for k, slot in enumerate(self._slot):
            if k not in visibili and slot["mostrato"]:
                slot["mostrato"] = False
                slot["idx"] = None
                for item in self._oggetti_slot(slot):
                    self.itemconfigure(item, state="hidden")
        self._disegna_evidenze()
        self._disegna_barra()

    def _disegna_riga(self, slot, i, y, fade):
        riga = self.righe[i]
        nuovo = slot["idx"] != i
        if nuovo or slot["y"] != y:
            yc = y + self.alt // 2
            for x, item in zip(self._x_col, slot["testi"]):
                self.coords(item, x, yc)
            if "aiuto" in slot:
                cx, r = self._centro_aiuto(), px(8)
                self.coords(slot["aiuto"][0], cx - r, yc - r, cx + r, yc + r)
                self.coords(slot["aiuto"][1], cx, yc)
            slot["y"] = y
        if nuovo or slot["fade"] != fade:
            for (testo, colore), item in zip(riga["celle"], slot["testi"]):
                self.itemconfigure(item, text=testo, fill=mescola(Tema.SCHEDA, colore, fade), state="normal")
            slot["fade"], slot["idx"], slot["mostrato"] = fade, i, True
            if "aiuto" in slot:
                for item in slot["aiuto"]:
                    self.itemconfigure(item, state="normal")
                self._colora_aiuto(slot)

    def _disegna_evidenze(self):
        x, w = px(4), self.winfo_width() - px(20)
        colore_hover = mescola(Tema.SCHEDA, "#1C2332", self._hover_t)
        self._r_hover.mostra(self._hover_t > 0.02)
        self._r_hover.colora(colore_hover)
        y_hover = self.testa + self._hover_y - self._y
        self._r_hover.posiziona(x, y_hover + 1, w, self.alt - 2)

        sel = self.selezionata
        self._r_sel.mostra(sel is not None)
        if sel is not None:
            self._r_sel.posiziona(x, self.testa + sel * self.alt - self._y + 1, w, self.alt - 2)

        idx, forza = self._lampo
        lampo_attivo = idx is not None and forza > 0.02 and idx != sel
        colore_lampo = mescola(Tema.SCHEDA, "#4A3C22", forza)
        self._r_lampo.mostra(lampo_attivo)
        if lampo_attivo:
            self._r_lampo.colora(colore_lampo)
            self._r_lampo.posiziona(x, self.testa + idx * self.alt - self._y + 1, w, self.alt - 2)


    def _geometria_barra(self):
        pista = self._alt_vista() - px(8)
        totale = max(1, len(self.righe) * self.alt)
        lungo = max(px(30), pista * min(1.0, self._alt_vista() / totale))
        frazione = self._y / self._max_y() if self._max_y() else 0
        return self.testa + px(4) + (pista - lungo) * frazione, lungo

    def _disegna_barra(self):
        self._barra.mostra(self._max_y() > 0)
        alto, lungo = self._geometria_barra()
        largo = px(4) + round(px(3) * self._barra_t)
        self._barra.colora(mescola("#303B50", Tema.TESTO_3, self._barra_t))
        self._barra.posiziona(self.winfo_width() - px(5) - largo, alto, largo, lungo)


# =============================================================================
# AVVISI E FINESTRE
# =============================================================================
class Avviso(Tela):
    """Messaggio che sale dal fondo del pannello e sparisce da solo."""

    def __init__(self, parent, anim):
        super().__init__(parent, anim, Tema.SCHEDA, height=px(42))
        self._rett = Rettangolo(self, px(12), "#2A3550", Tema.SCHEDA, "#3B4867")
        self._punto = Rettangolo(self, px(4), Tema.VERDE, "#2A3550")
        self._testo = self.create_text(px(34), px(21), anchor="w", font=font(13, True), fill=Tema.TESTO)
        self._timer = None
        self._pos = px(60)
        self.bind("<Destroy>", self._su_distruggi, add="+")

    def _su_distruggi(self, e):
        if e.widget is self and self._timer:
            self.after_cancel(self._timer)
            self._timer = None

    def mostra(self, testo, colore=Tema.VERDE):
        self.itemconfigure(self._testo, text=testo)
        x1, _y1, x2, _y2 = self.bbox(self._testo)
        w = x2 - x1 + px(54)
        self.configure(width=w)
        self._rett.posiziona(0, 0, w, px(42))
        self._punto.colora(colore)
        self._punto.posiziona(px(16), px(17), px(8), px(8))
        tk.Misc.tkraise(self)
        self._muovi(-px(16), 340)
        if self._timer:
            self.after_cancel(self._timer)
        self._timer = self.after(3000, lambda: self._muovi(px(60), 260))

    def _muovi(self, arrivo, durata):
        partenza = self._pos

        def passo(t):
            self._pos = partenza + (arrivo - partenza) * t
            if self._pos >= px(50):
                self.place_forget()
            else:
                self.place(relx=0.5, rely=1.0, y=int(self._pos), anchor="s")

        self.anima("posizione", durata, passo, ease=esci_quinto)


def colora_barra_titolo(finestra, colore):
    """Colora la barra del titolo di Windows 10/11."""
    try:
        finestra.update_idletasks()
        hwnd = ctypes.windll.user32.GetParent(finestra.winfo_id()) or finestra.winfo_id()
        r, g, b = _rgb(colore)
        for attributo, valore in ((20, 1), (35, (b << 16) | (g << 8) | r)):
            v = ctypes.c_int(valore)
            ctypes.windll.dwmapi.DwmSetWindowAttribute(hwnd, attributo, ctypes.byref(v), ctypes.sizeof(v))
    except Exception:
        pass


class Finestra(tk.Toplevel):
    """Finestra secondaria centrata sulla principale, con dissolvenza in apertura e chiusura."""

    def __init__(self, parent, anim, titolo, modale=True, sfondo=Tema.SFONDO):
        super().__init__(parent, bg=sfondo)
        self.withdraw()
        self.title(titolo)
        self.anim = anim
        self.genitore = parent
        self.modale = modale
        self.in_chiusura = False
        self.protocol("WM_DELETE_WINDOW", self.chiudi)
        self.bind("<Escape>", lambda _e: self.chiudi())

        root_win = parent.winfo_toplevel()
        if hasattr(root_win, "_icona_app"):
            self.iconphoto(False, root_win._icona_app)
        if hasattr(root_win, "_percorso_ico"):
            try:
                self.iconbitmap(root_win._percorso_ico)
            except Exception:
                pass

    def apri(self, fuoco=None, dimensioni=None):
        self.update_idletasks()
        p = self.genitore
        w, h = dimensioni or (self.winfo_reqwidth(), self.winfo_reqheight())
        x = max(0, p.winfo_rootx() + (p.winfo_width() - w) // 2)
        y = max(0, p.winfo_rooty() + (p.winfo_height() - h) // 2)
        self.geometry(f"{w}x{h}+{x}+{y + px(14)}")
        self.transient(p)
        self.attributes("-alpha", 0.0)
        colora_barra_titolo(self, self["bg"])
        self.deiconify()
        # Finché la finestra è nascosta Windows può non aver ancora creato la cornice:
        # la colorazione va ripetuta quando è visibile, altrimenti a volte la barra resta bianca.
        colora_barra_titolo(self, self["bg"])
        self.after_idle(lambda: self.winfo_exists() and colora_barra_titolo(self, self["bg"]))
        if self.modale:
            self.wait_visibility()
            self.grab_set()
        (fuoco or self).focus_set()

        def passo(t):
            self.attributes("-alpha", t)
            self.geometry(f"+{x}+{y + round(px(14) * (1 - t))}")

        self.anim.avvia((str(self), "finestra"), 220, passo)

    def chiudi(self):
        if self.in_chiusura:
            return
        self.in_chiusura = True
        if self.modale:
            self.grab_release()
            if isinstance(self.genitore, Finestra) and self.genitore.modale and self.genitore.winfo_exists():
                self.genitore.grab_set()
        self.anim.avvia(
            (str(self), "finestra"), 130,
            lambda t: self.attributes("-alpha", 1 - t), fine=self.destroy
        )


class MenuTendina(Tela):
    """Menu a tendina custom con angoli arrotondati e popup coerente con Tema."""

    def __init__(self, parent, anim, opzioni, valore, command=None, sfondo=Tema.SFONDO,
                 larghezza=180, altezza=36, dim=13):
        self._largo = px(larghezza)
        self._alto = px(altezza)
        super().__init__(
            parent, anim, sfondo, width=self._largo, height=self._alto,
            cursor="hand2", takefocus=1
        )
        self.opzioni = list(opzioni)
        self.valore = valore
        self.command = command
        self._hover = 0.0
        self._aperto = False
        self._popup = None
        self._chiuso_alle = 0.0

        self._rett = Rettangolo(self, px(10), Tema.CONTROLLO, sfondo, Tema.BORDO)
        self._rett.posiziona(0, 0, self._largo, self._alto)
        self._testo = self.create_text(
            px(14), self._alto // 2, text=self._etichetta_per(valore),
            anchor="w", font=font(dim, True), fill=Tema.TESTO
        )
        cx, cy = self._largo - px(16), self._alto // 2
        self._freccia = self.create_polygon(
            cx - px(4), cy - px(2), cx + px(4), cy - px(2), cx, cy + px(3),
            fill=Tema.TESTO_2, outline=""
        )

        self.bind("<Enter>", lambda _e: self._verso("_hover", 1.0, 140))
        self.bind("<Leave>", lambda _e: self._verso("_hover", 0.0, 220))
        self.bind("<Button-1>", self._toggle_popup)
        self.bind("<space>", self._toggle_popup)
        self.bind("<Return>", self._toggle_popup)
        self.bind("<FocusIn>", lambda _e: self._colora())
        self.bind("<FocusOut>", lambda _e: self._colora())

    def _etichetta_per(self, valore):
        return next((t for v, t in self.opzioni if v == valore), self.opzioni[0][1] if self.opzioni else "")

    def _verso(self, campo, arrivo, durata):
        partenza = getattr(self, campo)

        def passo(t):
            setattr(self, campo, partenza + (arrivo - partenza) * t)
            self._colora()

        self.anima(campo, durata, passo)

    def _colora(self):
        t = 1.0 if self._aperto else self._hover
        fondo = mescola(Tema.CONTROLLO, Tema.CONTROLLO_HOVER, t)
        bordo = Tema.ORO if self._aperto else (Tema.TESTO_3 if self.focus_get() is self else Tema.BORDO)
        self._rett.colora(fondo, bordo=bordo)
        self.itemconfigure(self._freccia, fill=Tema.ORO if self._aperto else Tema.TESTO_2)

    def imposta_opzioni(self, opzioni, valore=None):
        self.opzioni = list(opzioni)
        if valore is not None:
            self.valore = valore
        elif not any(v == self.valore for v, _t in self.opzioni) and self.opzioni:
            self.valore = self.opzioni[0][0]
        self.itemconfigure(self._testo, text=self._etichetta_per(self.valore))

    def imposta(self, valore):
        self.valore = valore
        self.itemconfigure(self._testo, text=self._etichetta_per(valore))

    def _toggle_popup(self, _e=None):
        if self._aperto:
            self._chiudi_popup()
        elif time.perf_counter() - self._chiuso_alle > 0.25:
            # Il click sul pulsante chiude già il popup (perde il fuoco): non va riaperto subito
            self._apri_popup()
        return "break"

    def _apri_popup(self):
        if self._aperto or not self.opzioni:
            return
        self._aperto = True
        self._colora()

        riga_h = px(34)
        pad = px(6)
        w = self._largo
        h = len(self.opzioni) * riga_h + 2 * pad

        pop = tk.Toplevel(self)
        pop.withdraw()
        pop.overrideredirect(True)
        pop.configure(bg=Tema.SFONDO)
        self._popup = pop

        x = self.winfo_rootx()
        y = self.winfo_rooty() + self._alto + px(4)
        pop.geometry(f"{w}x{h}+{x}+{y}")

        tela = tk.Canvas(pop, bg=Tema.SFONDO, width=w, height=h, highlightthickness=0, bd=0)
        tela.pack(fill=tk.BOTH, expand=True)
        pannello = Rettangolo(tela, px(10), Tema.SCHEDA, Tema.SFONDO, Tema.BORDO)
        pannello.posiziona(0, 0, w, h)

        righe_ui = []
        for idx, (val, testo) in enumerate(self.opzioni):
            ry = pad + idx * riga_h
            sel = (val == self.valore)
            bg_item = Rettangolo(tela, px(7), "#26304A" if sel else Tema.SCHEDA, Tema.SCHEDA)
            bg_item.posiziona(pad, ry, w - 2 * pad, riga_h)
            bg_item.mostra(sel)
            lbl = tela.create_text(
                px(14), ry + riga_h // 2, text=testo, anchor="w",
                font=font(13, sel), fill=Tema.ORO if sel else Tema.TESTO
            )
            righe_ui.append((val, testo, bg_item, lbl, sel))

        def su_movimento(e):
            idx = (e.y - pad) // riga_h
            for i, (_v, _t, bg_item, _lbl, sel) in enumerate(righe_ui):
                if i == idx:
                    bg_item.colora("#26304A" if sel else Tema.CONTROLLO)
                    bg_item.mostra(True)
                else:
                    bg_item.colora("#26304A")
                    bg_item.mostra(sel)

        def su_click(e):
            idx = (e.y - pad) // riga_h
            if 0 <= idx < len(righe_ui):
                val, testo, *_ = righe_ui[idx]
                self.valore = val
                self.itemconfigure(self._testo, text=testo)
                self._chiudi_popup()
                if self.command:
                    self.command(val)
            else:
                self._chiudi_popup()

        tela.bind("<Motion>", su_movimento)
        tela.bind("<Button-1>", su_click)
        pop.bind("<Escape>", lambda _e: self._chiudi_popup())
        pop.bind("<FocusOut>", lambda _e: self._chiudi_popup())

        pop.deiconify()
        pop.lift()
        pop.focus_force()

    def _chiudi_popup(self):
        if not self._aperto:
            return
        self._aperto = False
        self._chiuso_alle = time.perf_counter()
        self._colora()
        if self._popup is not None:
            try:
                self._popup.destroy()
            except tk.TclError:
                pass
            self._popup = None


class BottoneIcona(Tela):
    """Pulsante rotondo con sola icona, nello stile dei menu a tendina (es. apri cartella)."""

    def __init__(self, parent, anim, tipo_icona, command, sfondo=Tema.SFONDO, lato=36):
        self._lato = px(lato)
        super().__init__(parent, anim, sfondo, width=self._lato, height=self._lato, cursor="hand2", takefocus=1)
        self.command = command
        self._hover = 0.0
        self._rett = Rettangolo(self, self._lato // 2, Tema.CONTROLLO, sfondo, Tema.BORDO)
        self._rett.posiziona(0, 0, self._lato, self._lato)
        lato_icona = px(20)
        self._immagini = (icona(tipo_icona, lato_icona, Tema.CONTROLLO),
                          icona(tipo_icona + "_hover", lato_icona, Tema.CONTROLLO))
        self._icona = self.create_image(self._lato // 2, self._lato // 2, image=self._immagini[0])
        self.bind("<Enter>", lambda _e: self._verso(1.0, 140))
        self.bind("<Leave>", lambda _e: self._verso(0.0, 220))
        self.bind("<ButtonRelease-1>", self._rilascia)
        self.bind("<space>", lambda _e: self.command())
        self.bind("<Return>", lambda _e: self.command())
        self.bind("<FocusIn>", lambda _e: self._colora())
        self.bind("<FocusOut>", lambda _e: self._colora())

    def _verso(self, arrivo, durata):
        partenza = self._hover

        def passo(t):
            self._hover = partenza + (arrivo - partenza) * t
            self._colora()

        self.anima("hover", durata, passo)

    def _colora(self):
        bordo = mescola(Tema.BORDO, Tema.TESTO_3, self._hover)
        if self.focus_get() is self:
            bordo = Tema.TESTO_3
        self._rett.colora(bordo=bordo)
        self.itemconfigure(self._icona, image=self._immagini[1 if self._hover > 0.5 else 0])

    def _rilascia(self, e):
        if 0 <= e.x <= self.winfo_width() and 0 <= e.y <= self.winfo_height():
            self.command()


class SelettoreLingua(Tela):
    """Pulsante compatto con bandiera e menu a tendina per cambiare lingua."""

    def __init__(self, parent, anim, lingua_corrente, command, sfondo=Tema.SFONDO):
        self._largo, self._alto = px(56), px(36)
        super().__init__(
            parent, anim, sfondo, width=self._largo, height=self._alto,
            cursor="hand2", takefocus=1
        )
        self.lingua = lingua_corrente
        self.command = command
        self._hover = 0.0
        self._aperto = False
        self._popup = None
        self._chiuso_alle = 0.0

        self._rett = Rettangolo(self, px(10), Tema.CONTROLLO, sfondo, Tema.BORDO)
        self._rett.posiziona(0, 0, self._largo, self._alto)
        cx, cy = self._largo - px(12), self._alto // 2
        self._freccia = self.create_polygon(
            cx - px(3.5), cy - px(2), cx + px(3.5), cy - px(2), cx, cy + px(2.5),
            fill=Tema.TESTO_2, outline=""
        )
        self._disegna_bandiera(self, self.lingua, px(11), (self._alto - px(14)) // 2, px(22), px(14))

        self.bind("<Enter>", lambda _e: self._verso("_hover", 1.0, 140))
        self.bind("<Leave>", lambda _e: self._verso("_hover", 0.0, 220))
        self.bind("<Button-1>", self._toggle)

    @staticmethod
    def _disegna_bandiera(canvas, codice, x, y, w, h, tag="bandiera"):
        # L'immagine resta in memoria grazie alla cache di bandiera()
        canvas.create_image(int(x), int(y), image=bandiera(codice, int(w), int(h)), anchor="nw", tags=tag)

    def _verso(self, campo, arrivo, durata):
        partenza = getattr(self, campo)

        def passo(t):
            setattr(self, campo, partenza + (arrivo - partenza) * t)
            self._colora()

        self.anima(campo, durata, passo)

    def _colora(self):
        t = 1.0 if self._aperto else self._hover
        self._rett.colora(mescola(Tema.CONTROLLO, Tema.CONTROLLO_HOVER, t),
                          bordo=Tema.ORO if self._aperto else Tema.BORDO)
        self.itemconfigure(self._freccia, fill=Tema.ORO if self._aperto else Tema.TESTO_2)

    def _toggle(self, _e=None):
        if self._aperto:
            self._chiudi()
        elif time.perf_counter() - self._chiuso_alle > 0.25:
            self._apri()

    def _apri(self):
        self._aperto = True
        self._colora()
        opzioni = [("en", "English"), ("it", "Italiano")]
        riga_h, pad, w = px(34), px(6), px(124)
        h = len(opzioni) * riga_h + 2 * pad

        pop = tk.Toplevel(self)
        pop.withdraw()
        pop.overrideredirect(True)
        pop.configure(bg=Tema.SFONDO)
        self._popup = pop

        x = self.winfo_rootx() + self._largo - w
        y = self.winfo_rooty() + self._alto + px(4)
        pop.geometry(f"{w}x{h}+{x}+{y}")

        tela = tk.Canvas(pop, bg=Tema.SFONDO, width=w, height=h, highlightthickness=0, bd=0)
        tela.pack(fill=tk.BOTH, expand=True)
        Rettangolo(tela, px(10), Tema.SCHEDA, Tema.SFONDO, Tema.BORDO).posiziona(0, 0, w, h)

        righe = []
        for idx, (codice, nome) in enumerate(opzioni):
            ry = pad + idx * riga_h
            sel = (codice == self.lingua)
            bg = Rettangolo(tela, px(7), "#26304A" if sel else Tema.SCHEDA, Tema.SCHEDA)
            bg.posiziona(pad, ry, w - 2 * pad, riga_h)
            bg.mostra(sel)
            self._disegna_bandiera(tela, codice, px(14), ry + (riga_h - px(12)) // 2, px(20), px(12), tag=f"b{idx}")
            tela.create_text(px(42), ry + riga_h // 2, text=nome, anchor="w",
                             font=font(13, sel), fill=Tema.ORO if sel else Tema.TESTO)
            righe.append((codice, bg, sel))

        def su_muovi(e):
            idx = (e.y - pad) // riga_h
            for i, (_c, bg, sel) in enumerate(righe):
                bg.colora("#26304A" if sel else Tema.CONTROLLO)
                bg.mostra(i == idx or sel)

        def su_click(e):
            idx = (e.y - pad) // riga_h
            if 0 <= idx < len(righe):
                nuovo = righe[idx][0]
                self._chiudi()
                if nuovo != self.lingua:
                    self.lingua = nuovo
                    self.delete("bandiera")
                    self._disegna_bandiera(self, nuovo, px(11), (self._alto - px(14)) // 2, px(22), px(14))
                    self.command(nuovo)
            else:
                self._chiudi()

        tela.bind("<Motion>", su_muovi)
        tela.bind("<Button-1>", su_click)
        pop.bind("<Escape>", lambda _e: self._chiudi())
        pop.bind("<FocusOut>", lambda _e: self._chiudi())
        pop.deiconify()
        pop.lift()
        pop.focus_force()

    def _chiudi(self):
        if not self._aperto:
            return
        self._aperto = False
        self._chiuso_alle = time.perf_counter()
        self._colora()
        if self._popup is not None:
            try:
                self._popup.destroy()
            except tk.TclError:
                pass
            self._popup = None
