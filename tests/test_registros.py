"""O que o WebDark precisa desfazer: Modo game, congelados e valores antigos, também os que a outra edição deixou."""
import json
import os
import tempfile
import unittest
from unittest import mock

import betaswap
import gamemode
import gamequiet
import mem
import paths
import registros
import svcopt
import tweakstore

KPM = {"id": "auto:kpm.exe", "label": "Kaspersky Password Manager", "path": r"C:\k\kpm.exe", "aumid": "", "exes": ["kpm.exe"],
       "args": [], "auto": True}
TEAMS = {"id": "teams", "label": "Teams", "path": r"C:\t\teams.exe", "aumid": "", "exes": ["teams.exe"]}


class Ops:
    def __init__(self):
        self.opened, self.started = [], []

    def procs(self):
        return []

    def launch(self, entry):
        self.opened.append(entry["label"])
        return True

    def start_service(self, name):
        self.started.append(name)
        return True

    def resume(self, pid, ct):
        pass


class Base(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(tmp.cleanup)
        self.dir = tmp.name
        self.running = False
        for p in (mock.patch.object(paths, "appdata", lambda: self.dir), mock.patch.object(paths, "FOLDER", paths.NORMAL),
                  mock.patch.object(betaswap, "other_running", lambda: self.running)):
            p.start()
            self.addCleanup(p.stop)

    def file(self, name, beta=False):
        return os.path.join(self.dir, paths.BETA if beta else paths.NORMAL, name)

    def write(self, name, data, beta=False):
        path = self.file(name, beta)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8") as f:
            json.dump(data, f)

    def read(self, name, beta=False):
        try:
            with open(self.file(name, beta), encoding="utf-8") as f:
                return json.load(f)
        except FileNotFoundError:
            return None


class ModoGame(Base):
    def game(self, reopen="ask"):
        """O controlador sem as threads."""
        g = gamemode.GameMode.__new__(gamemode.GameMode)
        self.ops = Ops()
        g._prefs = lambda: {"gamemode": {"reopen": reopen}}
        g._lock, g._stop, g._wake = gamemode.threading.RLock(), gamemode.threading.Event(), gamemode.threading.Event()
        g._recs, g._power, g._game, g._owe, g._lean, g._qkey = {}, None, None, None, None, None
        g._calm = mock.Mock(held={})
        g._wifi_off, g._power_off = (lambda: None), (lambda: None)
        g._quiet = gamequiet.Quiet(g._locked_write, self.ops)
        return g

    def quit_with(self, reopen, game=None):
        g = self.game(reopen)
        g._quiet.closed, g._game = [dict(KPM), dict(TEAMS)], game
        g.shutdown()
        return sorted(self.ops.opened), [a["id"] for a in g._quiet.closed]

    def test_fechar_o_webdark_reabre_os_automaticos(self):
        self.assertEqual(self.quit_with("ask"), (["Kaspersky Password Manager"], ["teams"]))

    def test_fechar_com_reabrir_sempre_reabre_todos(self):
        self.assertEqual(self.quit_with("always"), (["Kaspersky Password Manager", "Teams"], []))

    def test_com_o_jogo_aberto_nao_reabre_mas_guarda(self):
        self.assertEqual(self.quit_with("ask", game={"pid": 1}), ([], ["auto:kpm.exe", "teams"]))
        self.assertEqual(len(self.read("gamemode.json")["quiet"]["closed"]), 2)

    def recover(self, g):
        g._recover()
        for t in gamemode.threading.enumerate():
            if t.name == "gamemode-volta":
                t.join(5)

    def test_na_abertura_os_automaticos_voltam_mesmo_sem_reabrir_os_outros(self):
        for pref, left in (("ask", ["teams"]), ("never", [])):
            self.write("gamemode.json", {"version": 1, "procs": {}, "quiet": {"svc": [], "susp": {}, "closed": [KPM, TEAMS]}})
            g = self.game(pref)
            self.recover(g)
            self.assertEqual((self.ops.opened, [a["id"] for a in g._quiet.closed]), (["Kaspersky Password Manager"], left), pref)

    def test_desfaz_o_que_a_outra_edicao_deixou(self):
        self.write("gamemode.json", {"version": 1, "procs": {}, "quiet": {"svc": ["bits"], "susp": {}, "closed": [TEAMS]}})
        self.write("gamemode.json", {"version": 1, "procs": {}, "quiet": {"svc": ["WSearch"], "susp": {}, "closed": [KPM]}}, beta=True)
        g = self.game()
        self.recover(g)
        self.assertEqual((sorted(self.ops.started), self.ops.opened), (["WSearch", "bits"], ["Kaspersky Password Manager"]))
        self.assertIsNone(self.read("gamemode.json", beta=True))
        self.assertEqual([a["id"] for a in self.read("gamemode.json")["quiet"]["closed"]], ["teams"])

    def test_com_a_outra_edicao_aberta_nao_mexe_no_dela(self):
        self.running = True
        self.write("gamemode.json", {"version": 1, "procs": {}, "quiet": {"svc": [], "susp": {}, "closed": [KPM]}}, beta=True)
        g = self.game()
        self.recover(g)
        self.assertEqual(self.ops.opened, [])
        self.assertIsNotNone(self.read("gamemode.json", beta=True))


class Congelados(Base):
    def test_descongela_o_que_a_outra_edicao_deixou(self):
        self.write("frozen.json", {"discord": {"procs": [[10, 1.0]]}})
        self.write("frozen.json", {"spotify": {"procs": [[20, 2.0]]}}, beta=True)
        back = []
        f = mem.Freezer.__new__(mem.Freezer)
        f._items = {}
        with mock.patch.object(mem.Freezer, "_resume_procs", staticmethod(back.extend)):
            f._resume_leftovers()
        self.assertEqual(back, [[10, 1.0], [20, 2.0]])
        self.assertIsNone(self.read("frozen.json"))
        self.assertIsNone(self.read("frozen.json", beta=True))


class ValoresAntigos(Base):
    def test_as_duas_edicoes_usam_o_mesmo_arquivo(self):
        with mock.patch.object(paths, "FOLDER", paths.BETA):
            tweakstore.set_value("ajuste", 1)
            with svcopt.edit_orig() as d:
                d["Spooler"] = {"start": 2}
        self.assertEqual((self.read("tweak_prev.json"), self.read("services.json")), ({"ajuste": 1}, {"Spooler": {"start": 2}}))

    def test_junta_o_que_a_beta_guardou_antes(self):
        self.write("tweak_prev.json", {"pcie": {"ac": 0}, "t": {"HKCU|a|x": 1}, "removed_apps": [{"name": "x"}]})
        self.write("tweak_prev.json", {"user:access_keys": {"k": [1, "62"]}, "pcie": {"ac": 9}, "t": {"HKCU|a|x": 7, "HKCU|b|x": 2},
                                       "removed_apps": [{"name": "x"}, {"name": "y"}]}, beta=True)
        self.write("services.json", {"Maps": {"start": 2, "delayed": True}}, beta=True)
        registros.juntar()
        # o valor do normal é o mais antigo: vale ele quando os dois têm
        self.assertEqual(self.read("tweak_prev.json"), {"pcie": {"ac": 0}, "t": {"HKCU|a|x": 1, "HKCU|b|x": 2}, "user:access_keys": {"k": [1, "62"]},
                                                        "removed_apps": [{"name": "x"}, {"name": "y"}]})
        self.assertEqual(self.read("services.json"), {"Maps": {"start": 2, "delayed": True}})
        self.assertIsNone(self.read("tweak_prev.json", beta=True))
        registros.juntar()                               # outra vez não muda nada
        self.assertEqual(self.read("services.json"), {"Maps": {"start": 2, "delayed": True}})

    def test_servico_guardado_nos_dois_nao_mistura(self):
        self.write("services.json", {"Maps": {"start": 3}})
        self.write("services.json", {"Maps": {"start": 4, "delayed": True}}, beta=True)
        registros.juntar()
        self.assertEqual(self.read("services.json"), {"Maps": {"start": 3}})

    def test_se_nao_gravar_o_da_beta_fica(self):
        self.write("tweak_prev.json", {"a": 1}, beta=True)
        with mock.patch.object(tweakstore._store, "save", side_effect=OSError):
            registros.juntar()
        self.assertEqual(self.read("tweak_prev.json", beta=True), {"a": 1})


if __name__ == "__main__":
    unittest.main()
