import json
import os

CARTELLA_DATI = os.path.join(os.path.expanduser("~"), "Documents", "MTGA_Event_Manager", "dati")
FILE_CONFIG = os.path.join(CARTELLA_DATI, "config.json")

LINGUE = [
    ("en", "English"),
    ("it", "Italiano"),
]

NOMI_MESI = {
    "en": {
        "01": "January", "02": "February", "03": "March", "04": "April",
        "05": "May", "06": "June", "07": "July", "08": "August",
        "09": "September", "10": "October", "11": "November", "12": "December"
    },
    "it": {
        "01": "Gennaio", "02": "Febbraio", "03": "Marzo", "04": "Aprile",
        "05": "Maggio", "06": "Giugno", "07": "Luglio", "08": "Agosto",
        "09": "Settembre", "10": "Ottobre", "11": "Novembre", "12": "Dicembre"
    },
}

TESTI = {
    "en": {
        "titolo_app": "MTGA Standard Event BO1 — Economy Manager",
        "intestazione": "Standard Event BO1",
        "lifetime": "Lifetime",
        "btn_aggiungi": "+  Add event",
        "btn_simula": "Simulate runs",
        "res_oro": "Gold spent",
        "res_gemme": "Gems balance",
        "res_ingressi": "Gem entries",
        "res_buste": "Packs won",
        "res_pip": "Play-In Points",
        "wr_partite": "Matches",
        "wr_eventi": "Events won",
        "wr_obiettivo": "pays off from {p}%",
        "wr_da4": "4 or more wins",
        "shop_eventi": "Events",
        "shop_shop": "Shop",
        "buste": "packs",
        "busta": "pack",
        "storico_titolo": "Run history",
        "auto_log": "Auto-log MTGA",
        "btn_importa": "Import from log",
        "btn_leggo_log": "Reading log…",
        "btn_modifica": "Edit",
        "btn_elimina": "Delete",
        "btn_annulla": "Cancel",
        "btn_ok": "OK",
        "btn_salva_nuovo": "Save event",
        "btn_salva_mod": "Save changes",
        "btn_simula_ok": "Simulate",
        "btn_simulo": "Simulating…",
        "btn_registra": "Record anyway",
        "tab_vuota": "No runs in this period.\nAdd an event or import it from the MTG Arena log.",
        "col_data": "Date",
        "col_score": "Score",
        "col_ingresso": "Entry",
        "col_gemme": "Gems",
        "col_buste": "Packs",
        "col_pip": "Play-In",
        "col_run": "Run",
        "col_mazzo": "Deck",
        "col_bilancio": "Balance",
        "dlg_bilancio": "Balance: {s}",
        "bil_perdita": "Loss",
        "bil_pari": "Even",
        "bil_intermedio": "Packs value",
        "bil_profitto": "Profit",
        "bil_massimo": "Max",
        "sp_titolo": "Run breakdown",
        "sp_h_perdita": "Loss",
        "sp_h_pareggio": "Break-even, thanks to the packs",
        "sp_h_intermedio": "Positive only thanks to the packs",
        "sp_h_profitto": "Profit: the gems pay back the entry",
        "sp_h_massimo": "Maximum result",
        "sp_speso": "Spent",
        "sp_ricevuto": "Received",
        "sp_bilancio": "Balance",
        "sp_ingresso": "Entry",
        "sp_ing_gemme": "{g} gems",
        "sp_ing_oro": "{o} gold  (≈ {g} gems)",
        "sp_gemme": "Gems",
        "sp_buste": "Packs",
        "sp_pip_lbl": "Play-In Points",
        "sp_val_gemme": "+{g} gems",
        "sp_val_buste": "{buste}  (store value {v} gems)",
        "sp_val_pip": "{n}  (not valued)",
        "sp_nessuna": "none",
        "sp_movimenti": "Currency in / out",
        "sp_mov": "−{o} gold, +{g} gems",
        "sp_liquido": "Spendable currency",
        "sp_liq": "{s} gems  ({p}% of the entry back)",
        "sp_liq_eq": "{s} gem-eq.  ({p}% of the entry back)",
        "sp_netto": "Including packs",
        "sp_netto_val": "{s} gem-eq.",
        "sp_g_rec": "You spent {c} gems on the entry and received {g} gems.",
        "sp_g_avanzo": "That pays the entry back with {a} gems to spare: your gem balance grows by {a} and the run funded itself.",
        "sp_g_manca": "That is {m} gems short of the entry, so your gem balance goes down by {m}.",
        "sp_o_rec": "You spent {o} gold (about {c} gems at store prices) and received {g} gems, which go into your gem balance.",
        "sp_o_basta": "They are enough to pay for a new entry with gems ({c}).",
        "sp_o_nonbasta": "On their own they are not enough for a new entry with gems ({c} needed).",
        "sp_o_manca": "In currency you got back {g} of {c} gems ({p}% of what you spent): {m} gems short, i.e. {mo} gold. The gold itself does not come back — that is the normal cost of entering with gold.",
        "sp_o_pari": "In currency you got the whole entry back: {g} gems are worth as much as the {o} gold you spent. The gold itself does not come back, but the gems can pay for the next entries.",
        "sp_b_pos": "Counting {buste} at store price ({v} gems), the overall balance is +{n} gem-equivalent.",
        "sp_b_pari": "Counting {buste} at store price ({v} gems), the overall balance breaks even.",
        "sp_b_neg": "Even counting {buste} at store price ({v} gems), the overall balance is −{n} gem-equivalent.",
        "sp_b_nessuna": "No packs this time: the overall balance is −{n} gem-equivalent.",
        "sp_b_nota": "The pack value is for comparison only: it is not added to your gem balance and does not pay for further entries.",
        "sp_pip": "You also earned {n} Play-In Point. Play-In Points are used for Qualifier Play-In events and have no store price, so they are not counted in the value.",
        "sp_nota": "Store reference: 1 pack = 1,000 gold = 200 gems, so 2,500 gold ≈ 500 gems. The pack value is only used to compare; the Gems balance only counts gems you actually received.",
        "btn_mazzi": "Decks",
        "cartella_err_tit": "Cannot open the folder",
        "filtro_tutti_mazzi": "All decks",
        "filtro_senza_mazzo": "(no deck recorded)",
        "shop_costo_busta": "~{oro} gold per pack (shop: {shop})",
        "mazzi_titolo": "Stats by deck",
        "mazzi_nota": "Runs in the selected period. \"Vs Shop\" = packs won minus what the gold spent with that deck would buy in the shop (Golden Packs count as a pack); \"Gems\" = gems won minus gems spent on entries.",
        "mazzi_partite": "Matches",
        "mazzi_wr": "Win rate",
        "mazzi_vs_shop": "Vs Shop",
        "mazzi_senza": "(no deck recorded)",
        "mazzi_vuoto": "No runs in this period.",
        "dlg_mazzo": "Deck (optional)",
        "agg_disponibile": "Update available: v{v}",
        "oro_2500": "Gold (2,500)",
        "gemme_375": "Gems (375)",
        "stato_nessun_evento": "No events recorded",
        "stato_positivo": "WORTH IT! You're beating the Shop",
        "stato_neutro": "BREAK EVEN with the Shop",
        "stato_negativo": "LOSING compared to the Shop",
        "avviso_eliminato": "Event deleted",
        "avviso_salvato": "Event saved",
        "avviso_modificato": "Changes saved",
        "avviso_nessuna_run": "No new completed runs found in MTGA log",
        "avviso_importati": "Imported {n} new Standard Event BO1 run(s) from MTGA log!",
        "popup_elimina_tit": "Delete event",
        "popup_elimina_msg": "Do you want to permanently delete the event from {data} ({v}W – {s}L)?",
        "popup_log_tit": "MTGA log setup",
        "popup_log_err": "MTGA Log",
        "log_non_trovato": "Player.log not found in:\n{percorso}\n\nMake sure MTG Arena is installed on this PC.",
        "log_disabilitati": (
            "MTG Arena's 'Detailed Logs' seem to be turned off.\n\n"
            "To enable them:\n"
            "1. Open MTG Arena → Settings (gear icon, top right)\n"
            "2. Go to 'Account'\n"
            "3. Tick 'Detailed Logs (Plugin Support)' and restart the game."
        ),
        "log_errore": "Could not read the MTGA log:\n{errore}",
        "dlg_nuovo": "New event",
        "dlg_modifica": "Edit event",
        "dlg_vittorie": "Wins",
        "dlg_sconfitte": "Losses",
        "dlg_ingresso": "Entry paid with",
        "dlg_premio_vuoto": "Pick the result to see the reward.",
        "dlg_premio": "Reward: {parti}",
        "dlg_gemme": "gems",
        "dlg_pip": "Play-In Point",
        "dlg_incompleto_tit": "Incomplete result",
        "dlg_incompleto_msg": "Select both wins and losses.",
        "dlg_saldo_tit": "Insufficient gem balance",
        "dlg_saldo_msg": "You only have {g} gems won from events (375 needed).\nDo you want to record it anyway?",
        "sim_titolo": "Standard Event BO1 Simulator",
        "sim_oro_iniz": "Starting gold",
        "sim_n_eventi": "# of events",
        "sim_wr_pct": "Match win rate (%)",
        "sim_buste": "Packs",
        "sim_gemme_rim": "Gems left",
        "sim_pip": "Play-In Points",
        "sim_oro_speso": "Gold spent",
        "sim_domanda": "Packs you'll get on average (500 simulations)",
        "sim_intro": "Enter starting gold or number of events, then press Simulate.",
        "sim_buste_medie": "≈ {n} packs",
        "sim_vs_shop": "{d} vs the shop",
        "sim_come_shop": "same as the shop",
        "sim_range": "Likely range: {a} – {b} packs",
        "sim_questa_lbl": "in this simulation (the runs below) · changes every time",
        "sim_run_val": "{n} runs",
        "sim_run_oro": "{n} with gold",
        "sim_run_gemme": " · {n} with gems",
        "sim_aiuto_titolo": "How to read the simulation",
        "sim_sp_shop": "You spent {oro} gold. With the same gold, the shop would sell you {shop} packs.",
        "sim_sp_golden": "It would also give you {n} Golden Pack, each counted as one pack: {tot} packs in total, the figure the comparison uses.",
        "sim_sp_eventi": "Playing events instead, you played {n} runs: {ro} paid with gold and {rg} paid with "
                         "the gems you won, which are reinvested automatically. You won {vinte} packs in total: "
                         "{diff} compared with the shop. These are the runs in the table.",
        "sim_sp_media": "A single simulation depends a lot on luck, so the app repeats it {c} more times with "
                        "the same win rate ({wr}). On average you win {mb} packs, {md} compared with the shop. "
                        "That's the big number at the top: the one to rely on.",
        "sim_sp_soglia": "With these rewards, events beat the shop if you win at least {p}% of your matches. "
                         "Your win rate is {wr}: {verdetto}.",
        "sim_sopra": "you're above the threshold",
        "sim_sotto": "you're below the threshold, so buying packs in the shop is better",
        "sim_sp_nota": "Gems left at the end and Play-In Points are not part of the comparison: "
                       "you'll find them in the boxes at the top.",
        "sim_err_vuoto_tit": "Missing value",
        "sim_err_vuoto_oro": "Enter the starting gold to simulate.",
        "sim_err_vuoto_ev": "Enter the number of events to simulate.",
        "sim_vuota": "Simulated runs will appear here.",
        "sim_err_val_tit": "Invalid values",
        "sim_err_val_msg": "Enter a valid whole number and a valid percentage.",
        "sim_err_wr_tit": "Invalid win rate",
        "sim_err_wr_msg": "Win rate must be between 0% and 100%.",
        "sim_err_oro_tit": "Gold out of range",
        "sim_err_oro_msg": "Enter a starting budget between 2,500 and 2,000,000 Gold.",
        "sim_err_ev_tit": "Events out of range",
        "sim_err_ev_msg": "Enter a number of events between 1 and 5,000.",
        "sim_err_run_tit": "Simulation failed",
    },
    "it": {
        "titolo_app": "MTGA Standard Event BO1 — Economy Manager",
        "intestazione": "Standard Event BO1",
        "lifetime": "Lifetime",
        "btn_aggiungi": "+  Aggiungi evento",
        "btn_simula": "Simula run",
        "res_oro": "Oro speso",
        "res_gemme": "Saldo gemme",
        "res_ingressi": "Ingressi in gemme",
        "res_buste": "Buste vinte",
        "res_pip": "Play-In Point",
        "wr_partite": "Partite",
        "wr_eventi": "Eventi vinti",
        "wr_obiettivo": "conviene dal {p}%",
        "wr_da4": "da 4 vittorie in su",
        "shop_eventi": "Eventi",
        "shop_shop": "Shop",
        "buste": "buste",
        "busta": "busta",
        "storico_titolo": "Storico run",
        "auto_log": "Auto-log MTGA",
        "btn_importa": "Importa da log",
        "btn_leggo_log": "Leggo il log…",
        "btn_modifica": "Modifica",
        "btn_elimina": "Elimina",
        "btn_annulla": "Annulla",
        "btn_ok": "OK",
        "btn_salva_nuovo": "Salva evento",
        "btn_salva_mod": "Salva modifiche",
        "btn_simula_ok": "Simula",
        "btn_simulo": "Simulo…",
        "btn_registra": "Registra",
        "tab_vuota": "Nessuna run in questo periodo.\nAggiungi un evento o importalo dal log di MTG Arena.",
        "col_data": "Data",
        "col_score": "Score",
        "col_ingresso": "Ingresso",
        "col_gemme": "Gemme",
        "col_buste": "Buste",
        "col_pip": "Play-In",
        "col_run": "Run",
        "col_mazzo": "Mazzo",
        "col_bilancio": "Bilancio",
        "dlg_bilancio": "Bilancio: {s}",
        "bil_perdita": "Perdita",
        "bil_pari": "Pari",
        "bil_intermedio": "Valore buste",
        "bil_profitto": "Profitto",
        "bil_massimo": "Massimo",
        "sp_titolo": "Dettaglio della run",
        "sp_h_perdita": "In perdita",
        "sp_h_pareggio": "In pareggio, grazie alle buste",
        "sp_h_intermedio": "In attivo solo grazie alle buste",
        "sp_h_profitto": "In profitto: le gemme ripagano l'ingresso",
        "sp_h_massimo": "Risultato massimo",
        "sp_speso": "Speso",
        "sp_ricevuto": "Ricevuto",
        "sp_bilancio": "Bilancio",
        "sp_ingresso": "Ingresso",
        "sp_ing_gemme": "{g} gemme",
        "sp_ing_oro": "{o} oro  (≈ {g} gemme)",
        "sp_gemme": "Gemme",
        "sp_buste": "Buste",
        "sp_pip_lbl": "Play-In Point",
        "sp_val_gemme": "+{g} gemme",
        "sp_val_buste": "{buste}  (valore store {v} gemme)",
        "sp_val_pip": "{n}  (non valutati)",
        "sp_nessuna": "nessuna",
        "sp_movimenti": "Valuta spesa / ricevuta",
        "sp_mov": "−{o} oro, +{g} gemme",
        "sp_liquido": "Valuta spendibile",
        "sp_liq": "{s} gemme  ({p}% dell'ingresso recuperato)",
        "sp_liq_eq": "{s} gemme eq.  ({p}% dell'ingresso recuperato)",
        "sp_netto": "Contando le buste",
        "sp_netto_val": "{s} gemme equivalenti",
        "sp_g_rec": "Hai speso {c} gemme per l'ingresso e ne hai ricevute {g}.",
        "sp_g_avanzo": "Ripagano l'ingresso e ne avanzano {a}: il saldo gemme sale di {a} e la run si è finanziata da sola.",
        "sp_g_manca": "Ne mancano {m} per ripagare l'ingresso, quindi il saldo gemme scende di {m}.",
        "sp_o_rec": "Hai speso {o} oro (circa {c} gemme ai prezzi dello store) e ricevuto {g} gemme, che entrano nel saldo gemme.",
        "sp_o_basta": "Bastano per pagare un nuovo ingresso in gemme ({c}).",
        "sp_o_nonbasta": "Da sole non bastano per un nuovo ingresso in gemme (ne servono {c}).",
        "sp_o_manca": "In valuta hai recuperato {g} gemme su {c} ({p}% della spesa): ne mancano {m}, cioè {mo} oro. L'oro investito non torna: è il costo normale di un ingresso pagato in oro.",
        "sp_o_pari": "In valuta hai recuperato tutto l'ingresso: {g} gemme valgono quanto i {o} oro spesi. L'oro non torna, ma le gemme pagano i prossimi ingressi.",
        "sp_b_pos": "Contando {buste} al prezzo dello store ({v} gemme), il bilancio complessivo è di +{n} gemme equivalenti.",
        "sp_b_pari": "Contando {buste} al prezzo dello store ({v} gemme), il bilancio complessivo è in pareggio.",
        "sp_b_neg": "Anche contando {buste} al prezzo dello store ({v} gemme), il bilancio complessivo resta di −{n} gemme equivalenti.",
        "sp_b_nessuna": "Nessuna busta questa volta: il bilancio complessivo è di −{n} gemme equivalenti.",
        "sp_b_nota": "Il valore delle buste serve solo per il confronto: non entra nel saldo gemme e non finanzia altri ingressi.",
        "sp_pip": "In più hai ottenuto {n} Play-In Point. I Play-In Point servono per le qualificazioni e non hanno un prezzo nello store, quindi non sono conteggiati nel valore.",
        "sp_nota": "Riferimento dello store: 1 busta = 1.000 oro = 200 gemme, quindi 2.500 oro ≈ 500 gemme. Il valore delle buste serve solo per il confronto; il Saldo gemme conta solo le gemme ricevute davvero.",
        "btn_mazzi": "Mazzi",
        "cartella_err_tit": "Impossibile aprire la cartella",
        "filtro_tutti_mazzi": "Tutti i mazzi",
        "filtro_senza_mazzo": "(mazzo non registrato)",
        "shop_costo_busta": "~{oro} oro a busta (shop: {shop})",
        "mazzi_titolo": "Statistiche per mazzo",
        "mazzi_nota": "Run del periodo selezionato. \"Vs Shop\" = buste vinte meno quelle che l'oro speso con quel mazzo avrebbe comprato nello shop (le Golden Pack contano come una busta); \"Gemme\" = gemme vinte meno quelle spese per gli ingressi.",
        "mazzi_partite": "Partite",
        "mazzi_wr": "Win rate",
        "mazzi_vs_shop": "Vs Shop",
        "mazzi_senza": "(mazzo non registrato)",
        "mazzi_vuoto": "Nessuna run in questo periodo.",
        "dlg_mazzo": "Mazzo (facoltativo)",
        "agg_disponibile": "Aggiornamento disponibile: v{v}",
        "oro_2500": "Oro (2.500)",
        "gemme_375": "Gemme (375)",
        "stato_nessun_evento": "Nessun evento registrato",
        "stato_positivo": "WORTH IT! Stai battendo lo Shop",
        "stato_neutro": "IN PAREGGIO con lo Shop",
        "stato_negativo": "IN PERDITA rispetto allo Shop",
        "avviso_eliminato": "Evento eliminato",
        "avviso_salvato": "Evento salvato",
        "avviso_modificato": "Modifiche salvate",
        "avviso_nessuna_run": "Nessuna nuova run conclusa nel log di MTGA",
        "avviso_importati": "Importati {n} nuovi Standard Event BO1 dal log di MTGA!",
        "popup_elimina_tit": "Elimina evento",
        "popup_elimina_msg": "Vuoi eliminare definitivamente l'evento del {data} ({v}V – {s}S)?",
        "popup_log_tit": "Configurazione log MTGA",
        "popup_log_err": "Log MTGA",
        "log_non_trovato": "File Player.log non trovato in:\n{percorso}\n\nAssicurati che MTG Arena sia installato su questo PC.",
        "log_disabilitati": (
            "I 'Detailed Logs' sembrano disattivati su MTG Arena.\n\n"
            "Per attivarli:\n"
            "1. Apri MTG Arena → Impostazioni (rotella in alto a destra)\n"
            "2. Vai su 'Account'\n"
            "3. Spunta 'Detailed Logs (Plugin Support)' e riavvia il gioco."
        ),
        "log_errore": "Impossibile leggere il log di MTGA:\n{errore}",
        "dlg_nuovo": "Nuovo evento",
        "dlg_modifica": "Modifica evento",
        "dlg_vittorie": "Vittorie",
        "dlg_sconfitte": "Sconfitte",
        "dlg_ingresso": "Ingresso pagato con",
        "dlg_premio_vuoto": "Scegli il risultato per vedere il premio.",
        "dlg_premio": "Premio: {parti}",
        "dlg_gemme": "gemme",
        "dlg_pip": "Play-In Point",
        "dlg_incompleto_tit": "Risultato incompleto",
        "dlg_incompleto_msg": "Scegli sia le vittorie sia le sconfitte.",
        "dlg_saldo_tit": "Saldo gemme insufficiente",
        "dlg_saldo_msg": "Hai solo {g} gemme vinte dagli eventi (servono 375).\nVuoi registrare comunque l'evento?",
        "sim_titolo": "Simulatore Standard Event BO1",
        "sim_oro_iniz": "Oro iniziale",
        "sim_n_eventi": "N° eventi",
        "sim_wr_pct": "Win rate partite (%)",
        "sim_buste": "Buste",
        "sim_gemme_rim": "Gemme rimaste",
        "sim_pip": "Play-In Point",
        "sim_oro_speso": "Oro speso",
        "sim_domanda": "Buste che farai in media (500 simulazioni)",
        "sim_intro": "Inserisci l'oro iniziale o il numero di eventi e premi Simula.",
        "sim_buste_medie": "≈ {n} buste",
        "sim_vs_shop": "{d} rispetto allo shop",
        "sim_come_shop": "come lo shop",
        "sim_range": "Range probabile: {a} – {b} buste",
        "sim_questa_lbl": "in questa simulazione (le run qui sotto) · cambia ogni volta",
        "sim_run_val": "{n} run",
        "sim_run_oro": "{n} con oro",
        "sim_run_gemme": " · {n} con gemme",
        "sim_aiuto_titolo": "Come leggere la simulazione",
        "sim_sp_shop": "Hai speso {oro} oro. Con lo stesso oro, nello shop compreresti {shop} buste.",
        "sim_sp_golden": "Avresti anche {n} Golden Pack, che contano come una busta ciascuna: in tutto {tot} buste, il numero usato nel confronto.",
        "sim_sp_eventi": "Giocando gli eventi, invece, hai fatto {n} run: {ro} pagate in oro e {rg} pagate con "
                         "le gemme vinte, che vengono reinvestite in automatico. In totale hai vinto {vinte} buste: "
                         "{diff} rispetto allo shop. Sono le run nella tabella.",
        "sim_sp_media": "Una sola simulazione dipende molto dalla fortuna, per questo l'app la ripete altre {c} "
                        "volte con lo stesso win rate ({wr}). In media vinci {mb} buste, {md} rispetto allo shop. "
                        "È il numero grande in alto: quello su cui basarti.",
        "sim_sp_soglia": "Con questi premi gli eventi convengono più dello shop se vinci almeno il {p}% delle "
                         "partite. Il tuo win rate è {wr}: {verdetto}.",
        "sim_sopra": "sei sopra la soglia",
        "sim_sotto": "sei sotto la soglia, quindi conviene comprare le buste nello shop",
        "sim_sp_nota": "Le gemme rimaste alla fine e i Play-In Point non entrano nel confronto: "
                       "li trovi nei riquadri in alto.",
        "sim_err_vuoto_tit": "Valore mancante",
        "sim_err_vuoto_oro": "Inserisci l'oro iniziale da simulare.",
        "sim_err_vuoto_ev": "Inserisci il numero di eventi da simulare.",
        "sim_vuota": "Le run simulate compariranno qui.",
        "sim_err_val_tit": "Valori non validi",
        "sim_err_val_msg": "Inserisci un numero intero valido e una percentuale.",
        "sim_err_wr_tit": "Win rate non valido",
        "sim_err_wr_msg": "Il win rate deve essere compreso tra 0% e 100%.",
        "sim_err_oro_tit": "Oro fuori intervallo",
        "sim_err_oro_msg": "Inserisci un budget iniziale compreso tra 2.500 e 2.000.000 Oro.",
        "sim_err_ev_tit": "Eventi fuori intervallo",
        "sim_err_ev_msg": "Inserisci un numero di eventi compreso tra 1 e 5.000.",
        "sim_err_run_tit": "Simulazione non riuscita",
    },
}


def carica_lingua():
    try:
        if os.path.isfile(FILE_CONFIG):
            with open(FILE_CONFIG, "r", encoding="utf-8") as f:
                codice = json.load(f).get("lang", "en")
                if codice in TESTI:
                    return codice
    except Exception:
        pass
    return "en"


def salva_lingua(codice):
    try:
        os.makedirs(CARTELLA_DATI, exist_ok=True)
        with open(FILE_CONFIG, "w", encoding="utf-8") as f:
            json.dump({"lang": codice}, f)
    except Exception:
        pass


_lingua_corrente = carica_lingua()


def lingua():
    return _lingua_corrente


def imposta_lingua(codice):
    global _lingua_corrente
    if codice in TESTI:
        _lingua_corrente = codice
        salva_lingua(codice)


def t(chiave, **kwargs):
    testo = TESTI.get(_lingua_corrente, TESTI["en"]).get(chiave, chiave)
    return testo.format(**kwargs) if kwargs else testo


def nome_mese(codice_mese):
    return NOMI_MESI.get(_lingua_corrente, NOMI_MESI["en"]).get(codice_mese, codice_mese)
