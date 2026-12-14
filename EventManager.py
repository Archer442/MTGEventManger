from datetime import datetime
import os
import random


class EventMenager:
    # Costanti di costo degli eventi e shop
    costo_oro = 2500
    costo_gemme = 375
    costo_busta_shop = 1000
    buste_per_golden = 10

    # Percorso fisso nella cartella Documenti dell'utente
    CARTELLA_DATI = os.path.join(os.path.expanduser("~"), "Documents", "MTGA_Event_Manager", "dati")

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
        self.saldo_gemme = 0
        self.spesa_tot_oro = 0
        self.tot_buste = 0
        self.tot_pip = 0
        self.vittorie_tot = 0
        self.sconfitte_tot = 0
        self.eventi_tot = 0
        self.eventi_vinti = 0  # Eventi con almeno 4 vittorie

        self.carica_mese_corrente()

    def nomefile_mese(self):
        """Restituisce il percorso completo del file relativo al mese e anno correnti."""
        nome_file = datetime.now().strftime("eventi_%Y_%m.txt")
        return os.path.join(self.CARTELLA_DATI, nome_file)

    def aggiungi_evento(self, vittorie, sconfitte, metodo_pagamento):
        """Salva un nuovo evento sul file del mese corrente e aggiorna i totali in memoria."""
        data = datetime.now().strftime("%d/%m/%Y")

        with open(self.nomefile_mese(), "a", encoding="utf-8") as f:
            f.write(f"{data};{vittorie};{sconfitte};{metodo_pagamento}\n")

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
            self.carica_mese_corrente()

    def carica_mese_corrente(self):
        """Azzera i contatori e ricalcola tutto leggendo il file del mese attuale."""
        self.modalita = "mese"
        self.azzera_contatori()
        eventi = self.leggi_eventi_file(self.nomefile_mese())
        for ev in eventi:
            self.aggiorna_dati(ev["vittorie"], ev["sconfitte"], ev["metodo"])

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
            eventi = self.leggi_eventi_file(self.nomefile_mese())
        else:
            for nome_file in sorted(os.listdir(self.CARTELLA_DATI)):
                if nome_file.startswith("eventi_") and nome_file.endswith(".txt"):
                    percorso = os.path.join(self.CARTELLA_DATI, nome_file)
                    eventi.extend(self.leggi_eventi_file(percorso))
        return list(reversed(eventi))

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
        """
        Simula un ciclo dettagliato + calcola la media attesa su `cicli_media` (default 500) ripetizioni.
        """
        prob_vittoria = max(0.0, min(1.0, winrate_pct / 100.0))

        # 1. Singolo ciclo visibile riga per riga
        singolo = self._esegui_singolo_ciclo(prob_vittoria, num_eventi, oro_iniziale, salva_storico=True)

        tot_partite = singolo["vittorie_partite"] + singolo["sconfitte_partite"]
        singolo["wr_reale_partite"] = round((singolo["vittorie_partite"] / tot_partite) * 100, 1) if tot_partite else 0.0
        singolo["wr_eventi"] = round((singolo["eventi_vinti"] / singolo["num_eventi"]) * 100, 1) if singolo["num_eventi"] else 0.0

        # 2. Media su N cicli fissi (es. 500) per annullare la varianza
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