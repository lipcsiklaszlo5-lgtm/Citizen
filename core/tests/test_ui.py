import json
import unittest
from pathlib import Path

PAGE = (Path(__file__).resolve().parents[1] / "citizen" / "work_ui.html").read_text(encoding="utf-8")

EXAMPLES = Path(__file__).resolve().parent.parent / "examples"


class TestUi(unittest.TestCase):
    def test_page_has_all_panels(self):
        for marker in ("Citizen · Nyírbátor", "Írj feladatot a Citizennek",
                       "Térkép (Digitális Iker)", "Jelentés &amp; Táblázat",
                       "Audit napló", "+ Terepi esemény",
                       "Készíts reggeli helyzetképet", "/logo.png", "Oldalfrissítés"):
            self.assertIn(marker, PAGE)

    def test_tenant_sites_have_coordinates(self):
        tenant = json.loads((EXAMPLES / "tenant_nyirbator.json").read_text())
        self.assertTrue(all("lat" in s and "lon" in s for s in tenant["sites"]))


if __name__ == "__main__":
    unittest.main()
