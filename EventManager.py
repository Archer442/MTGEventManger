from bisect import bisect_right
from datetime import datetime
from math import ceil, comb
import json
import os
import random
import re
import time

import percorsi


class EventManager:
    # Costanti di costo degli eventi e shop
    costo_oro = 2500
    costo_gemme = 375
    costo_busta_shop = 1000
    buste_per_golden = 10

    CARTELLA_DATI = percorsi.CARTELLA_DATI
    FILE_IMPORTATI = os.path.join(CARTELLA_DATI, "log_importati.txt")
    FILE_METODI = os.path.join(CARTELLA_DATI, "metodi_ingresso.json")

    CARTELLA_LOG_MTGA = percorsi.CARTELLA_LOG_MTGA
    PERCORSO_LOG_MTGA = os.path.join(CARTELLA_LOG_MTGA, "Player.log")
    PERCORSO_LOG_PRECEDENTE = os.path.join(CARTELLA_LOG_MTGA, "Player-prev.log")

    # Parole chiave di esclusione per evitare di importare BO3 o altri formati
    ESCLUSIONI_EVENTO = (
        "trad", "bo3", "bestof3", "alchemy", "historic", "timeless",
        "explorer", "pioneer", "brawl", "draft", "sealed", "mwm"
    )

    # Ricompense BO1: chiave = vittorie, valore = (gemme, buste, pip).
    # Se Wizards cambia i premi si aggiunge in fondo una voce con la data d'inizio, senza toccare
    # le precedenti: ogni run usa la tabella in vigore nel suo giorno e lo storico non cambia.
    tabelle_premi = [
        (datetime.min, {
            0: (25, 0, 0),
            1: (50, 0, 0),
            2: (75, 1, 0),
            3: (200, 1, 0),
            4: (300, 1, 0),
            5: (400, 2, 0),
            6: (450, 2, 0),
            7: (500, 3, 1)
        }),
    ]
    ricompense = tabelle_premi[-1][1]  # premi attuali, usati dal simulatore

    METODI_VALIDI = ("oro", "gemme")

    def __init__(self):
        """Inizializza il manager, crea la cartella dati se manca e carica il mese corrente."""
        os.makedirs(self.CARTELLA_DATI, exist_ok=True)

        self.modalita = "mese"
        self.mese_selezionato = datetime.now().strftime("%Y_%m")
        self.saldo_gemme = 0
        self.spesa_tot_oro = 0
        self.tot_buste = 0
        self.tot_pip = 0
        self.vittorie_tot = 0
        self.sconfitte_tot = 0
        self.eventi_tot = 0
        self.eventi_vinti = 0
        self.filtro_mazzo = None  # None = tutti i mazzi; altrimenti il nome del mazzo ("" = non registrato)

        # Stato della lettura incrementale di Player.log: si leggono solo i byte nuovi
        self._offset_log = None
        self._id_file_log = None
        self._id_in_sospeso = set()  # run già salvate il cui ID non è ancora finito su FILE_IMPORTATI
        self._ultima_data_log = None
        self._ordine_data = None  # "dmy", "mdy" o None se non ancora deducibile

        self.carica_mese_corrente()

    def nomefile_mese(self, data_str=None, chiave_mese=None):
        """Restituisce il percorso del file mensile (da chiave 'YYYY_MM', da data 'gg/mm/aaaa' o mese corrente)."""
        if chiave_mese:
            return os.path.join(self.CARTELLA_DATI, f"eventi_{chiave_mese}.txt")
        if data_str:
            try:
                dt = datetime.strptime(data_str, "%d/%m/%Y")
                return os.path.join(self.CARTELLA_DATI, dt.strftime("eventi_%Y_%m.txt"))
            except ValueError:
                pass
        nome_file = datetime.now().strftime("eventi_%Y_%m.txt")
        return os.path.join(self.CARTELLA_DATI, nome_file)

    def _file_mensili(self):
        """Percorsi di tutti i file mensili, dal più vecchio al più recente."""
        try:
            nomi = os.listdir(self.CARTELLA_DATI)
        except OSError:
            return []
        return [
            os.path.join(self.CARTELLA_DATI, n) for n in sorted(nomi)
            if re.match(r"^eventi_\d{4}_\d{2}\.txt$", n)
        ]

    def lista_mesi_registrati(self):
        """Chiavi 'YYYY_MM' dei mesi registrati, dal più recente; include sempre il mese corrente."""
        chiavi = {datetime.now().strftime("%Y_%m")}
        for percorso in self._file_mensili():
            chiavi.add(os.path.basename(percorso)[7:14])
        return sorted(chiavi, reverse=True)

    @staticmethod
    def pulisci_mazzo(nome):
        """Nome del mazzo adatto al file: niente ';' o a capo; i precostruiti '?=?Loc/.../Nome' diventano 'Nome'."""
        nome = str(nome or "").strip()
        if nome.startswith("?=?Loc/"):
            nome = nome.rsplit("/", 1)[-1]
        return " ".join(nome.replace(";", ",").split())[:60]

    @staticmethod
    def _riga_evento(data, vittorie, sconfitte, metodo, mazzo):
        """Formato: data;vittorie;sconfitte;metodo[;mazzo] (il mazzo è facoltativo, compatibile con i vecchi file)."""
        riga = f"{data};{vittorie};{sconfitte};{metodo}"
        return (riga + f";{mazzo}" if mazzo else riga) + "\n"

    @staticmethod
    def _data(testo):
        """Data 'gg/mm/aaaa' come datetime, None se non è valida."""
        try:
            return datetime.strptime(testo or "", "%d/%m/%Y")
        except ValueError:
            return None

    def aggiungi_evento(self, vittorie, sconfitte, metodo_pagamento, data_custom=None, mazzo="", incerto=False):
        """Salva un nuovo evento sul file del mese corretto e aggiorna i totali in memoria.
        Con incerto=True la valuta è solo presunta: nel file il metodo è seguito da '?'.
        Restituisce {"file", "indice"} della riga scritta."""
        data = data_custom if data_custom else datetime.now().strftime("%d/%m/%Y")
        mazzo = self.pulisci_mazzo(mazzo)
        percorso_target = self.nomefile_mese(data)

        righe = self._leggi_righe(percorso_target, "surrogateescape") if os.path.exists(percorso_target) else []
        righe.append(self._riga_evento(
            data, vittorie, sconfitte, metodo_pagamento + ("?" if incerto else ""), mazzo))
        self._scrivi_righe(percorso_target, righe)

        percorso_attivo = self.nomefile_mese(chiave_mese=self.mese_selezionato)
        if (self.modalita == "lifetime" or percorso_target == percorso_attivo) and self.passa_filtro(mazzo):
            self.aggiorna_dati(vittorie, sconfitte, metodo_pagamento, data)
        return {"file": percorso_target, "indice": len(righe) - 1}

    def passa_filtro(self, mazzo):
        """True se una run con questo mazzo rientra nel filtro attivo."""
        return self.filtro_mazzo is None or mazzo == self.filtro_mazzo

    def imposta_filtro_mazzo(self, mazzo):
        """Filtra statistiche e storico per mazzo (None = tutti) e ricarica la vista."""
        self.filtro_mazzo = mazzo
        self._ricarica_vista_attiva()

    def lista_mazzi(self):
        """Tutti i mazzi registrati (su tutti i mesi), dal più giocato; quello non registrato ("") per ultimo."""
        conteggio = {}
        for percorso in self._file_mensili():
            for ev in self.leggi_eventi_file(percorso):
                conteggio[ev["mazzo"]] = conteggio.get(ev["mazzo"], 0) + 1
        return sorted(conteggio, key=lambda m: (m == "", -conteggio[m], m.lower()))

    def aggiorna_dati(self, vittorie, sconfitte, metodo_pagamento, data=None):
        """Somma le ricompense e scala i costi di un singolo evento ai contatori attivi."""
        premi = self.get_ricompensa_evento(vittorie, data)

        self.saldo_gemme += premi[0]
        self.tot_buste += premi[1]
        self.tot_pip += premi[2]

        self.vittorie_tot += vittorie
        self.sconfitte_tot += sconfitte
        self.eventi_tot += 1

        if vittorie >= 4:
            self.eventi_vinti += 1

        if metodo_pagamento == "oro":
            self.spesa_tot_oro += self.costo_oro
        elif metodo_pagamento == "gemme":
            self.saldo_gemme -= self.costo_gemme

    @staticmethod
    def _leggi_righe(percorso_file, errori="replace"):
        """Righe non vuote del file: l'indice di ogni evento è la sua posizione in questa lista."""
        with open(percorso_file, "r", encoding="utf-8", errors=errori) as f:
            return [r for r in f if r.strip()]

    @staticmethod
    def _scrivi_righe(percorso_file, righe):
        percorsi.scrivi_file(percorso_file, "".join(r if r.endswith("\n") else r + "\n" for r in righe))

    def leggi_eventi_file(self, percorso_file):
        """Legge un file mensile e restituisce una lista di dizionari con i riferimenti alla riga."""
        if not os.path.exists(percorso_file):
            return []

        eventi = []
        for idx, line in enumerate(self._leggi_righe(percorso_file)):
            parti = line.strip().split(";", 4)
            try:
                data, vittorie, sconfitte, metodo_pagamento = parti[:4]
                vittorie, sconfitte = int(vittorie), int(sconfitte)
            except ValueError:
                continue  # riga danneggiata: la si ignora senza bloccare il programma
            incerto = metodo_pagamento.endswith("?")
            metodo_pagamento = metodo_pagamento.rstrip("?")
            eventi.append({
                "file": percorso_file,
                "indice": idx,
                "data": data,
                "vittorie": vittorie,
                "sconfitte": sconfitte,
                "metodo": metodo_pagamento if metodo_pagamento in self.METODI_VALIDI else "oro",
                "incerto": incerto,
                "mazzo": parti[4].strip() if len(parti) > 4 else ""
            })
        return eventi

    def elimina_evento(self, percorso_file, indice_riga):
        """Rimuove una specifica riga dal file e ricalcola i totali."""
        if not os.path.exists(percorso_file):
            return

        righe = self._leggi_righe(percorso_file, "surrogateescape")
        if 0 <= indice_riga < len(righe):
            righe.pop(indice_riga)
            self._scrivi_righe(percorso_file, righe)

        self._ricarica_vista_attiva()

    def modifica_evento(self, percorso_file, indice_riga, nuove_vittorie, nuove_sconfitte, nuovo_metodo, mazzo=None,
                        data=None):
        """Aggiorna una riga esistente e ricalcola. Con mazzo=None o data=None resta il valore già salvato.
        Se la data cambia mese, la riga passa al file di quel mese.
        Restituisce {"file", "indice"} della riga aggiornata (None se non esiste)."""
        if not os.path.exists(percorso_file):
            return None

        righe = self._leggi_righe(percorso_file, "surrogateescape")
        if not 0 <= indice_riga < len(righe):
            return None
        parti = righe[indice_riga].strip().split(";", 4)
        if mazzo is None:
            mazzo = parti[4] if len(parti) > 4 else ""
        destinazione = self.nomefile_mese(data) if data and data != parti[0] else percorso_file
        if destinazione == percorso_file:
            righe[indice_riga] = self._riga_evento(
                data or parti[0], nuove_vittorie, nuove_sconfitte, nuovo_metodo, self.pulisci_mazzo(mazzo))
            self._scrivi_righe(percorso_file, righe)
            posizione = {"file": percorso_file, "indice": indice_riga}
        else:
            # Prima si aggiunge e poi si toglie: un'interruzione può lasciare un doppione, mai perdere la run
            posizione = self.aggiungi_evento(nuove_vittorie, nuove_sconfitte, nuovo_metodo, data, mazzo)
            righe.pop(indice_riga)
            self._scrivi_righe(percorso_file, righe)

        self._ricarica_vista_attiva()
        return posizione

    def _ricarica_vista_attiva(self):
        """Ricarica i contatori in base alla modalità attualmente selezionata."""
        if self.modalita == "lifetime":
            self.carica_lifetime()
        else:
            self.carica_mese(self.mese_selezionato)

    def carica_mese(self, chiave_mese):
        """Carica i dati di uno specifico mese ('YYYY_MM')."""
        self.modalita = "mese"
        self.mese_selezionato = chiave_mese
        self.azzera_contatori()
        for ev in self.leggi_eventi_file(self.nomefile_mese(chiave_mese=chiave_mese)):
            if self.passa_filtro(ev["mazzo"]):
                self.aggiorna_dati(ev["vittorie"], ev["sconfitte"], ev["metodo"], ev["data"])

    def carica_mese_corrente(self):
        """Azzera i contatori e ricalcola tutto leggendo il file del mese attuale."""
        self.carica_mese(datetime.now().strftime("%Y_%m"))

    def carica_lifetime(self):
        """Azzera i contatori, legge TUTTI i file mensili nella cartella dati e somma i risultati."""
        self.modalita = "lifetime"
        self.azzera_contatori()
        for percorso in self._file_mensili():
            for ev in self.leggi_eventi_file(percorso):
                if self.passa_filtro(ev["mazzo"]):
                    self.aggiorna_dati(ev["vittorie"], ev["sconfitte"], ev["metodo"], ev["data"])

    def azzera_contatori(self):
        """Riporta a zero tutte le variabili di stato prima di un nuovo caricamento."""
        self.saldo_gemme = 0
        self.spesa_tot_oro = 0
        self.tot_buste = 0
        self.tot_pip = 0
        self.vittorie_tot = 0
        self.sconfitte_tot = 0
        self.eventi_tot = 0
        self.eventi_vinti = 0

    def calcola_winrate(self):
        """Calcola il totale delle partite e restituisce il winrate percentuale."""
        tot_partite = self.vittorie_tot + self.sconfitte_tot
        if tot_partite == 0:
            return 0.0
        return round((self.vittorie_tot / tot_partite) * 100, 1)

    def calcola_winrate_eventi(self):
        """Calcola la percentuale di eventi chiusi con almeno 4 vittorie (considerati vinti)."""
        if self.eventi_tot == 0:
            return 0.0
        return round((self.eventi_vinti / self.eventi_tot) * 100, 1)

    def get_ricompensa_evento(self, vittorie, data=None):
        """(gemme, buste, pip) per quelle vittorie, con i premi in vigore alla data 'gg/mm/aaaa' (default: attuali)."""
        giorno = self._data(data)
        premi = self.ricompense if giorno is None else next(
            tabella for inizio, tabella in reversed(self.tabelle_premi) if inizio <= giorno)
        return premi.get(vittorie, (0, 0, 0))

    def calcola_eventi_in_gemme(self, saldo=None):
        """Calcola quanti ingressi extra sono pagabili con il saldo gemme indicato (default: quello della vista)."""
        saldo = self.saldo_gemme if saldo is None else saldo
        return max(0, saldo) // self.costo_gemme

    # =========================================================================
    # BILANCIO ECONOMICO DI UNA RUN
    # =========================================================================
    # Riferimento dello store: 1 busta = 1.000 oro = 200 gemme (quindi 1.000 oro = 200 gemme)
    valore_busta_gemme = 200

    def costo_in_gemme(self, metodo):
        """Costo d'ingresso espresso in gemme: 375 se pagato in gemme, 2.500 oro = 500 se pagato in oro."""
        if metodo == "gemme":
            return self.costo_gemme
        return self.costo_oro * self.valore_busta_gemme // self.costo_busta_shop

    def bilancio_evento(self, vittorie, metodo, data=None):
        """
        Bilancio di una run, tenendo separate le risorse:
        - liquido_eq: gemme ricevute meno il costo d'ingresso in gemme (la valuta che finanzia nuovi ingressi)
        - netto_eq: come sopra, ma contando anche le buste al prezzo dello store (solo per confronto:
          le buste non diventano gemme e non entrano nel saldo)
        I Play-In Point non hanno un prezzo nello store e restano fuori dal valore.
        Classe: 'massimo' (7 vittorie), 'perdita' (netto < 0), 'profitto' (le gemme ripagano da sole
        l'ingresso), 'intermedio' (in pari o in attivo solo grazie alle buste).
        """
        gemme, buste, pip = self.get_ricompensa_evento(vittorie, data)
        costo_eq = self.costo_in_gemme(metodo)
        valore_buste = buste * self.valore_busta_gemme
        netto = gemme + valore_buste - costo_eq
        liquido = gemme - costo_eq

        if vittorie >= max(self.ricompense):
            classe = "massimo"
        elif netto < 0:
            classe = "perdita"
        elif liquido >= 0:
            classe = "profitto"
        else:
            classe = "intermedio"

        return {
            "vittorie": vittorie,
            "metodo": "gemme" if metodo == "gemme" else "oro",
            "costo_oro": self.costo_oro if metodo != "gemme" else 0,
            "costo_gemme": self.costo_gemme if metodo == "gemme" else 0,
            "costo_eq": costo_eq,
            "gemme": gemme,
            "buste": buste,
            "pip": pip,
            "valore_buste_eq": valore_buste,
            "valore_eq": gemme + valore_buste,
            "liquido_eq": liquido,
            "netto_eq": netto,
            "classe": classe,
        }

    def saldo_gemme_complessivo(self):
        """Gemme vinte meno gemme spese su TUTTI i mesi: le gemme non si azzerano a inizio mese."""
        saldo = 0
        for percorso in self._file_mensili():
            for ev in self.leggi_eventi_file(percorso):
                saldo += self.get_ricompensa_evento(ev["vittorie"], ev["data"])[0]
                if ev["metodo"] == "gemme":
                    saldo -= self.costo_gemme
        return saldo

    def confronto_mazzo(self, buste, gemme_nette, oro):
        """Buste in più (o in meno) dello shop per un singolo mazzo, contando anche le gemme al prezzo dello store.
        Senza le gemme, un mazzo giocato con ingressi in gemme sembrerebbe gratis."""
        return round(buste + gemme_nette / self.valore_busta_gemme - sum(self.buste_shop(oro)), 1)

    def riepilogo_mazzi(self, eventi):
        """Statistiche per mazzo sugli eventi indicati, dal mazzo più giocato al meno giocato."""
        gruppi = {}
        for ev in eventi:
            g = gruppi.setdefault(ev.get("mazzo", ""), {
                "mazzo": ev.get("mazzo", ""), "run": 0, "vittorie": 0, "sconfitte": 0,
                "eventi_vinti": 0, "buste": 0, "pip": 0, "gemme_nette": 0, "oro": 0,
            })
            gemme, buste, pip = self.get_ricompensa_evento(ev["vittorie"], ev.get("data"))
            g["run"] += 1
            g["vittorie"] += ev["vittorie"]
            g["sconfitte"] += ev["sconfitte"]
            g["eventi_vinti"] += ev["vittorie"] >= 4
            g["buste"] += buste
            g["pip"] += pip
            g["gemme_nette"] += gemme - (self.costo_gemme if ev["metodo"] == "gemme" else 0)
            g["oro"] += self.costo_oro if ev["metodo"] == "oro" else 0
        for g in gruppi.values():
            partite = g["vittorie"] + g["sconfitte"]
            g["wr"] = round(g["vittorie"] / partite * 100, 1) if partite else 0.0
            g["wr_eventi"] = round(g["eventi_vinti"] / g["run"] * 100, 1)
            g["vs_shop"] = self.confronto_mazzo(g["buste"], g["gemme_nette"], g["oro"])
        return sorted(gruppi.values(), key=lambda g: (g["mazzo"] == "", -g["run"], -g["wr"]))

    def get_storico_eventi(self, filtra=True):
        """Restituisce la lista degli eventi per la vista attiva (dal più recente al più vecchio).
        Con filtra=False ignora il filtro per mazzo."""
        if self.modalita == "mese":
            eventi = self.leggi_eventi_file(self.nomefile_mese(chiave_mese=self.mese_selezionato))
        else:
            eventi = []
            for percorso in self._file_mensili():
                eventi.extend(self.leggi_eventi_file(percorso))
        if filtra:
            eventi = [ev for ev in eventi if self.passa_filtro(ev["mazzo"])]
        # L'ordinamento è stabile: a parità di giorno resta l'ordine di inserimento
        eventi.sort(key=lambda ev: self._data(ev["data"]) or datetime.min)
        return eventi[::-1]

    # =========================================================================
    # PARSER AUTOMATICO LOG MTG ARENA (Player.log)
    # =========================================================================
    # Solo le righe che contengono uno di questi testi vengono decodificate come JSON:
    # il resto del log (messaggi di gioco, spesso enormi) viene saltato senza analizzarlo.
    _RE_RIGA_UTILE = re.compile(r"CourseId|EntryCurrency|EventPayEntry|CurrencyType|GoldDelta|GemsDelta")
    _RE_DATA_LOG = re.compile(r"\b(\d{1,4})[/.\-](\d{1,2})[/.\-](\d{1,4})[ T,]+\d{1,2}:\d{2}:\d{2}")
    _DECODER = json.JSONDecoder()

    def _carica_id_importati(self):
        if not os.path.exists(self.FILE_IMPORTATI):
            return set()
        with open(self.FILE_IMPORTATI, "r", encoding="utf-8") as f:
            return {riga.strip() for riga in f if riga.strip()}

    def _salva_id_importato(self, run_id):
        with open(self.FILE_IMPORTATI, "a", encoding="utf-8") as f:
            f.write(f"{run_id}\n")

    def _carica_metodi_salvati(self):
        if not os.path.exists(self.FILE_METODI):
            return {}
        try:
            with open(self.FILE_METODI, "r", encoding="utf-8") as f:
                dati = json.load(f)
            return dati if isinstance(dati, dict) else {}
        except Exception:
            return {}

    def _salva_metodi_salvati(self, metodi):
        try:
            chiavi_corso = [k for k in metodi.keys() if not k.startswith("_")]
            if len(chiavi_corso) > 600:  # metodo e mazzo degli ultimi ~300 corsi
                for vecchia in chiavi_corso[:-600]:
                    metodi.pop(vecchia, None)
            percorsi.scrivi_file(self.FILE_METODI, json.dumps(metodi))
        except Exception:
            pass

    @classmethod
    def _is_nome_evento_standard_bo1(cls, ev_name):
        """Verifica se il nome interno dell'evento MTGA corrisponde a uno Standard Event BO1."""
        if not ev_name:
            return False
        nome_low = str(ev_name).lower()
        if any(escl in nome_low for escl in cls.ESCLUSIONI_EVENTO):
            return False
        return "constructed_event" in nome_low or "standard_event" in nome_low

    @staticmethod
    def _metodo_da_valuta(valore):
        """'Gem'/'Gems' -> gemme, 'Gold'/'Coins' -> oro, altro (es. 'None', token) -> None."""
        v = str(valore).lower()
        if "gem" in v:
            return "gemme"
        if "gold" in v or "coin" in v:
            return "oro"
        return None

    def _deduci_ordine_data(self, date):
        """Il formato della data nel log dipende dalla lingua di Windows: lo si deduce dai valori > 12."""
        for a, b, _c in date:
            if len(a) == 4:
                continue
            if int(a) > 12:
                return "dmy"
            if int(b) > 12:
                return "mdy"
        return None

    def _normalizza_data(self, a, b, c):
        """Converte una data del log in 'gg/mm/aaaa'. Restituisce None se non è valida."""
        def crea(anno, mese, giorno):
            try:
                return datetime(anno + 2000 if anno < 100 else anno, mese, giorno)
            except ValueError:
                return None

        if len(a) == 4:
            data = crea(int(a), int(b), int(c))
        elif self._ordine_data == "mdy":
            data = crea(int(c), int(a), int(b))
        elif self._ordine_data == "dmy":
            data = crea(int(c), int(b), int(a))
        else:
            # Formato non ancora noto e giorno <= 12: vale l'interpretazione più vicina a oggi
            oggi = datetime.now()
            candidate = [d for d in (crea(int(c), int(b), int(a)), crea(int(c), int(a), int(b))) if d]
            data = min(candidate, key=lambda d: abs((oggi - d).total_seconds()), default=None)
        return data.strftime("%d/%m/%Y") if data else None

    def _blocchi_rilevanti(self, testo):
        """
        Restituisce [(data 'gg/mm/aaaa', oggetto JSON)] solo per le righe che parlano di eventi,
        iscrizioni o pagamenti. Il testo viene analizzato a fette di ~1 MB (tagliate a fine riga)
        con una breve pausa tra l'una e l'altra, così la finestra resta fluida anche con log enormi.
        """
        blocchi = []
        inizio, passo = 0, 1024 * 1024
        while inizio < len(testo):
            fine = testo.rfind("\n", inizio, inizio + passo) + 1
            if fine <= inizio:
                fine = testo.find("\n", inizio + passo) + 1 or len(testo)
            blocchi.extend(self._blocchi_in_fetta(testo[inizio:fine]))
            inizio = fine
            time.sleep(0.002)
        return blocchi

    def _blocchi_in_fetta(self, testo):
        # Valgono solo le date nelle intestazioni: quelle dentro un JSON (es. la scadenza di un evento)
        # non dicono quando è stata scritta la riga
        date_trovate = []
        for m in self._RE_DATA_LOG.finditer(testo):
            prima = testo[testo.rfind("\n", 0, m.start()) + 1:m.start()]
            if "{" not in prima and '"' not in prima:
                date_trovate.append((m.start(), m.groups()))
        if self._ordine_data is None:
            self._ordine_data = self._deduci_ordine_data([g for _p, g in date_trovate])
        posizioni = [p for p, _g in date_trovate]
        date_norm = [self._normalizza_data(*g) for _p, g in date_trovate]

        blocchi = []
        coperto_fino_a = 0
        for m in self._RE_RIGA_UTILE.finditer(testo):
            if m.start() < coperto_fino_a:
                continue
            inizio_riga = testo.rfind("\n", 0, m.start()) + 1
            graffa = testo.find("{", inizio_riga, m.start())
            fine_riga = testo.find("\n", m.start())
            if fine_riga < 0:
                fine_riga = len(testo)
            if graffa < 0:
                coperto_fino_a = fine_riga
                continue
            try:
                oggetto, fine = self._DECODER.raw_decode(testo, graffa)
            except ValueError:
                coperto_fino_a = fine_riga
                continue
            coperto_fino_a = fine

            # Data: l'ultima trovata prima del blocco (o, in mancanza, quella del pezzo di log precedente)
            k = bisect_right(posizioni, graffa) - 1
            data = None
            while k >= 0 and data is None:
                data = date_norm[k]
                k -= 1
            blocchi.append((data or self._ultima_data_log or datetime.now().strftime("%d/%m/%Y"), oggetto))

        ultima_valida = next((d for d in reversed(date_norm) if d), None)
        if ultima_valida:
            self._ultima_data_log = ultima_valida
        return blocchi

    @staticmethod
    def _figli(nodo):
        """Valori figli di un nodo JSON; le stringhe che contengono JSON (es. 'request') vengono aperte."""
        valori = nodo.values() if isinstance(nodo, dict) else nodo
        for valore in valori:
            if isinstance(valore, (dict, list)):
                yield valore
            elif isinstance(valore, str) and valore.startswith("{") and len(valore) > 2:
                try:
                    yield json.loads(valore)
                except ValueError:
                    pass

    def _cerca_pagamenti(self, nodo, metodi):
        """Prima passata: come è stato pagato l'ingresso di ogni corso."""
        if isinstance(nodo, dict):
            # a) Addebito effettivo nell'inventario: {"Source":"EventPayEntry","SourceId":<CourseId>,"InventoryGold":-2500}
            if str(nodo.get("Source", "")).lower() == "eventpayentry":
                gemme = nodo.get("InventoryGems") or 0
                oro = nodo.get("InventoryGold") or 0
                metodo = "gemme" if isinstance(gemme, int) and gemme < 0 else (
                    "oro" if isinstance(oro, int) and oro < 0 else None)
                id_corso = str(nodo.get("SourceId") or "")
                if metodo and id_corso:
                    metodi[id_corso] = metodo

            # b) Richiesta di iscrizione: {"EventName":"Constructed_Event_2026","EntryCurrencyType":"Gem"}
            nome = nodo.get("EventName") or nodo.get("InternalEventName") or nodo.get("eventName") or ""
            if self._is_nome_evento_standard_bo1(nome):
                for chiave, valore in nodo.items():
                    if "currency" in chiave.lower() and isinstance(valore, str):
                        metodo = self._metodo_da_valuta(valore)
                        if metodo:
                            metodi["_evento:" + str(nome).lower()] = metodo
                            metodi["_ultimo_metodo"] = metodo

            # c) Vecchi formati con variazione di inventario
            for chiave_delta in ("Delta", "delta", "InventoryDelta", "inventoryDelta"):
                delta = nodo.get(chiave_delta)
                if isinstance(delta, dict):
                    gold_d = delta.get("GoldDelta", delta.get("goldDelta"))
                    gems_d = delta.get("GemsDelta", delta.get("gemsDelta"))
                    if gold_d == -self.costo_oro:
                        metodi["_ultimo_metodo"] = "oro"
                    elif gems_d == -self.costo_gemme:
                        metodi["_ultimo_metodo"] = "gemme"

        if isinstance(nodo, (dict, list)):
            for figlio in self._figli(nodo):
                self._cerca_pagamenti(figlio, metodi)

    def _cerca_corsi(self, nodo, data_blocco, metodi, run_concluse):
        """Seconda passata: associa i nuovi corsi al pagamento e raccoglie le run concluse."""
        if isinstance(nodo, dict):
            ev_name = nodo.get("InternalEventName") or nodo.get("EventName") or nodo.get("eventName") or ""
            course_id = str(nodo.get("CourseId") or nodo.get("courseId") or "")

            if course_id and self._is_nome_evento_standard_bo1(ev_name):
                modulo = str(nodo.get("CurrentModule") or nodo.get("currentModule") or "")
                wins = nodo.get("CurrentWins", nodo.get("currentWins"))
                losses = nodo.get("CurrentLosses", nodo.get("currentLosses"))
                if wins is None and isinstance(nodo.get("WinLossRecord"), dict):
                    wins = nodo["WinLossRecord"].get("Wins")
                    losses = nodo["WinLossRecord"].get("Losses")

                # Un corso appena creato (0-0) è quello dell'iscrizione appena pagata
                chiave_evento = "_evento:" + str(ev_name).lower()
                if chiave_evento in metodi and not wins and not losses:
                    metodo_iscrizione = metodi.pop(chiave_evento)
                    metodi.setdefault(course_id, metodo_iscrizione)

                # Il mazzo scelto compare nel corso dalla prima partita in poi
                riepilogo = nodo.get("CourseDeckSummary")
                if isinstance(riepilogo, dict) and riepilogo.get("Name"):
                    metodi["mazzo:" + course_id] = self.pulisci_mazzo(riepilogo["Name"])

                # MTGA può omettere il contatore che vale zero (es. run 0-3)
                if wins is not None or losses is not None:
                    wins, losses = wins or 0, losses or 0

                if isinstance(wins, int) and isinstance(losses, int):
                    run_finita = modulo in {"ClaimPrize", "Complete", "EventComplete"} or wins == 7 or losses == 3
                    score_valido = (wins == 7 and 0 <= losses <= 2) or (losses == 3 and 0 <= wins <= 6)
                    # Una run conclusa ricompare nei log successivi: vale la data della prima volta
                    if run_finita and score_valido and course_id not in run_concluse:
                        run_concluse[course_id] = {
                            "uid": course_id,
                            "data": data_blocco,
                            "vittorie": wins,
                            "sconfitte": losses,
                        }

        if isinstance(nodo, (dict, list)):
            for figlio in self._figli(nodo):
                self._cerca_corsi(figlio, data_blocco, metodi, run_concluse)

    def _analizza_testo(self, testo, metodi, run_concluse):
        for data_blocco, blocco in self._blocchi_rilevanti(testo):
            self._cerca_pagamenti(blocco, metodi)
            self._cerca_corsi(blocco, data_blocco, metodi, run_concluse)

    def _importa_run(self, run_concluse, metodi):
        """Salva le run concluse non ancora importate e restituisce quelle nuove."""
        for uid in list(self._id_in_sospeso):
            self._salva_id_importato(uid)
            self._id_in_sospeso.discard(uid)
        gia_importati = self._carica_id_importati()
        nuovi = []
        for uid, dati in run_concluse.items():
            if uid in gia_importati:
                continue
            certo = metodi.get(uid)
            dati["metodo"] = certo or metodi.get("_ultimo_metodo") or "oro"
            dati["incerto"] = not certo
            dati["mazzo"] = metodi.get("mazzo:" + uid, "")
            self.aggiungi_evento(
                dati["vittorie"], dati["sconfitte"], dati["metodo"], data_custom=dati["data"], mazzo=dati["mazzo"],
                incerto=dati["incerto"])
            self._id_in_sospeso.add(uid)
            self._salva_id_importato(uid)
            self._id_in_sospeso.discard(uid)
            nuovi.append(dati)
        return nuovi

    @staticmethod
    def _leggi_da(percorso, offset):
        """Legge dal byte `offset` fino all'ultima riga completa. Restituisce (testo, nuovo_offset)."""
        with open(percorso, "rb") as f:
            f.seek(offset)
            dati = f.read()
        taglio = dati.rfind(b"\n") + 1
        # Decodifica a pezzi (tagliati a fine riga) così il thread cede spesso il passo alla UI
        pezzi, inizio, passo = [], 0, 2 * 1024 * 1024
        while inizio < taglio:
            fine = dati.rfind(b"\n", inizio, min(taglio, inizio + passo)) + 1 or taglio
            if fine <= inizio:
                fine = taglio
            pezzi.append(dati[inizio:fine].decode("utf-8", errors="replace"))
            inizio = fine
            time.sleep(0)
        return "".join(pezzi), offset + taglio

    def sincronizza_da_log_mtga(self, percorso_custom=None, solo_nuove_modifiche=False):
        """
        Legge il file Player.log di MTGA, estrae eventuali Standard Event BO1 conclusi
        non ancora registrati e li importa automaticamente con la data reale del log.
        Con solo_nuove_modifiche=True analizza solo la parte di log scritta dall'ultima lettura.
        """
        percorso = percorso_custom or self.PERCORSO_LOG_MTGA
        if not os.path.exists(percorso):
            self._offset_log = None
            return {
                "stato": "file_non_trovato",
                "importati": 0,
                "messaggio": f"File Player.log non trovato in:\n{percorso}\n\nAssicurati che MTG Arena sia installato su questo PC."
            }

        metodi = self._carica_metodi_salvati()
        metodi_prima = json.dumps(metodi, sort_keys=True)
        run_concluse = {}

        try:
            stat = os.stat(percorso)
            # MTGA ricrea Player.log a ogni avvio: in quel caso si riparte dall'inizio.
            # Fuori da Windows st_ctime cambia a ogni scrittura, quindi lì si guarda l'inode.
            id_file = stat.st_ctime if os.name == "nt" else stat.st_ino
            if stat.st_size < (self._offset_log or 0) or id_file != self._id_file_log:
                self._offset_log = None
            lettura_completa = not solo_nuove_modifiche or self._offset_log is None
            if lettura_completa:
                self._offset_log = 0
                self._ultima_data_log = None
                self._ordine_data = None
                # Log della sessione precedente: pagamenti e run concluse mentre l'app era chiusa
                if os.path.exists(self.PERCORSO_LOG_PRECEDENTE) and percorso_custom is None:
                    testo_prec, _ = self._leggi_da(self.PERCORSO_LOG_PRECEDENTE, 0)
                    self._analizza_testo(testo_prec, metodi, run_concluse)
                    self._ultima_data_log = None
                    self._ordine_data = None
            elif stat.st_size == self._offset_log:
                return {"stato": "nessuna_novita", "importati": 0, "messaggio": ""}

            self._id_file_log = id_file
            contenuto, self._offset_log = self._leggi_da(percorso, self._offset_log)
        except Exception as e:
            self._offset_log = None
            return {"stato": "errore", "importati": 0, "messaggio": str(e)}

        try:
            self._analizza_testo(contenuto, metodi, run_concluse)
            if json.dumps(metodi, sort_keys=True) != metodi_prima:
                self._salva_metodi_salvati(metodi)
            nuovi_importati = self._importa_run(run_concluse, metodi)
        except Exception:
            self._offset_log = None  # la prossima lettura riparte dall'inizio, così nessuna run va persa
            raise

        if nuovi_importati:
            self._ricarica_vista_attiva()
            return {
                "stato": "ok",
                "importati": len(nuovi_importati),
                "dettagli": nuovi_importati,
                "messaggio": f"Importati {len(nuovi_importati)} nuovi Standard Event BO1 dal log di MTGA!"
            }

        detailed_attivo = (
            "CourseId" in contenuto
            or "UnityCrossThreadLogger" in contenuto
            or re.search(r"(?i)detailed logs:\s*enabled", contenuto) is not None
        )
        if lettura_completa and not detailed_attivo and not solo_nuove_modifiche:
            return {
                "stato": "log_disabilitati",
                "importati": 0,
                "messaggio": (
                    "I 'Detailed Logs' sembrano disattivati su MTG Arena.\n\n"
                    "Per attivarli:\n"
                    "1. Apri MTG Arena -> Impostazioni (rotella in alto a destra)\n"
                    "2. Vai su 'Account'\n"
                    "3. Spunta 'Detailed Logs (Plugin Support)' e riavvia il gioco."
                )
            }

        return {
            "stato": "nessuna_novita",
            "importati": 0,
            "messaggio": "Nessun nuovo Standard Event BO1 concluso trovato nel log attuale di MTGA."
        }

    # =========================================================================
    # SIMULATORE MONTE CARLO
    # =========================================================================
    limite_run_simulate = 10000  # con un win rate alto le gemme pagano ogni run e l'oro non finirebbe mai

    @staticmethod
    def _distribuzione_esiti(p):
        """
        Probabilità esatte di ogni risultato finale (vittorie, sconfitte) di una run BO1
        (si termina a 7 vittorie o 3 sconfitte). Così ogni run costa un solo numero casuale.
        """
        q = 1.0 - p
        esiti, cumulata, totale = [], [], 0.0
        for v in range(7):          # run chiusa da 3 sconfitte: l'ultima partita è una sconfitta
            esiti.append((v, 3))
            totale += comb(v + 2, v) * p ** v * q ** 3
            cumulata.append(totale)
        for s in range(3):          # run chiusa da 7 vittorie: l'ultima partita è una vittoria
            esiti.append((7, s))
            totale += comb(6 + s, s) * p ** 7 * q ** s
            cumulata.append(totale)
        cumulata[-1] = max(cumulata[-1], 1.0)
        return esiti, cumulata

    def _esegui_singolo_ciclo(self, distribuzione, num_eventi=None, oro_iniziale=None, salva_storico=True):
        """Esegue un singolo ciclo di simulazione reinvestendo le gemme vinte."""
        esiti, cumulata = distribuzione
        casuale = random.random
        ricompense = self.ricompense
        costo_gemme, costo_oro = self.costo_gemme, self.costo_oro

        storico_sim = [] if salva_storico else None
        oro_rimanente = oro_iniziale if oro_iniziale is not None else 0
        oro_speso = saldo_gemme = tot_buste = tot_pip = 0
        vittorie_partite = sconfitte_partite = eventi_vinti = 0
        ingressi_oro = ingressi_gemme = idx = 0
        limite = num_eventi if num_eventi is not None else self.limite_run_simulate

        while idx < limite:
            if num_eventi is None and saldo_gemme < costo_gemme and oro_rimanente < costo_oro:
                break
            idx += 1

            if saldo_gemme >= costo_gemme:
                saldo_gemme -= costo_gemme
                metodo_usato = "gemme"
                ingressi_gemme += 1
            else:
                oro_rimanente -= costo_oro if oro_iniziale is not None else 0
                oro_speso += costo_oro
                metodo_usato = "oro"
                ingressi_oro += 1

            v, s = esiti[bisect_right(cumulata, casuale())] if cumulata[-1] > 0 else (0, 3)
            gemme_vinte, buste_vinte, pip_vinti = ricompense[v]

            saldo_gemme += gemme_vinte
            tot_buste += buste_vinte
            tot_pip += pip_vinti
            vittorie_partite += v
            sconfitte_partite += s
            if v >= 4:
                eventi_vinti += 1

            if salva_storico:
                storico_sim.append({
                    "numero": idx,
                    "vittorie": v,
                    "sconfitte": s,
                    "metodo": metodo_usato,
                    "gemme": gemme_vinte,
                    "buste": buste_vinte,
                    "pip": pip_vinti,
                })

        buste_shop, golden_shop = self.buste_shop(oro_speso)

        return {
            "storico": storico_sim,
            "num_eventi": idx,
            "interrotta": num_eventi is None and idx >= limite,
            "oro_speso": oro_speso,
            "oro_rimanente": oro_rimanente,
            "ingressi_oro": ingressi_oro,
            "ingressi_gemme": ingressi_gemme,
            "saldo_gemme": saldo_gemme,
            "ingressi_extra": saldo_gemme // costo_gemme,
            "tot_buste": tot_buste,
            "tot_pip": tot_pip,
            "vittorie_partite": vittorie_partite,
            "sconfitte_partite": sconfitte_partite,
            "eventi_vinti": eventi_vinti,
            "buste_shop": buste_shop,
            "golden_pack_shop": golden_shop,
            "differenza_buste": tot_buste - buste_shop - golden_shop
        }

    def simula_eventi(self, winrate_pct, num_eventi=None, oro_iniziale=None, cicli_media=500):
        """Simula un ciclo dettagliato + calcola la media attesa su `cicli_media` ripetizioni."""
        prob_vittoria = max(0.0, min(1.0, winrate_pct / 100.0))
        distribuzione = self._distribuzione_esiti(prob_vittoria)

        singolo = self._esegui_singolo_ciclo(distribuzione, num_eventi, oro_iniziale, salva_storico=True)

        tot_partite = singolo["vittorie_partite"] + singolo["sconfitte_partite"]
        singolo["wr_reale_partite"] = round((singolo["vittorie_partite"] / tot_partite) * 100, 1) if tot_partite else 0.0
        singolo["wr_eventi"] = round((singolo["eventi_vinti"] / singolo["num_eventi"]) * 100, 1) if singolo["num_eventi"] else 0.0

        somma_diff = somma_run = somma_pip = somma_gemme_rimaste = 0
        somma_shop = somma_golden = interrotte = 0
        buste_cicli = []
        for _ in range(cicli_media):
            c = self._esegui_singolo_ciclo(distribuzione, num_eventi, oro_iniziale, salva_storico=False)
            somma_diff += c["differenza_buste"]
            interrotte += c["interrotta"]
            buste_cicli.append(c["tot_buste"])
            somma_run += c["num_eventi"]
            somma_pip += c["tot_pip"]
            somma_gemme_rimaste += c["saldo_gemme"]
            somma_shop += c["buste_shop"]
            somma_golden += c["golden_pack_shop"]
        somma_buste = sum(buste_cicli)

        # Range probabile: 8 simulazioni su 10 finiscono tra il 10° e il 90° percentile
        buste_cicli.sort()
        singolo["range_buste"] = (
            buste_cicli[int(0.1 * (cicli_media - 1))], buste_cicli[int(round(0.9 * (cicli_media - 1)))]
        ) if cicli_media else (0, 0)
        singolo["media_buste_shop"] = round(somma_shop / cicli_media) if cicli_media else 0
        singolo["media_golden_shop"] = round(somma_golden / cicli_media) if cicli_media else 0
        singolo["media_cicli"] = cicli_media
        singolo["cicli_interrotti"] = interrotte
        singolo["media_diff_buste"] = round(somma_diff / cicli_media, 1)
        singolo["media_buste"] = round(somma_buste / cicli_media, 1)
        singolo["media_run"] = round(somma_run / cicli_media, 1)
        singolo["media_pip"] = round(somma_pip / cicli_media, 1)
        singolo["media_gemme_rimaste"] = round(somma_gemme_rimaste / cicli_media)

        return singolo

    def soglia_convenienza(self):
        """Win rate delle partite (in %) da cui gli eventi danno più buste dello shop a parità di oro.

        Ogni ingresso in oro rende le sue buste e delle gemme, che pagano altri ingressi:
        reinvestendo all'infinito, un ingresso in oro vale buste / (1 - gemme/costo_gemme) buste.
        Lo shop, con lo stesso oro, ne dà costo_oro / costo_busta_shop, più 1 Golden Pack
        ogni `buste_per_golden` (contata come una busta).
        """
        buste_shop = self.costo_oro / self.costo_busta_shop * (1 + 1 / self.buste_per_golden)
        basso, alto = 0.0, 1.0
        for _ in range(40):
            mezzo = (basso + alto) / 2
            if self.buste_per_ingresso_oro(mezzo) >= buste_shop:
                alto = mezzo
            else:
                basso = mezzo
        return ceil(alto * 100)    # primo win rate intero già in attivo

    def _medie_per_run(self, p):
        """(gemme, buste) medie di una run con probabilità p di vincere ogni partita."""
        esiti, cumulata = self._distribuzione_esiti(p)
        gemme = buste = precedente = 0.0
        for (v, _s), c in zip(esiti, cumulata):
            g, b, _pip = self.ricompense[v]
            gemme += (c - precedente) * g
            buste += (c - precedente) * b
            precedente = c
        return gemme, buste

    def buste_per_ingresso_oro(self, p):
        """Buste che rende in media un ingresso in oro, reinvestendo all'infinito le gemme vinte
        (inf se le gemme medie di una run bastano già a pagare la successiva)."""
        gemme, buste = self._medie_per_run(p)
        if gemme >= self.costo_gemme:
            return float("inf")
        return buste / (1 - gemme / self.costo_gemme)

    def tabella_winrate(self, da=48, a=66, oro=10000):
        """Per ogni win rate intero: (win rate, buste medie, differenza con lo shop) spendendo `oro`.
        Restituisce anche il primo win rate da cui le gemme vinte pagano da sole la run successiva."""
        ingressi = oro / self.costo_oro
        shop = oro / self.costo_busta_shop * (1 + 1 / self.buste_per_golden)
        righe = []
        for wr in range(da, a + 1):
            buste = self.buste_per_ingresso_oro(wr / 100) * ingressi
            righe.append((wr, buste, buste - shop))
        autosufficiente = next(
            (wr for wr in range(a + 1, 101) if self._medie_per_run(wr / 100)[0] >= self.costo_gemme), None)
        return righe, shop, autosufficiente

    def buste_shop(self, oro):
        """(buste, Golden Pack) che lo shop dà per questo oro: 1 Golden Pack ogni `buste_per_golden` buste."""
        buste = oro // self.costo_busta_shop
        return buste, buste // self.buste_per_golden

    # Ruota delle wildcard di MTGA: 1 wildcard rara ogni 6 buste aperte, e ogni 30 buste quella è mitica
    buste_per_wc = 6
    buste_per_wc_mitica = 30

    def stima_wildcard_ruota(self, buste):
        """(rare, mitiche) garantite dalla sola ruota delle wildcard per queste buste (senza quelle trovate nelle buste)."""
        mitiche = buste // self.buste_per_wc_mitica
        return buste // self.buste_per_wc - mitiche, mitiche

    def analisi_convenienza(self):
        """Confronta le buste vinte negli eventi con quelle acquistabili nello shop.
        Le Golden Pack dello shop contano come una busta ciascuna.
        Con il filtro per mazzo il confronto comprende anche le gemme (vedi confronto_mazzo)."""
        buste_shop, golden_pack_shop = self.buste_shop(self.spesa_tot_oro)
        differenza_buste = self.tot_buste - buste_shop - golden_pack_shop
        ingressi_extra = self.calcola_eventi_in_gemme()
        per_mazzo = self.filtro_mazzo is not None
        if per_mazzo:
            differenza_buste = self.confronto_mazzo(self.tot_buste, self.saldo_gemme, self.spesa_tot_oro)
            ingressi_extra = 0  # le gemme sono già nella differenza

        if self.eventi_tot == 0:
            codice = "neutro"
        elif differenza_buste > 0 or (differenza_buste == 0 and ingressi_extra > 0):
            codice = "positivo"
        elif differenza_buste == 0:
            codice = "neutro"
        else:
            codice = "negativo"

        return {
            "buste_vinte": self.tot_buste,
            "buste_shop": buste_shop,
            "golden_pack_shop": golden_pack_shop,
            "differenza": differenza_buste,
            "per_mazzo": per_mazzo,
            "ingressi_extra": ingressi_extra,
            "oro_per_busta": round(self.spesa_tot_oro / self.tot_buste) if self.tot_buste and self.spesa_tot_oro else None,
            "wildcard": self.stima_wildcard_ruota(self.tot_buste),
            "codice": codice
        }
