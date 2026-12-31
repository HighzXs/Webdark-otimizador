"""Arquivo de dados estragado não pode impedir o programa de abrir."""
import os
import tempfile
import unittest
from unittest import mock

import backend
import drivers
import thermal


def _write(path, text):
    with open(path, "w", encoding="utf-8") as f:
        f.write(text)


class EstadoRuim(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp()

    def test_settings_json_com_formato_errado(self):
        for text in ("[]", "null", "5", '{"thermal": 5}'):
            _write(os.path.join(self.dir, "settings.json"), text)
            with mock.patch.object(thermal, "app_dir", lambda: self.dir):
                self.assertEqual(thermal.load_config().warn, thermal.Config().warn, text)

    def test_estado_do_clock_incompleto_nao_mexe_no_plano(self):
        guard = thermal.Guard.__new__(thermal.Guard)
        guard._state_file = os.path.join(self.dir, "guard_state.json")
        for text in ('{"min": [5, 5]}', "[1]", '{"min": 1, "max": 2}'):
            _write(guard._state_file, text)
            with mock.patch.object(thermal.cpu, "write_pair") as write:
                self.assertFalse(guard.recover(), text)
                write.assert_not_called()
            self.assertFalse(os.path.exists(guard._state_file))

    def test_historico_com_formato_errado(self):
        path = os.path.join(self.dir, "history.json")
        for text, total in (('{"a": 1}', 0), ('[1, {"bytes": 7}]', 7)):
            _write(path, text)
            with mock.patch.object(backend, "_hist_file", lambda: path):
                self.assertEqual(backend.history_total(), total)

    def test_driver_sem_data(self):
        rows = [{"inf": f"oem{i}.inf", "file": r"C:\x\a.inf", "cls": "Net", "date": d, "version": v}
                for i, d, v in ((1, None, "1.0"), (2, "2024-01-01", "2.0"))]
        self.assertEqual([r["inf"] for r in drivers.old_packages(rows)], ["oem1.inf"])


if __name__ == "__main__":
    unittest.main()
