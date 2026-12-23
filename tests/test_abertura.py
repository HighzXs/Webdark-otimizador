"""Abrir pelo ícone, no login e ao trocar de permissão: quem fica aberto e quando aparece o aviso do Windows."""
import os
import subprocess
import sys
import time
import unittest
from unittest import mock

import abertura
import single

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


class Decisao(unittest.TestCase):
    def run_it(self, argv=(), admin=False, uac=True, running=None, old=False, loose=False, pending=False, beta=False, migrate=True):
        """running: None, "admin" ou "user" (já há um WebDark aberto assim). -> (abre?, o que aconteceu)"""
        log = []

        def take(wait):
            log.append("assume")
            return True
        with mock.patch.multiple(abertura.single, admin_running=lambda: running == "admin", ask_show=lambda: log.append("mostra") or True,
                                 acquire=lambda wait=0: running is None, take=take, announce=lambda admin: log.append(f"anuncia {admin}"),
                                 focus_existing=lambda title: log.append("foca")), \
             mock.patch.multiple(abertura.bk, is_admin=lambda: admin, relaunch_as_admin=lambda: log.append("uac") or uac), \
             mock.patch.multiple(abertura.installer, is_frozen=lambda: True, is_old_copy=lambda: old,
                                 is_installed_copy=lambda: not old and not loose, offer=lambda prefs: log.append("oferece") or False,
                                 migrate=lambda auto: log.append("muda de pasta") or migrate), \
             mock.patch.object(abertura.bench, "pending", lambda: pending), \
             mock.patch.object(abertura.betaswap, "beta_running", lambda: beta), \
             mock.patch.object(abertura.settings, "load", dict), \
             mock.patch.object(abertura.version, "BETA", False):
            return abertura.prepare(["WebDark.exe", *argv], "WebDark"), log

    def test_icone_com_o_app_ja_como_administrador_so_mostra_a_janela(self):
        self.assertEqual(self.run_it(running="admin"), (False, ["mostra"]))

    def test_icone_com_o_app_escondido_sem_administrador_troca_pelo_novo(self):
        self.assertEqual(self.run_it(running="user"), (False, ["uac"]))
        self.assertEqual(self.run_it(["--elevated"], admin=True, running="user"), (True, ["assume", "anuncia True"]))

    def test_recusou_o_aviso_mostra_o_que_ja_esta_aberto(self):
        self.assertEqual(self.run_it(running="user", uac=False), (False, ["uac", "mostra"]))

    def test_recusou_o_aviso_sem_nada_aberto_abre_normal(self):
        self.assertEqual(self.run_it(uac=False), (True, ["uac", "anuncia False"]))

    def test_login_pela_tarefa_nao_pergunta_nada(self):
        self.assertEqual(self.run_it(["--autostart"], admin=True), (True, ["anuncia True"]))

    def test_login_sem_administrador_nao_mostra_aviso(self):
        self.assertEqual(self.run_it(["--autostart"]), (True, ["anuncia False"]))

    def test_login_com_o_app_ja_aberto_sai_calado(self):
        self.assertEqual(self.run_it(["--autostart"], admin=True, running="admin"), (False, []))

    def test_login_com_benchmark_esperando_deixa_para_a_tarefa_dele(self):
        self.assertEqual(self.run_it(["--autostart"], admin=True, pending=True), (False, []))

    def test_copia_antiga_como_administrador_muda_de_pasta(self):
        self.assertEqual(self.run_it(["--elevated"], admin=True, old=True), (False, ["muda de pasta"]))

    def test_copia_antiga_que_nao_conseguiu_mudar_abre_assim_mesmo(self):
        self.assertEqual(self.run_it(["--elevated"], admin=True, old=True, migrate=False), (True, ["muda de pasta", "assume", "anuncia True"]))

    def test_copia_antiga_no_login_nao_mostra_aviso_nem_pergunta(self):
        self.assertEqual(self.run_it(["--autostart"], old=True), (True, ["anuncia False"]))

    def test_mudanca_espera_o_benchmark_terminar(self):
        """A tarefa do benchmark aponta para o .exe antigo."""
        self.assertEqual(self.run_it(["--elevated"], admin=True, old=True, pending=True), (True, ["assume", "anuncia True"]))

    def test_exe_solto_oferece_instalar(self):
        self.assertEqual(self.run_it(loose=True)[1], ["oferece", "uac"])

    def test_beta_aberta_o_normal_nao_abre(self):
        self.assertEqual(self.run_it(["--elevated"], admin=True, beta=True), (False, []))


_CHILD = """
import sys, threading, time
sys.path.insert(0, {root!r})
import single
single._BASE = {base!r}
assert single.acquire()
single.announce({admin})
print("pronto", flush=True)
done = threading.Event()
single.listen(lambda: print("mostrar", flush=True), done.set)
done.wait(30)
time.sleep(0.3)
print("saiu", flush=True)
"""


class DoisProcessos(unittest.TestCase):
    """Com processos de verdade, num nome só dos testes."""

    def setUp(self):
        base = f"Local\\WebDarkTeste.{os.getpid()}.{self._testMethodName}"
        p = mock.patch.object(single, "_BASE", base)
        p.start()
        self.addCleanup(p.stop)
        self.addCleanup(single.release)
        self.base = base

    def child(self, admin):
        p = subprocess.Popen([sys.executable, "-c", _CHILD.format(root=ROOT, base=self.base, admin=admin)],
                             stdout=subprocess.PIPE, text=True, creationflags=0x08000000)
        self.addCleanup(p.stdout.close)
        self.addCleanup(p.wait)
        self.addCleanup(p.kill)
        self.assertEqual(p.stdout.readline().strip(), "pronto")
        return p

    def test_nada_aberto(self):
        self.assertFalse(single.admin_running())
        self.assertFalse(single.ask_show())

    def test_mostrar_chega_no_que_esta_aberto(self):
        p = self.child(True)
        self.assertTrue(single.admin_running())
        self.assertFalse(single.acquire())
        self.assertTrue(single.ask_show())
        self.assertEqual(p.stdout.readline().strip(), "mostrar")

    def test_o_novo_assume_sem_esperar_o_prazo_inteiro(self):
        p = self.child(False)
        self.assertFalse(single.admin_running())
        start = time.time()
        self.assertTrue(single.take(15))
        self.assertLess(time.time() - start, 5)
        self.assertEqual(p.stdout.readline().strip(), "saiu")


if __name__ == "__main__":
    unittest.main()
