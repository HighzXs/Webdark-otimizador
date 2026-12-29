import unittest

import limite


class Describe(unittest.TestCase):
    def test_situacoes(self):
        d = lambda now, count=0: limite.describe({"now": now, "count": count, "last": "20/12"})
        self.assertEqual(d(70)["value"], "Limitado agora: 70%")
        self.assertEqual(d(100, 2)["status"], "adjust")
        self.assertIn("2 vezes", d(100, 2)["desc"])
        self.assertEqual(d(None)["status"], "unknown")
        self.assertEqual(d(100)["status"], "ok")


if __name__ == "__main__":
    unittest.main()
