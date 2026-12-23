"""Instalação em Arquivos de Programas, tarefa do login e mudança de quem instalou pelo jeito antigo."""
import os
import subprocess
import tempfile
import types
import unittest
from unittest import mock

import betaswap
import installer
import pacote
import updater
from tests.fakes import Reg, Tasks

HKCU, HKLM = Reg.HKEY_CURRENT_USER, Reg.HKEY_LOCAL_MACHINE
APPROVED = r"Software\Microsoft\Windows\CurrentVersion\Explorer\StartupApproved\Run"


real_user = installer._session_user        # só lê quem está usando o PC


def run(cmd):
    return subprocess.run(cmd, capture_output=True, text=True, timeout=60, stdin=subprocess.DEVNULL, creationflags=0x08000000)


class Base(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)      # o antivírus segura um .exe novo por um instante
        self.addCleanup(tmp.cleanup)
        self.dir = tmp.name
        self.reg, self.tasks, self.links, self.repointed, self.opened, self.told = Reg(), Tasks(), [], [], [], []
        j = lambda *a: os.path.join(self.dir, *a)
        self.loose = j("Downloads", "WebDark.exe")
        for d in ("Downloads", "novo", "menu", "menu-antigo", "mesa"):
            os.makedirs(j(d))
        self.mei = j("mei")                        # o .exe único descompactado
        os.makedirs(j("mei", "instalado"))
        for path, data in ((self.loose, b"unico"), (j("mei", "instalado", "WebDark.exe"), b"novo"), (j("mei", "x.dll"), b"dll")):
            with open(path, "wb") as f:
                f.write(data)
        self.patch(installer, winreg=self.reg, _schtasks=self.tasks, _shortcut=lambda lnk, target: self.links.append((lnk, target)),
                   _repoint=lambda: self.repointed.append(1), _tell=lambda text, error=False: self.told.append(text),
                   _session_user=lambda: "S-1-5-21-1", INSTALL_DIR=j("pf", "WebDark"), EXE=j("pf", "WebDark", "WebDark.exe"),
                   OLD_DIR=j("local", "WebDark"), OLD_EXE=j("local", "WebDark", "WebDark.exe"),
                   START_LNK=j("menu", "x.lnk"), OLD_START_LNK=j("menu-antigo", "x.lnk"))
        fake = types.SimpleNamespace(Popen=lambda cmd, **k: self.opened.append(cmd), DEVNULL=subprocess.DEVNULL,
                                     SubprocessError=subprocess.SubprocessError)
        self.patch(installer, subprocess=fake)
        self.patch(updater, subprocess=fake)
        self.patch(installer.sys, executable=self.loose, _MEIPASS=self.mei)
        self.patch(installer.time, sleep=lambda s: None)

    def patch(self, target, **names):
        for name, new in names.items():
            p = mock.patch.object(target, name, new, create=name == "_MEIPASS")
            p.start()
            self.addCleanup(p.stop)

    def old_install(self, version="1.4.9", refused=False):
        os.makedirs(installer.OLD_DIR)
        for path in (installer.OLD_EXE, installer.OLD_START_LNK):
            with open(path, "wb") as f:
                f.write(b"antigo")
        self.reg.keys[(HKCU, installer.UNINST_KEY)] = {"DisplayVersion": version}
        self.reg.keys[(HKCU, installer.RUN_KEY)] = {installer.RUN_NAME: f'"{installer.OLD_EXE}" --autostart', "Outro": "x"}
        if refused:
            self.reg.keys[(HKCU, APPROVED)] = {installer.RUN_NAME: b"\x03" + b"\0" * 11}


class Pasta(unittest.TestCase):
    def test_programa_fica_onde_so_administrador_escreve(self):
        self.assertEqual(os.path.normcase(installer.INSTALL_DIR), os.path.normcase(r"C:\Program Files\WebDark"))

    def test_variavel_de_ambiente_nao_muda_a_pasta(self):
        """Qualquer programa pode mudar as variáveis do usuário; a pasta vem do registro da máquina."""
        code = "import installer; print(installer.INSTALL_DIR)"
        root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        r = subprocess.run([installer.sys.executable, "-c", code], cwd=root, capture_output=True, text=True, timeout=60,
                           env={**os.environ, "ProgramFiles": r"C:\Falso", "ProgramW6432": r"C:\Falso"}, creationflags=0x08000000)
        self.assertEqual(r.stdout.strip(), installer.INSTALL_DIR)


