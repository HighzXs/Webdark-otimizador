"""Travas entre testes: nada mexe em ajuste nem começa outro teste enquanto um mede."""
import threading
import unittest
from types import SimpleNamespace
from unittest import mock

import bench
import score
import webapi


def api(bench_on=False, famous_on=False, score_on=False):
    a = webapi.Api.__new__(webapi.Api)
    a._bench, a._famous, a._score = (SimpleNamespace(running=x) for x in (bench_on, famous_on, score_on))
    a._opt_running = False
    return a


class Guards(unittest.TestCase):
    def test_nothing_changes_during_a_test(self):
        for a in (api(bench_on=True), api(famous_on=True), api(score_on=True)):
            self.assertTrue(a.undo_all()["busy"])
            self.assertIn("Espere", a.famous_revert()["msg"])

    def test_score_is_saved_without_the_screen(self):
        saved = []
        r = score.Runner(lambda: None)
        with mock.patch.object(bench, "measure", return_value={"speed": 1}), mock.patch.object(score, "memory_speed", return_value=2), \
                mock.patch.object(score, "disk_speed", return_value=3), mock.patch.object(score.gpu3d, "run", return_value={}), \
                mock.patch.object(score, "save_run", lambda parts, renderer="": saved.append(parts)):
            r._main()
            r._cancel = threading.Event()
            r._cancel.set()
            r._main()
        self.assertEqual(saved, [{"cpu": 1, "mem": 2, "disk": 3}])

    def test_bench_task_runs_on_battery(self):
        xml = bench.task_xml("PC\\a&b", "C:\\x.exe", "--bench")
        self.assertIn("<DisallowStartIfOnBatteries>false", xml)
        self.assertIn("a&amp;b", xml)


if __name__ == "__main__":
    unittest.main()
