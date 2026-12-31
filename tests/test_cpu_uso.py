"""Duas telas pedindo o uso da CPU em seguida não podem receber 0%."""
import unittest
from unittest import mock

import webapi


class CpuUso(unittest.TestCase):
    def test_leitura_seguida_repete_a_anterior(self):
        api = webapi.Api.__new__(webapi.Api)
        api._cpu_at, api._cpu_last = 0.0, 0.0
        with mock.patch.object(webapi.psutil, "cpu_percent", side_effect=[18.9, 0.0]):
            self.assertEqual(api._cpu_now(), 18.9)
            self.assertEqual(api._cpu_now(), 18.9)


if __name__ == "__main__":
    unittest.main()
