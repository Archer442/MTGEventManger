"""Test su cartelle temporanee: non toccano mai i dati veri né il log di MTGA."""
import json
import os
import re
import sys
import tempfile
import unittest
from datetime import datetime
from unittest import mock

RADICE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, RADICE)

import i18n
import percorsi
from EventManager import EventManager


def corso(uid, vittorie, sconfitte, **extra):
    return json.dumps({"Courses": [{
        "CourseId": uid, "InternalEventName": "Constructed_Event_2026", "CurrentModule": "ClaimPrize",
        "CurrentWins": vittorie, "CurrentLosses": sconfitte, **extra}]}) + "\n"


def pagamento(uid, gemme=False):
    voce = {"InventoryGems": -375} if gemme else {"InventoryGold": -2500}
    return json.dumps({"Changes": [{"Source": "EventPayEntry", "SourceId": uid, **voce}]}) + "\n"


def ora(giorno):
    return f"[UnityCrossThreadLogger]{giorno} 10:00:00\n"


class ConCartelle(unittest.TestCase):
    def setUp(self):
        cartella = tempfile.TemporaryDirectory()
        self.addCleanup(cartella.cleanup)
        dati, log = os.path.join(cartella.name, "dati"), os.path.join(cartella.name, "log")
        os.makedirs(log)
        self.cartella = cartella.name
        self.log, self.log_prec = os.path.join(log, "Player.log"), os.path.join(log, "Player-prev.log")
        modifiche = mock.patch.multiple(
            EventManager, CARTELLA_DATI=dati, FILE_IMPORTATI=os.path.join(dati, "log_importati.txt"),
            FILE_METODI=os.path.join(dati, "metodi_ingresso.json"), PERCORSO_LOG_MTGA=self.log,
            PERCORSO_LOG_PRECEDENTE=self.log_prec)
        modifiche.start()
        self.addCleanup(modifiche.stop)
        self.m = EventManager()
        self.m.carica_lifetime()

    def scrivi(self, testo, percorso=None, modo="w"):
        with open(percorso or self.log, modo, encoding="utf-8") as f:
            f.write(testo)

    def eventi(self):
        return [(e["data"], e["vittorie"], e["sconfitte"], e["metodo"], e["incerto"], e["mazzo"])
                for e in self.m.get_storico_eventi()]


