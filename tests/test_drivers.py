import unittest

import drivers as D


def pkg(inf, name, date, version):
    return {"inf": inf, "file": "C:/x/" + inf + "/" + name, "cls": "Display", "date": date, "version": version}


class Regras(unittest.TestCase):
    def test_so_os_antigos(self):
        rows = [pkg("oem1.inf", "nv.inf", "2024-01-01", "1.0"), pkg("oem2.inf", "nv.inf", "2025-01-01", "2.0"),
                pkg("oem3.inf", "wifi.inf", "2020-01-01", "1.0"), pkg("usb.inf", "nv.inf", "2019-01-01", "0.1")]
        old = D.old_packages(rows)
        self.assertEqual([r["inf"] for r in old], ["oem1.inf"])
        self.assertEqual(old[0]["newest"], "2.0")

    def test_instalador(self):
        big = 500 * 1024 * 1024
        self.assertTrue(D.is_installer("566.36-notebook-win10-win11-64bit-international-dch-whql.exe", big))
        self.assertTrue(D.is_installer("Realtek_Audio.zip", big))
        for name in ("foto nvidia.jpg", "driver_booster_setup.exe", "setup.exe"):
            self.assertFalse(D.is_installer(name, big), name)
        self.assertFalse(D.is_installer("nvidia.exe", 100))


if __name__ == "__main__":
    unittest.main()
