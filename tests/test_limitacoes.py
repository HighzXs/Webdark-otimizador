import unittest

import limitacoes as L


class Regras(unittest.TestCase):
    def test_plano(self):
        rows = L.plan_rows(99, 0, 2000, True)
        self.assertEqual([r["status"] for r in rows], ["adjust"] * 4)
        self.assertEqual([r["status"] for r in L.plan_rows(100, 2, 0, False)], ["ok"] * 3)
        self.assertEqual(L.plan_rows(None, None, None, None), [])

    def test_placa(self):
        rows = L.parse_gpu("8, 16, 50.00, 30.00, 3900, 4096")
        self.assertEqual(rows[0]["status"], "adjust")
        self.assertEqual(rows[1]["value"], "30 W de 50 W")
        self.assertEqual(rows[2]["status"], "adjust")
        self.assertEqual(L.parse_gpu(", ".join(["[N/A]"] * 6)), [])

    def test_memoria_e_disco(self):
        rows = L.ram_rows([{"speed": 3200, "conf": 2666}], 90, 95)
        self.assertEqual([r["status"] for r in rows], ["adjust"] * 4)
        self.assertEqual([r["status"] for r in L.ram_rows([{"speed": 3200, "conf": 3200}] * 2, 40, None)], ["ok"] * 3)
        self.assertEqual([r["status"] for r in L.disk_rows(5, 100, "HDD")], ["adjust"] * 2)

    def test_placa_com_carga(self):
        s = {"gpu_use": 99, "gpu_temp": 70, "gpu_mhz": 1500}
        self.assertEqual(L.gpu_verdict([s] * 4)["status"], "ok")
        self.assertEqual(L.gpu_verdict([dict(s, gpu_temp=90)])["value"], "Limitada por calor")
        self.assertEqual(L.gpu_verdict([dict(s, gpu_cap=True, gpu_soft_heat=True)])["value"], "No limite de energia")
        self.assertEqual(L.gpu_verdict([dict(s, gpu_temp=80, gpu_soft_heat=True)])["value"], "Limitada por calor")
        self.assertEqual(L.gpu_verdict([dict(s, gpu_cap=True)])["value"], "No limite de energia")
        self.assertEqual(L.gpu_verdict([{"gpu_use": 3}])["status"], "unknown")

    def test_veredito(self):
        base = {"peak": 80, "limit": 100, "hot": False}
        self.assertEqual(L.verdict(base, 3500, 2600)["status"], "ok")
        self.assertEqual(L.verdict(dict(base, peak=97), 3500, 2600)["value"], "Limitado por calor")
        self.assertEqual(L.verdict(dict(base, limit=70), 3500, 2600)["status"], "adjust")
        self.assertEqual(L.verdict(base, 2000, 2600)["value"], "Abaixo do clock base")
        self.assertEqual(L.verdict(dict(base, limit=None), None, 2600)["status"], "unknown")


if __name__ == "__main__":
    unittest.main()
