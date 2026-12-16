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
        "wr_obiettivo": "target above 52%",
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
        "col_esito": "Result",
        "col_ingresso": "Entry",
        "col_gemme": "Gems",
        "col_buste": "Packs",
        "col_pip": "Play-In",
        "col_run": "Run",
        "col_mazzo": "Deck",
        "btn_mazzi": "Decks",
        "mazzi_titolo": "Stats by deck",
        "mazzi_nota": "Runs in the selected period. \"Vs Shop\" = packs won minus packs the gold spent with that deck would buy; \"Gems\" = gems won minus gems spent on entries.",
        "mazzi_partite": "Matches",
        "mazzi_wr": "Win rate",
        "mazzi_vs_shop": "Vs Shop",
        "mazzi_senza": "(no deck recorded)",
        "mazzi_vuoto": "No runs in this period.",
        "dlg_mazzo": "Deck (optional)",
        "agg_disponibile": "Update available: v{v}",
        "esito_vinto": "Won",
        "esito_perso": "Lost",
        "oro_2500": "Gold (2,500)",
        "gemme_375": "Gems (375)",
        "stato_nessun_evento": "No events recorded",
        "stato_positivo": "WORTH IT! You're beating the Shop",
        "stato_leggero_neg": "SLIGHTLY BELOW (missed {n} Golden Pack)",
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
        "sim_intro_1": "Choose starting gold or number of events, then click Simulate.",
        "sim_intro_2": "Results are compared against the average of 500 simulations.",
        "sim_intro_3": "Won gems are automatically reinvested into new entries.",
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
        "sim_res_1": "{diff} packs vs shop: {vinte} won vs {shop} + {golden} Golden Pack",
        "sim_res_2": "Average over {cicli} sims: {diff} packs vs shop  ({buste} packs, ~{run} runs, ~{pip} PIP, ~{gemme} gems)",
        "sim_res_3": "{n} runs ({oro} gold, {gemme} gems{resto})   Matches {wr}% ({v}W – {s}L)   Events {wre}% ({ev}/{n})   {extra} extra entries",
        "sim_resto": ", {oro} gold left",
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
        "wr_obiettivo": "obiettivo oltre 52%",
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
        "col_esito": "Esito",
        "col_ingresso": "Ingresso",
        "col_gemme": "Gemme",
        "col_buste": "Buste",
        "col_pip": "Play-In",
        "col_run": "Run",
        "col_mazzo": "Mazzo",
        "btn_mazzi": "Mazzi",
        "mazzi_titolo": "Statistiche per mazzo",
        "mazzi_nota": "Run del periodo selezionato. \"Vs Shop\" = buste vinte meno le buste che l'oro speso con quel mazzo avrebbe comprato; \"Gemme\" = gemme vinte meno quelle spese per gli ingressi.",
        "mazzi_partite": "Partite",
        "mazzi_wr": "Win rate",
        "mazzi_vs_shop": "Vs Shop",
        "mazzi_senza": "(mazzo non registrato)",
        "mazzi_vuoto": "Nessuna run in questo periodo.",
        "dlg_mazzo": "Mazzo (facoltativo)",
        "agg_disponibile": "Aggiornamento disponibile: v{v}",
        "esito_vinto": "Vinto",
        "esito_perso": "Perso",
        "oro_2500": "Oro (2.500)",
        "gemme_375": "Gemme (375)",
        "stato_nessun_evento": "Nessun evento registrato",
        "stato_positivo": "WORTH IT! Stai battendo lo Shop",
        "stato_leggero_neg": "LEGGERMENTE SOTTO (persi {n} Golden Pack)",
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
        "sim_intro_1": "Scegli oro o numero di eventi, poi premi Simula.",
        "sim_intro_2": "Il risultato è confrontato con la media di 500 simulazioni.",
        "sim_intro_3": "Le gemme vinte vengono reinvestite in nuovi ingressi.",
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
        "sim_res_1": "{diff} buste rispetto allo shop: {vinte} vinte contro {shop} + {golden} Golden Pack",
        "sim_res_2": "Media su {cicli} simulazioni: {diff} buste vs shop  ({buste} buste, ~{run} run, ~{pip} PIP, ~{gemme} gemme)",
        "sim_res_3": "{n} run ({oro} oro, {gemme} gemme{resto})   Partite {wr}% ({v}V – {s}S)   Eventi {wre}% ({ev}/{n})   {extra} ingressi extra",
        "sim_resto": ", resto {oro} oro",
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
