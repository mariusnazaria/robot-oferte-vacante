import json, os, sys, tempfile, unittest
from datetime import date, timedelta
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0, str(Path(__file__).parent.parent))
import robot

AZI = date.today()
OFERTA = {"cheie": "zbor/BGY/2027-02", "pret": 140, "normal": 400, "reducere": 65, "nume": "Milano", "cod": "milan", "direct": True, "companii": ["Wizz Air"],
          "plecare": AZI + timedelta(40), "retur": AZI + timedelta(44), "link": "https://hisky.aero/"}


class Rulare(unittest.TestCase):
    def test_complet(self):
        trimise = []
        def tg(metoda, poza=None, **d):
            if metoda == "getUpdates":
                return [{"my_chat_member": {"chat": {"id": -100123, "type": "channel"}}}]
            if metoda == "sendPhoto":
                self.assertTrue(poza.startswith(b"\xff\xd8"))
            trimise.append(d)
        with tempfile.TemporaryDirectory() as t, patch.object(robot, "DATE", Path(t)), patch.object(robot, "telegram", tg), \
                patch.object(robot, "cauta", lambda *a: ([OFERTA], ["Zbor.md: merge"])):
            with patch.dict(os.environ, {"TEST_MANUAL": "1"}):
                robot.main()
            self.assertEqual(len(trimise), 2)
            self.assertEqual(trimise[1]["chat_id"], -100123)
            with patch.dict(os.environ, {"TEST_MANUAL": ""}):
                robot.main()
            self.assertEqual(len(trimise), 2)  # aceeași ofertă nu se repetă

    def test_cheia_nu_apare_in_erori(self):
        with patch.dict(os.environ, {"TELEGRAM_TOKEN": "123:SECRET"}), \
                patch("urllib.request.urlopen", side_effect=OSError("bot123:SECRET")):
            with self.assertRaises(RuntimeError) as e:
                robot.telegram("getMe")
        self.assertNotIn("SECRET", str(e.exception))


if __name__ == "__main__":
    unittest.main()
