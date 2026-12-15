from datetime import datetime
import json
import os
import random
import re


class EventMenager:
    # Costanti di costo degli eventi e shop
    costo_oro = 2500
    costo_gemme = 375
    costo_busta_shop = 1000
    buste_per_golden = 10

    # Percorso fisso nella cartella Documenti dell'utente
    CARTELLA_DATI = os.path.join(os.path.expanduser("~"), "Documents", "MTGA_Event_Manager", "dati")
    FILE_IMPORTATI = os.path.join(CARTELLA_DATI, "log_importati.txt")
    FILE_METODI = os.path.join(CARTELLA_DATI, "metodi_ingresso.json")

    # Percorso standard del Player.log di MTG Arena su Windows
    PERCORSO_LOG_MTGA = os.path.join(
        os.path.expanduser("~"),
        "AppData", "LocalLow", "Wizards Of The Coast", "MTGA", "Player.log"
    )

    # Parole chiave di esclusione per evitare di importare BO3 o altri formati
    ESCLUSIONI_EVENTO = (
        "trad", "bo3", "alchemy", "historic", "timeless",
        "explorer", "pioneer", "brawl", "draft", "sealed", "mwm"
    )

    NOMI_MESI = {
        "01": "Gennaio", "02": "Febbraio", "03": "Marzo", "04": "Aprile",
        "05": "Maggio", "06": "Giugno", "07": "Luglio", "08": "Agosto",
        "09": "Settembre", "10": "Ottobre", "11": "Novembre", "12": "Dicembre"
    }

    # Tabella ricompense BO1: chiave = vittorie, valore = (gemme, buste, pip)
    ricompense = {
        0: (25, 0, 0),
        1: (50, 0, 0),
        2: (75, 1, 0),
        3: (200, 1, 0),
        4: (300, 1, 0),
        5: (400, 2, 0),
        6: (450, 2, 0),
        7: (500, 3, 1)
    }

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

        # Cache per evitare riletture inutili se Player.log non è stato modificato
        self._ultimo_mtime_log = None
        self._ultima_size_log = None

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

    def lista_mesi_registrati(self):
        """
        Restituisce la lista ordinata (dal più recente al più vecchio) di tuple
        (chiave_mese, etichetta_leggibile), es. ('2026_12', 'Dicembre 2026').
        Include sempre almeno il mese corrente.
        """
        chiavi = {datetime.now().strftime("%Y_%m")}
        if os.path.exists(self.CARTELLA_DATI):
            for nome_file in os.listdir(self.CARTELLA_DATI):
                m = re.match(r"^eventi_(\d{4}_\d{2})\.txt$", nome_file)
                if m:
                    chiavi.add(m.group(1))

        risultato = []
        for chiave in sorted(chiavi, reverse=True):
            anno, mese = chiave.split("_")
            nome_mese = self.NOMI_MESI.get(mese, mese)
            risultato.append((chiave, f"{nome_mese} {anno}"))
        return risultato

    def aggiungi_evento(self, vittorie, sconfitte, metodo_pagamento, data_custom=None):
        """Salva un nuovo evento sul file del mese corretto e aggiorna i totali in memoria."""
        data = data_custom if data_custom else datetime.now().strftime("%d/%m/%Y")
        percorso_target = self.nomefile_mese(data)

        with open(percorso_target, "a", encoding="utf-8") as f:
            f.write(f"{data};{vittorie};{sconfitte};{metodo_pagamento}\n")

        percorso_attivo = self.nomefile_mese(chiave_mese=self.mese_selezionato)
        if self.modalita == "lifetime" or percorso_target == percorso_attivo:
            self.aggiorna_dati(vittorie, sconfitte, metodo_pagamento)

    def aggiorna_dati(self, vittorie, sconfitte, metodo_pagamento):
        """Somma le ricompense e scala i costi di un singolo evento ai contatori attivi."""
        premi = self.get_ricompensa_evento(vittorie)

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

    def leggi_eventi_file(self, percorso_file):
        """Legge un file mensile e restituisce una lista di dizionari con i riferimenti alla riga."""
        if not os.path.exists(percorso_file):
            return []

        eventi = []
        with open(percorso_file, "r", encoding="utf-8") as f:
            for idx, line in enumerate(f):
                if not line.strip():
                    continue
                data, vittorie, sconfitte, metodo_pagamento = line.rstrip().split(";")
                eventi.append({
                    "file": percorso_file,
                    "indice": idx,
                    "data": data,
                    "vittorie": int(vittorie),
                    "sconfitte": int(sconfitte),
                    "metodo": metodo_pagamento
                })
        return eventi

    def elimina_evento(self, percorso_file, indice_riga):
        """Rimuove una specifica riga dal file e ricalcola i totali."""
        if not os.path.exists(percorso_file):
            return

        with open(percorso_file, "r", encoding="utf-8") as f:
            righe = [r for r in f if r.strip()]

        if 0 <= indice_riga < len(righe):
            righe.pop(indice_riga)
            with open(percorso_file, "w", encoding="utf-8") as f:
                f.writelines(righe)

        self._ricarica_vista_attiva()

    def modifica_evento(self, percorso_file, indice_riga, nuove_vittorie, nuove_sconfitte, nuovo_metodo):
        """Aggiorna i valori di una riga esistente mantenendo la data originale e ricalcola."""
        if not os.path.exists(percorso_file):
            return

        with open(percorso_file, "r", encoding="utf-8") as f:
            righe = [r for r in f if r.strip()]

        if 0 <= indice_riga < len(righe):
            data_originale = righe[indice_riga].rstrip().split(";")[0]
            righe[indice_riga] = f"{data_originale};{nuove_vittorie};{nuove_sconfitte};{nuovo_metodo}\n"
            with open(percorso_file, "w", encoding="utf-8") as f:
                f.writelines(righe)

        self._ricarica_vista_attiva()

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
        eventi = self.leggi_eventi_file(self.nomefile_mese(chiave_mese=chiave_mese))
        for ev in eventi:
            self.aggiorna_dati(ev["vittorie"], ev["sconfitte"], ev["metodo"])

    def carica_mese_corrente(self):
        """Azzera i contatori e ricalcola tutto leggendo il file del mese attuale."""
        self.carica_mese(datetime.now().strftime("%Y_%m"))

    def carica_lifetime(self):
        """Azzera i contatori, legge TUTTI i file mensili nella cartella dati e somma i risultati."""
        self.modalita = "lifetime"
        self.azzera_contatori()

        for nome_file in sorted(os.listdir(self.CARTELLA_DATI)):
            if nome_file.startswith("eventi_") and nome_file.endswith(".txt"):
                percorso_completo = os.path.join(self.CARTELLA_DATI, nome_file)
                eventi = self.leggi_eventi_file(percorso_completo)
                for ev in eventi:
                    self.aggiorna_dati(ev["vittorie"], ev["sconfitte"], ev["metodo"])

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

    def get_ricompensa_evento(self, vittorie):
        """Restituisce la tupla (gemme, buste, pip) per un dato numero di vittorie."""
        return self.ricompense.get(vittorie, (0, 0, 0))

    def calcola_eventi_in_gemme(self):
        """Calcola quanti ingressi extra sono pagabili con il saldo gemme attuale."""
        if self.saldo_gemme <= 0:
            return 0
        return self.saldo_gemme // self.costo_gemme

    def get_storico_eventi(self):
        """Restituisce la lista degli eventi per la vista attiva (dal più recente al più vecchio)."""
        eventi = []
        if self.modalita == "mese":
            eventi = self.leggi_eventi_file(self.nomefile_mese(chiave_mese=self.mese_selezionato))
        else:
            for nome_file in sorted(os.listdir(self.CARTELLA_DATI)):
                if nome_file.startswith("eventi_") and nome_file.endswith(".txt"):
                    percorso = os.path.join(self.CARTELLA_DATI, nome_file)
                    eventi.extend(self.leggi_eventi_file(percorso))
        return list(reversed(eventi))

    # =========================================================================
    # PARSER AUTOMATICO LOG MTG ARENA (Player.log)
    # =========================================================================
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
                return json.load(f)
        except Exception:
            return {}

    def _salva_metodi_salvati(self, metodi):
        try:
            chiavi_corso = [k for k in metodi.keys() if not k.startswith("_")]
            if len(chiavi_corso) > 200:
                for vecchia in chiavi_corso[:-200]:
                    metodi.pop(vecchia, None)
            with open(self.FILE_METODI, "w", encoding="utf-8") as f:
                json.dump(metodi, f)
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
        return (
            "constructed_event" in nome_low
            or "standard_event" in nome_low
        )

    @staticmethod
    def _estrai_blocchi_json_con_data(testo):
        """
        Estrae oggetti JSON di primo livello dal log associando a ciascuno
        la data reale del log più vicina (es. '14/12/2026 16:57:03').
        """
        blocchi = []
        profondita = 0
        inizio = None
        in_stringa = False
        escape = False

        regex_data = re.compile(r"(\d{2}/\d{2}/\d{4})\s+\d{2}:\d{2}:\d{2}")
        ultima_data_trovata = datetime.now().strftime("%d/%m/%Y")
        ultimo_idx_scansionato = 0

        for i, ch in enumerate(testo):
            if escape:
                escape = False
                continue
            if ch == "\\":
                escape = True
                continue
            if ch == '"':
                in_stringa = not in_stringa
                continue
            if in_stringa:
                continue

            if ch == "{":
                if profondita == 0:
                    intestazione = testo[ultimo_idx_scansionato:i]
                    date_match = regex_data.findall(intestazione)
                    if date_match:
                        ultima_data_trovata = date_match[-1]
                    inizio = i
                profondita += 1
            elif ch == "}" and profondita > 0:
                profondita -= 1
                if profondita == 0 and inizio is not None:
                    pezzo = testo[inizio:i + 1]
                    ultimo_idx_scansionato = i + 1
                    try:
                        blocchi.append((ultima_data_trovata, json.loads(pezzo)))
                    except Exception:
                        pass
                    inizio = None
        return blocchi

    def _cerca_corsi_ricorsivo(self, nodo, data_blocco, metodi_ingresso, run_concluse):
        """Scansiona ricorsivamente i payload JSON di MTGA per trovare iscrizioni e run concluse."""
        if isinstance(nodo, dict):
            ev_name = (
                nodo.get("EventName")
                or nodo.get("InternalEventName")
                or nodo.get("eventName")
                or ""
            )
            course_id = str(nodo.get("CourseId") or nodo.get("Id") or nodo.get("courseId") or "")
            is_nostro_evento = self._is_nome_evento_standard_bo1(ev_name)

            # 1. Rileva il metodo di pagamento all'iscrizione (EventJoin / EntryCurrency / Cost)
            for chiave_valuta in ("EntryCurrency", "CurrencyType", "entryCurrency", "currencyType", "Currency"):
                if chiave_valuta in nodo:
                    valuta = str(nodo[chiave_valuta]).lower()
                    if "gem" in valuta:
                        if course_id:
                            metodi_ingresso[course_id] = "gemme"
                        if is_nostro_evento or not ev_name:
                            metodi_ingresso["_ultimo_metodo"] = "gemme"
                    elif "gold" in valuta or "coin" in valuta:
                        if course_id:
                            metodi_ingresso[course_id] = "oro"
                        if is_nostro_evento or not ev_name:
                            metodi_ingresso["_ultimo_metodo"] = "oro"

            # Controllo variazione inventario (-2500 Gold o -375 Gems) prima/durante l'iscrizione
            for chiave_delta in ("Delta", "delta", "InventoryDelta", "inventoryDelta"):
                delta = nodo.get(chiave_delta)
                if isinstance(delta, dict):
                    gold_d = delta.get("GoldDelta") if "GoldDelta" in delta else delta.get("goldDelta", delta.get("Gold"))
                    gems_d = delta.get("GemsDelta") if "GemsDelta" in delta else delta.get("gemsDelta", delta.get("Gems"))
                    if gold_d == -self.costo_oro:
                        metodi_ingresso["_ultimo_metodo"] = "oro"
                    elif gems_d == -self.costo_gemme:
                        metodi_ingresso["_ultimo_metodo"] = "gemme"

            # 2. Associa subito il CourseId al metodo appena pagato anche a run appena iniziata
            if is_nostro_evento and course_id and course_id not in metodi_ingresso:
                if "_ultimo_metodo" in metodi_ingresso:
                    metodi_ingresso[course_id] = metodi_ingresso["_ultimo_metodo"]

            # 3. Rileva lo stato del corso evento (Course / Courses / EventGetCoursesV2)
            if is_nostro_evento:
                modulo = str(nodo.get("CurrentModule") or nodo.get("currentModule") or "")
                wins = nodo.get("CurrentWins") if "CurrentWins" in nodo else nodo.get("currentWins")
                losses = nodo.get("CurrentLosses") if "CurrentLosses" in nodo else nodo.get("currentLosses")

                if wins is None and isinstance(nodo.get("WinLossRecord"), dict):
                    wins = nodo["WinLossRecord"].get("Wins")
                    losses = nodo["WinLossRecord"].get("Losses")

                if isinstance(wins, int) and isinstance(losses, int):
                    run_finita = (
                        modulo in {"ClaimPrize", "Complete", "EventComplete"}
                        or wins == 7
                        or losses == 3
                    )
                    score_valido = (wins == 7 and 0 <= losses <= 2) or (losses == 3 and 0 <= wins <= 6)
                    if run_finita and score_valido:
                        uid = course_id if course_id else f"{ev_name}_{data_blocco}_{wins}W_{losses}L"
                        metodo = (
                            metodi_ingresso.get(course_id)
                            or metodi_ingresso.get("_ultimo_metodo")
                            or "oro"
                        )
                        run_concluse[uid] = {
                            "uid": uid,
                            "data": data_blocco,
                            "vittorie": wins,
                            "sconfitte": losses,
                            "metodo": metodo
                        }

            for valore in nodo.values():
                if isinstance(valore, str) and valore.startswith("{"):
                    try:
                        sub = json.loads(valore)
                        self._cerca_corsi_ricorsivo(sub, data_blocco, metodi_ingresso, run_concluse)
                    except Exception:
                        pass
                else:
                    self._cerca_corsi_ricorsivo(valore, data_blocco, metodi_ingresso, run_concluse)

        elif isinstance(nodo, list):
            for item in nodo:
                self._cerca_corsi_ricorsivo(item, data_blocco, metodi_ingresso, run_concluse)

    def sincronizza_da_log_mtga(self, percorso_custom=None, solo_nuove_modifiche=False):
        """
        Legge il file Player.log di MTGA, estrae eventuali Standard Event BO1 conclusi
        non ancora registrati e li importa automaticamente con la data reale del log.
        """
        percorso = percorso_custom or self.PERCORSO_LOG_MTGA
        if not os.path.exists(percorso):
            return {
                "stato": "file_non_trovato",
                "importati": 0,
                "messaggio": f"File Player.log non trovato in:\n{percorso}\n\nAssicurati che MTG Arena sia installato su questo PC."
            }

        try:
            stat = os.stat(percorso)
            if solo_nuove_modifiche:
                if stat.st_mtime == self._ultimo_mtime_log and stat.st_size == self._ultima_size_log:
                    return {"stato": "nessuna_novita", "importati": 0, "messaggio": ""}

            self._ultimo_mtime_log = stat.st_mtime
            self._ultima_size_log = stat.st_size

            with open(percorso, "r", encoding="utf-8", errors="ignore") as f:
                contenuto = f.read()
        except Exception as e:
            return {
                "stato": "errore",
                "importati": 0,
                "messaggio": f"Impossibile leggere il log di MTGA:\n{e}"
            }

        detailed_attivo = (
            "DETAILED LOGS: ENABLED" in contenuto.upper()
            or "UnityCrossThreadLogger" in contenuto
            or "CourseId" in contenuto
        )

        blocchi = self._estrai_blocchi_json_con_data(contenuto)
        metodi_ingresso = self._carica_metodi_salvati()
        run_concluse = {}

        for data_blocco, b in blocchi:
            self._cerca_corsi_ricorsivo(b, data_blocco, metodi_ingresso, run_concluse)

        self._salva_metodi_salvati(metodi_ingresso)

        gia_importati = self._carica_id_importati()
        nuovi_importati = []

        for uid, dati in run_concluse.items():
            if uid not in gia_importati:
                self.aggiungi_evento(
                    dati["vittorie"],
                    dati["sconfitte"],
                    dati["metodo"],
                    data_custom=dati["data"]
                )
                self._salva_id_importato(uid)
                nuovi_importati.append(dati)

        if nuovi_importati:
            self._ricarica_vista_attiva()
            return {
                "stato": "ok",
                "importati": len(nuovi_importati),
                "dettagli": nuovi_importati,
                "messaggio": f"Importati {len(nuovi_importati)} nuovi Standard Event BO1 dal log di MTGA!"
            }

        if not detailed_attivo and not solo_nuove_modifiche:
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
    def _esegui_singolo_ciclo(self, prob_vittoria, num_eventi=None, oro_iniziale=None, salva_storico=True):
        """Esegue un singolo ciclo di simulazione reinvestendo le gemme vinte."""
        storico_sim = [] if salva_storico else None
        oro_rimanente = oro_iniziale if oro_iniziale is not None else 0
        oro_speso = 0
        saldo_gemme = 0
        tot_buste = 0
        tot_pip = 0
        vittorie_partite = 0
        sconfitte_partite = 0
        eventi_vinti = 0
        ingressi_oro = 0
        ingressi_gemme = 0
        idx = 0

        MAX_RUN_SICUREZZA = 10000

        while idx < MAX_RUN_SICUREZZA:
            if num_eventi is not None:
                if idx >= num_eventi:
                    break
            else:
                if saldo_gemme < self.costo_gemme and oro_rimanente < self.costo_oro:
                    break

            idx += 1

            if saldo_gemme >= self.costo_gemme:
                saldo_gemme -= self.costo_gemme
                metodo_usato = "Gemme (375)"
                ingressi_gemme += 1
            else:
                if oro_iniziale is not None:
                    oro_rimanente -= self.costo_oro
                oro_speso += self.costo_oro
                metodo_usato = "Oro (2.500)"
                ingressi_oro += 1

            v = 0
            s = 0
            while v < 7 and s < 3:
                if random.random() < prob_vittoria:
                    v += 1
                else:
                    s += 1

            gemme_vinte, buste_vinte, pip_vinti = self.get_ricompensa_evento(v)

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
                    "esito": "Vinto" if v >= 4 else "Perso"
                })

        buste_shop = oro_speso // self.costo_busta_shop
        differenza_buste = tot_buste - buste_shop

        return {
            "storico": storico_sim,
            "num_eventi": idx,
            "oro_speso": oro_speso,
            "oro_rimanente": oro_rimanente,
            "ingressi_oro": ingressi_oro,
            "ingressi_gemme": ingressi_gemme,
            "saldo_gemme": saldo_gemme,
            "ingressi_extra": saldo_gemme // self.costo_gemme,
            "tot_buste": tot_buste,
            "tot_pip": tot_pip,
            "vittorie_partite": vittorie_partite,
            "sconfitte_partite": sconfitte_partite,
            "eventi_vinti": eventi_vinti,
            "buste_shop": buste_shop,
            "golden_pack_shop": buste_shop // self.buste_per_golden,
            "differenza_buste": differenza_buste
        }

    def simula_eventi(self, winrate_pct, num_eventi=None, oro_iniziale=None, cicli_media=500):
        """Simula un ciclo dettagliato + calcola la media attesa su `cicli_media` ripetizioni."""
        prob_vittoria = max(0.0, min(1.0, winrate_pct / 100.0))

        singolo = self._esegui_singolo_ciclo(prob_vittoria, num_eventi, oro_iniziale, salva_storico=True)

        tot_partite = singolo["vittorie_partite"] + singolo["sconfitte_partite"]
        singolo["wr_reale_partite"] = round((singolo["vittorie_partite"] / tot_partite) * 100, 1) if tot_partite else 0.0
        singolo["wr_eventi"] = round((singolo["eventi_vinti"] / singolo["num_eventi"]) * 100, 1) if singolo["num_eventi"] else 0.0

        somma_diff = 0
        somma_buste = 0
        somma_run = 0
        somma_pip = 0
        somma_gemme_rimaste = 0

        for _ in range(cicli_media):
            c = self._esegui_singolo_ciclo(prob_vittoria, num_eventi, oro_iniziale, salva_storico=False)
            somma_diff += c["differenza_buste"]
            somma_buste += c["tot_buste"]
            somma_run += c["num_eventi"]
            somma_pip += c["tot_pip"]
            somma_gemme_rimaste += c["saldo_gemme"]

        singolo["media_cicli"] = cicli_media
        singolo["media_diff_buste"] = round(somma_diff / cicli_media, 1)
        singolo["media_buste"] = round(somma_buste / cicli_media, 1)
        singolo["media_run"] = round(somma_run / cicli_media, 1)
        singolo["media_pip"] = round(somma_pip / cicli_media, 1)
        singolo["media_gemme_rimaste"] = round(somma_gemme_rimaste / cicli_media)

        return singolo

    def analisi_convenienza(self):
        """Confronta le buste vinte negli eventi con quelle acquistabili nello shop (inclusi Golden Pack)."""
        buste_shop = self.spesa_tot_oro // self.costo_busta_shop
        golden_pack_shop = buste_shop // self.buste_per_golden
        differenza_buste = self.tot_buste - buste_shop
        ingressi_extra = self.calcola_eventi_in_gemme()

        if self.eventi_tot == 0:
            stato = "Nessun evento registrato"
            codice = "neutro"
        elif differenza_buste > 0 or (differenza_buste == 0 and ingressi_extra > 0):
            stato = "WORTH IT! Stai battendo lo Shop"
            codice = "positivo"
        elif differenza_buste == 0 and golden_pack_shop > 0:
            stato = f"LEGGERMENTE SOTTO (persi {golden_pack_shop} Golden Pack)"
            codice = "leggero_negativo"
        elif differenza_buste == 0:
            stato = "IN PAREGGIO con lo Shop"
            codice = "neutro"
        else:
            stato = "IN PERDITA rispetto allo Shop"
            codice = "negativo"

        return {
            "buste_vinte": self.tot_buste,
            "buste_shop": buste_shop,
            "golden_pack_shop": golden_pack_shop,
            "differenza": differenza_buste,
            "ingressi_extra": ingressi_extra,
            "stato": stato,
            "codice": codice
        }