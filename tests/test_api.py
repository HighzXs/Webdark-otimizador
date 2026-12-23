"""Api: a tela sempre recebe o aviso de fim, e fechar o WebDark desfaz tudo mesmo se um passo falhar."""
import threading
import unittest
from unittest import mock

import webapi


def bare():
    a = webapi.Api.__new__(webapi.Api)
    a.events = []
    a._emit = lambda name, data=None: a.events.append((name, data))
    a._prefs, a._save_prefs = {}, lambda: None
    return a


def run_now(target, daemon=None, **_):
    return mock.Mock(start=target)


class Fim(unittest.TestCase):
    def setUp(self):
        for p in (mock.patch.object(webapi.threading, "Thread", run_now), mock.patch.object(webapi.bugreport, "log", lambda t: None),
                  mock.patch.object(webapi.bk, "is_admin", lambda: True)):
            p.start()
            self.addCleanup(p.stop)

    def last(self, a, name):
        found = [d for n, d in a.events if n == name]
        self.assertEqual(len(found), 1, a.events)
        return found[0]

    def test_otimizar_tudo_avisa_o_fim_mesmo_com_erro(self):
        a = bare()
        a._opt_running = False
        with mock.patch.object(webapi.tweaks, "make_tweaks", side_effect=RuntimeError("x")):
            a.optimize_all()
        d = self.last(a, "opt:done")
        self.assertEqual((d["applied"], d["failed"]), ([], []))
        self.assertIn("erro", d["note"])
        self.assertFalse(a._opt_running)

    def test_remover_apps_avisa_o_fim_com_quantos_sairam(self):
        a = bare()
        a._appx = {1: mock.Mock(full="f")}

        def lines(chosen, admin):
            yield "OK|a"
            raise OSError("x")
        with (mock.patch.object(webapi.tweakstore, "add_to_list"), mock.patch.object(webapi.bk, "create_restore_point", lambda d: (True, "")),
              mock.patch.object(webapi.bk, "remove_appx", lines)):
            a.bloat_remove([1])
        self.assertEqual(self.last(a, "bloat:done"), 1)


class Fechar(unittest.TestCase):
    PARTS = {"_famous": "cancel", "_popup": "close", "_lean": "shutdown", "_gm": "shutdown", "_usage": "stop", "_freezer": "shutdown",
             "_memwatch": "stop", "_travadas": "stop", "_guard": "restore", "_sensor": "stop", "_tray": "stop"}

    def test_um_passo_com_erro_nao_impede_os_outros(self):
        for broken in self.PARTS:
            a = bare()
            done = []
            for part, method in self.PARTS.items():
                m = mock.Mock()
                getattr(m, method).side_effect = RuntimeError("x") if part == broken else (lambda part=part: done.append(part))
                setattr(a, part, m)
            a._upd_path = a._update = a._overlay = None
            a._bg_stop, a._window = threading.Event(), mock.Mock()
            with (mock.patch.object(webapi, "betaswap"), mock.patch.object(webapi.netopt, "netmon_stop"), mock.patch.object(webapi.bugreport, "log") as log,
                  mock.patch.object(webapi.threading, "Timer")):
                a.quit()
            self.assertEqual(done, [p for p in self.PARTS if p != broken])
            self.assertTrue(a._bg_stop.is_set())
            a._window.destroy.assert_called_once()
            log.assert_called_once()


class FecharPrograma(unittest.TestCase):
    def test_segundo_pedido_forca(self):
        a = bare()
        a._procs, a._asked = {"app.exe": webapi.system.ProcGroup("app.exe")}, {}
        forced = []

        def close(g, force=False):
            forced.append(force)
            return (1, []) if force else (0, ["ainda aberto"])
        with mock.patch.object(webapi.system, "close_group", close):
            for _ in range(3):
                a.proc_close("app.exe")
        self.assertEqual(forced, [False, True, False])

    def test_pedido_antigo_nao_forca(self):
        a = bare()
        a._procs, a._asked = {"app.exe": webapi.system.ProcGroup("app.exe")}, {"app.exe": webapi.time.monotonic() - 120}
        with mock.patch.object(webapi.system, "close_group", return_value=(1, [])) as c:
            a.proc_close("app.exe")
        self.assertFalse(c.call_args.kwargs["force"])


if __name__ == "__main__":
    unittest.main()