class Instalar(Base):
    def test_instala_do_zero(self):
        self.assertTrue(installer.install())
        with open(installer.EXE, "rb") as f:
            self.assertEqual(f.read(), b"novo")
        self.assertEqual(sorted(os.listdir(installer.INSTALL_DIR)), ["WebDark.exe", pacote.FOLDER])
        self.assertEqual(self.reg.get(HKLM, installer.UNINST_KEY, "DisplayVersion"), installer.VERSION)
        self.assertEqual([t for _, t in self.links], [installer.EXE] * 2)        # menu Iniciar e Área de Trabalho
        self.assertTrue(installer.autostart_on())

    def test_atualizar_nao_devolve_o_atalho_da_mesa_que_a_pessoa_apagou(self):
        installer.install()
        self.links.clear()
        installer.install()
        self.assertEqual([lnk for lnk, _ in self.links], [installer.START_LNK])

    def test_espera_o_programa_antigo_soltar_o_arquivo(self):
        real, calls = os.replace, []

        def busy(a, b):
            calls.append(1)
            if len(calls) < 4:
                raise PermissionError("em uso")
            real(a, b)
        self.patch(installer.os, replace=busy)
        self.assertTrue(installer.install())
        self.assertEqual(self.told, [])

    def test_arquivo_preso_avisa_e_nao_mexe_no_resto(self):
        self.old_install()
        self.patch(installer.os, replace=mock.Mock(side_effect=PermissionError("em uso")))
        self.assertFalse(installer.install())
        self.assertEqual(len(self.told), 1)
        self.assertEqual(os.listdir(installer.INSTALL_DIR), [])
        self.assertTrue(os.path.exists(installer.OLD_EXE))
        self.assertIn((HKCU, installer.UNINST_KEY), self.reg.keys)


class Mudanca(Base):
    """Quem já tinha o WebDark em %LOCALAPPDATA%: abre como administrador e a pasta muda sozinha."""

    def migrate(self, autostart=False, **k):
        self.old_install(**k)
        installer.sys.executable = installer.OLD_EXE
        return installer.migrate(autostart)

    def test_muda_de_pasta_e_limpa_o_jeito_antigo(self):
        self.assertTrue(self.migrate())
        self.assertTrue(os.path.exists(installer.EXE))
        self.assertFalse(os.path.exists(installer.OLD_EXE))
        self.assertFalse(os.path.exists(installer.OLD_START_LNK))
        self.assertNotIn((HKCU, installer.UNINST_KEY), self.reg.keys)
        self.assertEqual(self.reg.keys[(HKCU, installer.RUN_KEY)], {"Outro": "x"})
        self.assertEqual(self.repointed, [1])
        self.assertEqual([lnk for lnk, _ in self.links], [installer.START_LNK])
        self.assertTrue(installer.autostart_on())
        self.assertEqual(self.opened, [[installer.EXE, "--elevated"]])

    def test_mudanca_escondida_volta_escondida(self):
        self.migrate(autostart=True)
        self.assertEqual(self.opened, [[installer.EXE, installer.AUTOSTART_ARG]])

    def test_quem_desligou_no_gerenciador_de_tarefas_continua_desligado(self):
        self.assertTrue(self.migrate(refused=True))
        self.assertFalse(installer.autostart_on())
        self.patch(installer, _is_admin=lambda: True)
        installer.ensure_autostart()
        self.assertFalse(installer.autostart_on())

    def test_exe_antigo_ainda_aberto_sai_na_proxima(self):
        real = os.remove

        def busy(path):
            if path == installer.OLD_EXE:
                raise PermissionError("em uso")
            real(path)
        with mock.patch("os.remove", busy):
            self.assertTrue(self.migrate())
        self.assertTrue(os.path.exists(installer.OLD_EXE))
        installer.clean_old_dir()
        self.assertFalse(os.path.exists(installer.OLD_EXE))

    def test_arquivo_de_outro_na_pasta_antiga_fica(self):
        self.old_install()
        other = os.path.join(installer.OLD_DIR, "meu.txt")
        open(other, "w").close()
        installer.clean_old_dir()
        self.assertTrue(os.path.exists(other))

    def test_falha_deixa_tudo_como_estava(self):
        self.patch(installer, register=mock.Mock(side_effect=OSError("negado")))
        self.assertFalse(self.migrate())
        self.assertTrue(os.path.exists(installer.OLD_EXE))
        self.assertIn(installer.RUN_NAME, self.reg.keys[(HKCU, installer.RUN_KEY)])
        self.assertEqual((self.opened, self.told), ([], []))

    def test_copia_antiga_nao_troca_uma_instalada_mais_nova(self):
        installer.install()
        self.reg.keys[(HKLM, installer.UNINST_KEY)]["DisplayVersion"] = "99.0"
        self.assertTrue(self.migrate())
        with open(installer.EXE, "rb") as f:
            self.assertEqual(f.read(), b"novo")
        self.assertEqual(self.opened, [[installer.EXE, "--elevated"]])