class TestLog(ConCartelle):
    def test_importa_una_volta_sola(self):
        self.scrivi(ora("20/12/2026") + pagamento("a", gemme=True)
                    + corso("a", 5, 3, CourseDeckSummary={"Name": "Mono; Red"}))
        self.assertEqual(self.m.sincronizza_da_log_mtga()["importati"], 1)
        self.assertEqual(self.m.sincronizza_da_log_mtga()["importati"], 0)
        self.assertEqual(self.eventi(), [("20/12/2026", 5, 3, "gemme", False, "Mono, Red")])

    def test_altri_eventi_e_run_in_corso_ignorati(self):
        self.scrivi(ora("20/12/2026") + corso("a", 2, 1, CurrentModule="CreateMatch")
                    + corso("b", 7, 0).replace("Constructed_Event", "Trad_Constructed_Event"))
        self.assertEqual(self.m.sincronizza_da_log_mtga()["importati"], 0)

    def test_run_conclusa_nella_sessione_precedente(self):
        self.scrivi(ora("19/12/2026") + pagamento("a") + corso("a", 7, 1), self.log_prec)
        self.scrivi(ora("20/12/2026") + corso("a", 7, 1))
        self.m.sincronizza_da_log_mtga()
        self.assertEqual(self.eventi(), [("19/12/2026", 7, 1, "oro", False, "")])

    def test_data_dentro_json_ignorata(self):
        self.scrivi(ora("20/12/2026") + '{"EndTime":"2027-01-15T10:00:00Z"}\n' + corso("a", 3, 3))
        self.m.sincronizza_da_log_mtga()
        self.assertEqual(self.eventi()[0][0], "20/12/2026")

    def test_data_americana(self):
        self.scrivi(ora("12/20/2026") + ora("12/05/2026") + corso("a", 3, 3))
        self.m.sincronizza_da_log_mtga()
        self.assertEqual(self.eventi()[0][0], "05/12/2026")

    def test_valuta_sconosciuta_segnalata(self):
        self.scrivi(ora("20/12/2026") + corso("a", 3, 3))
        self.assertTrue(self.m.sincronizza_da_log_mtga()["dettagli"][0]["incerto"])
        ev = self.m.get_storico_eventi()[0]
        self.assertEqual((ev["metodo"], ev["incerto"]), ("oro", True))
        self.m.modifica_evento(ev["file"], ev["indice"], 3, 3, "gemme")
        self.assertFalse(self.m.get_storico_eventi()[0]["incerto"])

    def test_solo_la_parte_nuova(self):
        self.scrivi(ora("20/12/2026"))
        self.m.sincronizza_da_log_mtga(solo_nuove_modifiche=True)
        self.scrivi(corso("a", 3, 3), modo="a")
        with mock.patch.object(self.m, "_leggi_da", wraps=self.m._leggi_da) as leggi:
            self.assertEqual(self.m.sincronizza_da_log_mtga(solo_nuove_modifiche=True)["importati"], 1)
        self.assertGreater(leggi.call_args.args[1], 0)

    def test_riprova_dopo_un_salvataggio_fallito(self):
        self.scrivi(ora("20/12/2026"))
        self.m.sincronizza_da_log_mtga(solo_nuove_modifiche=True)
        self.scrivi(corso("a", 3, 3), modo="a")
        with mock.patch("percorsi.scrivi_file", side_effect=PermissionError("bloccato")):
            with self.assertRaises(PermissionError):
                self.m.sincronizza_da_log_mtga(solo_nuove_modifiche=True)
        self.assertEqual(self.m.sincronizza_da_log_mtga(solo_nuove_modifiche=True)["importati"], 1)

    def test_id_non_salvato_non_crea_doppioni(self):
        self.scrivi(ora("20/12/2026") + corso("a", 3, 3))
        with mock.patch.object(self.m, "_salva_id_importato", side_effect=PermissionError("bloccato")):
            for _ in range(3):
                with self.assertRaises(PermissionError):
                    self.m.sincronizza_da_log_mtga(solo_nuove_modifiche=True)
        self.m.sincronizza_da_log_mtga(solo_nuove_modifiche=True)
        self.assertEqual(len(self.eventi()), 1)

    def test_log_di_esempio(self):
        self.m.sincronizza_da_log_mtga(os.path.join(RADICE, "tests", "esempio_log", "Player.log"))
        self.assertEqual([e[1:4] for e in self.eventi()], [(2, 3, "oro"), (7, 1, "gemme"), (5, 3, "oro")])
        self.assertEqual([e[4] for e in self.eventi()], [True, False, False])


