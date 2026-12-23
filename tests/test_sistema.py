"""Fechar programas (system.close_group), lixeira antiga e ponto de restauração (backend)."""
import ctypes
import os
import struct
import subprocess
import tempfile
import time
import unittest
from unittest import mock

import psutil

import backend as bk
import system
from tests.fakes import Reg

DAY = 86400


class Proc:
    """Um processo de mentira. `polite`: sai quando pedem; `locked`: o Windows não deixa mexer."""

    def __init__(self, world, pid, name="app.exe", polite=False, locked=False):
        self.world, self.pid, self._name, self.polite, self.locked = world, pid, name, polite, locked
        self.alive, self.killed = True, False

    def name(self):
        return self._name

    def is_running(self):
        return self.alive

    def terminate(self):
        if self.locked:
            raise psutil.AccessDenied(self.pid)
        self.alive, self.killed = False, True

    kill = terminate


class Fechar(unittest.TestCase):
    def setUp(self):
        self.procs, self.visible, self.asked = {}, set(), []
        for p in (mock.patch.object(system.psutil, "Process", self.find),
                  mock.patch.object(system.psutil, "wait_procs", lambda ps, timeout: ([p for p in ps if not p.alive], [p for p in ps if p.alive])),
                  mock.patch("usage._visible_pids", lambda: {p for p in self.visible if self.procs[p].alive}),
                  mock.patch("gamequiet._post_close", self.post)):
            p.start()
            self.addCleanup(p.stop)

    def find(self, pid):
        if pid not in self.procs:
            raise psutil.NoSuchProcess(pid)
        return self.procs[pid]

    def post(self, pids):
        self.asked.append(set(pids))
        for pid in pids:
            if self.procs[pid].polite:
                self.procs[pid].alive = False

    def add(self, pid, visible=False, **kw):
        self.procs[pid] = Proc(self, pid, **kw)
        if visible:
            self.visible.add(pid)

    def close(self, **kw):
        return system.close_group(system.ProcGroup("app.exe", pids=list(self.procs)), **kw)

    def test_pede_antes_de_encerrar(self):
        self.add(1, visible=True, polite=True)
        self.add(2)
        self.assertEqual(self.close(), (2, []))
        self.assertEqual(self.asked, [{1}])
        self.assertFalse(self.procs[1].killed)          # saiu sozinho, com tempo de salvar
        self.assertTrue(self.procs[2].killed)           # o escondido não tem janela para perguntar

    def test_janela_que_continua_aberta_nao_e_encerrada(self):
        """Pode ser a pergunta "quer salvar?"."""
        self.add(1, visible=True)
        self.add(2)
        closed, errors = self.close()
        self.assertEqual(closed, 0)
        self.assertIn("salvar", errors[0])
        self.assertTrue(self.procs[1].alive and self.procs[2].alive)

    def test_forcar_encerra(self):
        self.add(1, visible=True)
        self.assertEqual(self.close(force=True), (1, []))
        self.assertEqual(self.asked, [])

    def test_conta_so_os_que_fecharam(self):
        """Antes cada "sem permissão" tirava um dos que fecharam."""
        self.add(1)
        self.add(2, locked=True)
        self.add(3)
        closed, errors = self.close()
        self.assertEqual((closed, len(errors)), (2, 1))
        self.assertIn("PID 2", errors[0])

    def test_numero_reaproveitado_por_outro_programa_nao_fecha(self):
        self.add(1, name="outro.exe")
        self.assertEqual(self.close(), (0, []))
        self.assertTrue(self.procs[1].alive)