class Tarefa(Base):
    def setUp(self):
        super().setUp()
        os.makedirs(installer.INSTALL_DIR)
        self.patch(installer, _is_admin=lambda: True)

    def test_refaz_se_sumiu_ou_aponta_para_outro_lugar(self):
        installer.ensure_autostart()
        self.assertTrue(installer.autostart_on())
        name = installer.TASK
        self.tasks.xml[name] = self.tasks.xml[name].replace(installer.EXE, r"C:\outro\WebDark.exe")
        self.assertFalse(installer.autostart_on())
        installer.ensure_autostart()
        self.assertTrue(installer.autostart_on())

    def test_sem_administrador_nao_tenta(self):
        self.patch(installer, _is_admin=lambda: False)
        installer.ensure_autostart()
        self.assertEqual(self.tasks.xml, {})

    def test_o_xml_nao_fica_em_pasta_aberta(self):
        """Quem trocasse o XML antes do agendador ler ganharia administrador."""
        seen = []
        self.patch(installer, _schtasks=lambda *a: (seen.append(a[a.index("/xml") + 1]) if "/xml" in a[1:-1] or "/create" in a else None, (0, ""))[1])
        installer.autostart_set(True)
        self.assertEqual(os.path.dirname(seen[0]), installer.INSTALL_DIR)
        self.assertEqual(os.listdir(installer.INSTALL_DIR), [])

    def test_o_agendador_do_windows_aceita_a_tarefa(self):
        """Só lê o XML num rascunho (NewTask), sem registrar nada."""
        path = os.path.join(self.dir, "t.xml")
        for enabled in (True, False):
            with open(path, "w", encoding="utf-16") as f:
                f.write(installer._task_xml(real_user(), enabled))
            script = (f"$x=[IO.File]::ReadAllText('{path}'); $s=New-Object -ComObject Schedule.Service; $s.Connect(); $t=$s.NewTask(0);"
                      "$t.XmlText=$x; $c=$t.Settings; $a=$t.Actions.Item(1);"
                      "\"$($t.Principal.RunLevel)|$($t.Principal.LogonType)|$($c.Enabled)|$($c.DisallowStartIfOnBatteries)|$($c.StopIfGoingOnBatteries)"
                      "|$($c.ExecutionTimeLimit)|$($c.Priority)|$($a.Path)|$($a.Arguments)|$($t.Triggers.Item(1).Type)\"")
            r = run(["powershell", "-NoProfile", "-Command", script])
            self.assertEqual(r.stdout.strip(), f"1|3|{enabled}|False|False|PT0S|5|{installer.EXE}|{installer.AUTOSTART_ARG}|9", r.stderr)


class Oferta(Base):
    def setUp(self):
        super().setUp()
        self.elevated = []
        self.patch(installer, _is_admin=lambda: False, _ask=lambda text: True, _elevate=lambda arg: self.elevated.append(arg) or True)
        self.patch(installer, _save_prefs=lambda prefs: None)

    def test_instalar_pede_administrador(self):
        self.assertTrue(installer.offer({}))
        self.assertEqual(self.elevated, ["--install"])
        self.assertFalse(os.path.exists(installer.EXE))

    def test_ja_instalado_do_jeito_antigo_abre_o_instalado(self):
        self.old_install(version="99.0")
        self.assertTrue(installer.offer({}))
        self.assertEqual(self.opened, [[installer.OLD_EXE]])

    def test_recusou_uma_vez_nao_pergunta_de_novo(self):
        self.assertFalse(installer.offer({"install_asked": True}))
        self.assertEqual(self.elevated, [])