class TestDati(ConCartelle):
    def test_scrittura_interrotta_non_perde_il_mese(self):
        for _ in range(5):
            self.m.aggiungi_evento(3, 3, "oro", "10/12/2026")
        ev = self.m.get_storico_eventi()[0]
        with mock.patch("percorsi.os.fsync", side_effect=OSError("disco pieno")):
            with self.assertRaises(OSError):
                self.m.elimina_evento(ev["file"], ev["indice"])
        self.assertEqual(len(self.eventi()), 5)

    def test_cambio_data_sposta_di_mese(self):
        self.m.aggiungi_evento(3, 3, "oro", "10/12/2026", "Rosso")
        ev = self.m.get_storico_eventi()[0]
        nuova = self.m.modifica_evento(ev["file"], ev["indice"], 4, 3, "oro", data="30/11/2026")
        self.assertTrue(nuova["file"].endswith("eventi_2026_11.txt"))
        self.assertEqual(self.eventi(), [("30/11/2026", 4, 3, "oro", False, "Rosso")])

    def test_storico_ordinato_per_data(self):
        for giorno in ("10/12/2026", "12/12/2026", "11/12/2026"):
            self.m.aggiungi_evento(3, 3, "oro", giorno)
        self.assertEqual([e[0][:2] for e in self.eventi()], ["12", "11", "10"])

    def test_file_senza_a_capo_finale(self):
        percorso = self.m.nomefile_mese("10/12/2026")
        self.scrivi("10/12/2026;3;3;oro", percorso)
        self.m.aggiungi_evento(7, 0, "gemme", "11/12/2026")
        self.assertEqual(len(self.eventi()), 2)

    def test_nuovi_premi_non_cambiano_lo_storico(self):
        nuovi = dict(EventManager.ricompense)
        nuovi[7] = (1000, 5, 0)
        tabelle = EventManager.tabelle_premi + [(datetime(2027, 1, 1), nuovi)]
        with mock.patch.multiple(EventManager, tabelle_premi=tabelle, ricompense=nuovi):
            self.assertEqual(self.m.get_ricompensa_evento(7, "31/12/2026")[0], 500)
            self.assertEqual(self.m.get_ricompensa_evento(7, "01/01/2027")[0], 1000)
            self.assertEqual(self.m.get_ricompensa_evento(7)[0], 1000)

    def test_confronto_mazzi_conta_le_gemme(self):
        for _ in range(10):
            self.m.aggiungi_evento(3, 3, "oro", "10/12/2026", "Oro")
            self.m.aggiungi_evento(3, 3, "gemme", "10/12/2026", "Gemme")
        vs = {g["mazzo"]: g["vs_shop"] for g in self.m.riepilogo_mazzi(self.m.get_storico_eventi())}
        self.assertEqual(vs, {"Oro": -7.0, "Gemme": 1.2})
        self.m.imposta_filtro_mazzo("Oro")
        self.assertEqual(self.m.analisi_convenienza()["differenza"], -7.0)


class TestCalcoli(unittest.TestCase):
    def test_probabilita_e_soglia(self):
        m = EventManager.__new__(EventManager)
        for p in range(101):
            self.assertAlmostEqual(m._distribuzione_esiti(p / 100)[1][-1], 1)
        self.assertEqual(m.soglia_convenienza(), 54)
        self.assertEqual(m.tabella_winrate()[2], 71)

    def test_simulatore_segnala_il_limite(self):
        m = EventManager.__new__(EventManager)
        self.assertEqual(m.simula_eventi(50, oro_iniziale=10000, cicli_media=20)["cicli_interrotti"], 0)
        self.assertEqual(m.simula_eventi(100, oro_iniziale=2500, cicli_media=3)["cicli_interrotti"], 3)
        self.assertEqual(m.simula_eventi(100, num_eventi=10, cicli_media=3)["cicli_interrotti"], 0)


class TestTestiEPercorsi(ConCartelle):
    def test_traduzioni_allineate(self):
        def segnaposto(testo):
            return set(re.findall(r"{(\w+)}", testo))
        en, it = i18n.TESTI["en"], i18n.TESTI["it"]
        self.assertEqual(set(en), set(it))
        for chiave in en:
            self.assertEqual(segnaposto(en[chiave]), segnaposto(it[chiave]), chiave)

    def test_trova_log_in_altra_libreria_steam(self):
        disco = os.path.join(self.cartella, "disco")
        steam = os.path.join(self.cartella, ".local", "share", "Steam", "steamapps")
        log = os.path.join(disco, "steamapps", "compatdata", "2141910", "pfx", "drive_c", "users", "steamuser",
                           percorsi._LOG_IN_PROFILO)
        os.makedirs(steam)
        os.makedirs(log)
        self.scrivi(f'"libraryfolders" {{ "1" {{ "path"\t\t"{disco}" }} }}', os.path.join(steam, "libraryfolders.vdf"))
        self.scrivi("", os.path.join(log, "Player.log"))
        self.assertEqual(percorsi.trova_cartella_log(self.cartella), log)


if __name__ == "__main__":
    unittest.main()