class Lixeira(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(tmp.cleanup)
        self.bin = tmp.name
        p = mock.patch.object(bk, "_bins", lambda: [self.bin])
        p.start()
        self.addCleanup(p.stop)

    def put(self, name, days, size=100, folder=False, header=2):
        real = os.path.join(self.bin, "$R" + name)
        if folder:
            os.makedirs(real)
            real = os.path.join(real, "dentro.txt")
        with open(real, "wb") as f:
            f.write(b"x" * size)
        when = int((time.time() - days * DAY + 11644473600) * 10_000_000)
        with open(os.path.join(self.bin, "$I" + name), "wb") as f:
            f.write(struct.pack("<qqq", header, size, when) + b"\0" * 8)

    def cleaner(self):
        return next(c for c in bk.make_cleaners(old_bin=True) if c.key == "recycle")

    def test_apaga_so_o_que_passou_de_30_dias(self):
        self.put("VELHO.txt", 31)
        self.put("PASTA", 90, folder=True)
        self.put("NOVO.txt", 29)
        self.assertEqual(bk.run_cleaner(self.cleaner()), 200)
        self.assertEqual(sorted(os.listdir(self.bin)), ["$INOVO.txt", "$RNOVO.txt"])

    def test_mede_so_os_antigos(self):
        self.put("VELHO.txt", 31, size=70)
        self.put("NOVO.txt", 1, size=5000)
        self.assertEqual(bk.measure(self.cleaner()), 70)

    def test_registro_estranho_fica(self):
        """Sem saber a data, não apaga."""
        self.put("A.txt", 400, header=9)
        with open(os.path.join(self.bin, "$IB.txt"), "wb") as f:
            f.write(b"curto")
        with open(os.path.join(self.bin, "$RB.txt"), "wb") as f:
            f.write(b"x")
        self.put("FUTURO.txt", -5)
        bk.run_cleaner(self.cleaner())
        self.assertEqual(len(os.listdir(self.bin)), 6)

    def test_nunca_esvazia_a_lixeira_inteira(self):
        self.put("NOVO.txt", 1)
        with mock.patch.object(bk.ctypes, "windll") as w:
            bk.run_cleaner(self.cleaner())
        w.shell32.SHEmptyRecycleBinW.assert_not_called()

    def test_o_que_esta_preso_continua_recuperavel(self):
        self.put("PRESO.txt", 60)
        with open(os.path.join(self.bin, "$RPRESO.txt"), "rb"):
            bk.run_cleaner(self.cleaner())
        self.assertEqual(sorted(os.listdir(self.bin)), ["$IPRESO.txt", "$RPRESO.txt"])

    def test_tamanho_da_lixeira_inteira(self):
        """A estrutura do Windows de 64 bits tem 24 bytes; com 20 a leitura falhava e a tela mostrava sempre 0 B."""
        def query(root, ref):
            info = ref._obj
            if ctypes.sizeof(info) != 24 or info.cbSize != 24:
                return 0x80070057
            info.i64Size = 1234
            return 0
        with mock.patch.object(bk.ctypes, "windll") as w:
            w.shell32.SHQueryRecycleBinW = query
            self.assertEqual(bk.recycle_size(), 1234)

    def test_tela_limpeza_continua_com_a_lixeira_inteira(self):
        self.assertEqual(next(c for c in bk.make_cleaners() if c.key == "recycle").special, "recycle")


class PontoDeRestauracao(unittest.TestCase):
    NAME = "SystemRestorePointCreationFrequency"

    def setUp(self):
        self.reg = Reg()
        self.reg.CreateKey(self.reg.HKEY_LOCAL_MACHINE, bk._RESTORE_KEY)
        self.during = []
        p = mock.patch.object(bk, "winreg", self.reg)
        p.start()
        self.addCleanup(p.stop)

    def value(self):
        return self.reg.get("HKLM", bk._RESTORE_KEY, self.NAME)

    def make(self, result):
        def ps(script, timeout):
            self.during.append(self.value())
            if isinstance(result, Exception):
                raise result
            return result
        with mock.patch.object(bk, "ps", ps):
            return bk.create_restore_point("teste")

    def test_demorou_demais_responde_que_nao_deu(self):
        ok, msg = self.make(subprocess.TimeoutExpired("powershell", 240))
        self.assertFalse(ok)
        self.assertIn("demorou", msg)

    def test_devolve_o_limite_mesmo_se_demorar_demais(self):
        self.reg.keys[("HKLM", bk._RESTORE_KEY)][self.NAME] = 1440
        self.make(subprocess.TimeoutExpired("powershell", 240))
        self.assertEqual((self.during, self.value()), ([0], 1440))

    def test_sem_limite_antes_continua_sem(self):
        self.assertTrue(self.make("OK\r\n")[0])
        self.assertEqual((self.during, self.value()), ([0], None))


if __name__ == "__main__":
    unittest.main()