class Desinstalar(Base):
    def test_tira_tudo_do_jeito_novo_e_do_antigo(self):
        installer.install()
        self.old_install()
        self.opened.clear()
        self.patch(installer, _ask=lambda text: True, _take_over=lambda: True, _is_admin=lambda: True)
        installer.uninstall()
        self.assertEqual(self.tasks.xml, {})
        self.assertNotIn((HKLM, installer.UNINST_KEY), self.reg.keys)
        self.assertNotIn((HKCU, installer.UNINST_KEY), self.reg.keys)
        self.assertEqual(self.reg.keys[(HKCU, installer.RUN_KEY)], {"Outro": "x"})
        self.assertFalse(os.path.exists(installer.OLD_EXE))
        (cmd,) = self.opened                       # a pasta sai depois que o programa fechar, sem script em pasta aberta
        self.assertIn(installer.INSTALL_DIR, cmd)
        self.assertNotIn(".bat", cmd)

    def test_sem_administrador_pede_antes_e_nao_diz_que_removeu(self):
        installer.install()
        asked = []
        self.patch(installer, _is_admin=lambda: False, _ask=lambda text: True, _take_over=lambda: True,
                   _elevate=lambda arg: asked.append(arg) or False)
        installer.uninstall()
        self.assertEqual(asked, ["--uninstall"])
        self.assertTrue(os.path.exists(installer.EXE))
        self.assertIn((HKLM, installer.UNINST_KEY), self.reg.keys)
        self.assertEqual(len(self.told), 1)
        self.assertNotIn("desinstalado", self.told[0])

    def test_copia_antiga_sai_sem_administrador(self):
        self.old_install()
        installer.sys.executable = installer.OLD_EXE
        self.patch(installer, _is_admin=lambda: False, _ask=lambda text: True, _take_over=lambda: True)
        installer.uninstall()
        self.assertNotIn((HKCU, installer.UNINST_KEY), self.reg.keys)
        (cmd,) = self.opened                       # ela mesma está aberta: a pasta sai depois
        self.assertIn(installer.OLD_DIR, cmd)

    def test_o_comando_apaga_a_pasta_de_verdade(self):
        folder = os.path.join(self.dir, "pasta com espaço")
        os.makedirs(os.path.join(folder, "sub"))
        r = run(installer._rmdir_later(folder))
        self.assertFalse(os.path.exists(folder), r.stdout + r.stderr)


class Atalhos(unittest.TestCase):
    def test_atalho_fixado_passa_a_abrir_o_novo(self):
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as d:
            old, new, other = (os.path.join(d, n) for n in ("velho.exe", "novo.exe", "outro.exe"))
            for p in (old, new, other):
                open(p, "wb").close()
            a, b = os.path.join(d, "WebDark Otimizador.lnk"), os.path.join(d, "Outro.lnk")
            installer._shortcut(a, old)
            installer._shortcut(b, other)
            with mock.patch.multiple(installer, OLD_EXE=old, EXE=new, INSTALL_DIR=d, _pin_dirs=lambda: [d, os.path.join(d, "nao-existe")]):
                installer._repoint()
            read = (f"$s=New-Object -ComObject WScript.Shell; $s.CreateShortcut('{a}').TargetPath; $s.CreateShortcut('{b}').TargetPath")
            out = run(["powershell", "-NoProfile", "-Command", read]).stdout.split("\n")
            names = [os.path.basename(x.strip()) for x in out if x.strip()]
            self.assertEqual(names, ["novo.exe", "outro.exe"])


class BetaDevolve(Base):
    def test_normal_volta_pela_tarefa_ja_como_administrador(self):
        installer.install()
        started = []
        self.patch(betaswap, normal_exe=installer.EXE, _held=None, _memo=lambda: os.path.join(self.dir, "nada"))
        betaswap.hand_back(started.append)
        self.assertEqual((self.tasks.ran, started), ([installer.TASK], []))

    def test_normal_solto_volta_como_antes(self):
        started = []
        self.patch(betaswap, normal_exe=self.loose, _held=None, _memo=lambda: os.path.join(self.dir, "nada"))
        betaswap.hand_back(started.append)
        self.assertEqual(started, [[self.loose, installer.AUTOSTART_ARG]])


class Atualizador(Base):
    def test_script_da_troca_fica_na_pasta_do_programa(self):
        """Na pasta temporária qualquer programa trocaria o script, que roda como administrador."""
        folder = os.path.join(self.dir, "baixado")
        os.makedirs(folder)
        new = os.path.join(folder, "WebDark.exe")
        with open(new, "wb") as f:
            f.write(b"x")
        self.patch(updater, valid_exe=lambda p: True)
        updater.apply(new, sha256=updater._sha256(new))
        (cmd,) = self.opened
        self.assertEqual(os.path.dirname(cmd[-1]), os.path.dirname(self.loose))
        self.assertTrue(os.path.exists(cmd[-1]))


if __name__ == "__main__":
    unittest.main()
