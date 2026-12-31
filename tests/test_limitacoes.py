import unittest

import limitacoes as L


class Regras(unittest.TestCase):
    def test_plano(self):
        rows = L.plan_rows(99, 0, 2000, True)
        self.assertEqual([r["status"] for r in rows], ["adjust"] * 4)
        self.assertEqual([r["status"] for r in L.plan_rows(100, 2, 0, False)], ["ok"] * 3)
        self.assertEqual(L.plan_rows(None, None, None, None), [])

    def test_placa(self):
        rows = L.parse_gpu("8, 16, 50.00, 30.00")
        self.assertEqual(rows[0]["status"], "adjust")
        self.assertEqual(rows[1]["value"], "30 W de 50 W")
        self.assertEqual(L.parse_gpu("[N/A], [N/A], [N/A], [N/A]"), [])

    def test_veredito(self):
        base = {"peak": 80, "limit": 100, "hot": False}
        self.assertEqual(L.verdict(base, 3500, 2600)["status"], "ok")
        self.assertEqual(L.verdict(dict(base, peak=97), 3500, 2600)["value"], "Limitado por calor")
        self.assertEqual(L.verdict(dict(base, limit=70), 3500, 2600)["status"], "adjust")
        self.assertEqual(L.verdict(base, 2000, 2600)["value"], "Abaixo do clock base")
        self.assertEqual(L.verdict(dict(base, limit=None), None, 2600)["status"], "unknown")


if __name__ == "__main__":
    unittest.main()
