"""O WebDark em pasta (pacote.py): instalar a partir do .exe único e atualizar pelo .zip."""
import os
import subprocess
import sys
import tempfile
import unittest
import zipfile
from unittest import mock

import installer
import pacote
import updater

EXE_BYTES = b"MZ" + b"\0" * 58 + (64).to_bytes(4, "little") + b"PE\0\0" + (0x8664).to_bytes(2, "little") + b"\0" * 16 + (2).to_bytes(2, "little")


class Base(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(tmp.cleanup)
        self.home, self.mei, self.down = (os.path.join(tmp.name, n) for n in ("WebDark", "mei", "baixado"))
        for d in (self.home, self.mei, self.down):
            os.makedirs(d)
        self.patch(updater, _MIN_EXE=10)

    def patch(self, target, **names):
        for name, new in names.items():
            p = mock.patch.object(target, name, new, create=True)
            p.start()
            self.addCleanup(p.stop)

    def put(self, root, files):
        for name, data in files.items():
            path = os.path.join(root, name)
            os.makedirs(os.path.dirname(path), exist_ok=True)
            with open(path, "wb") as f:
                f.write(data)

    def tree(self, root):
        out = {}
        for base, _, files in os.walk(root):
            for n in files:
                with open(os.path.join(base, n), "rb") as f:
                    out[os.path.relpath(os.path.join(base, n), root).replace("\\", "/")] = f.read()
        return out

    def zip(self, files):
        path = os.path.join(self.down, "novo")
        with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as z:
            for name, data in files.items():
                z.writestr(name, data)
        return path


class DoExeUnico(Base):
    def test_grava_a_pasta_da_versao_e_devolve_o_exe_pequeno(self):
        self.put(self.mei, {"web/index.html": b"oi", "base.dll": b"dll", pacote.INNER_EXE: b"exe pequeno"})
        self.patch(sys, _MEIPASS=self.mei)
        inner = pacote.install_files(self.home)
        with open(inner, "rb") as f:
            self.assertEqual(f.read(), b"exe pequeno")
        self.assertEqual(self.tree(self.home), {pacote.FOLDER + "/web/index.html": b"oi", pacote.FOLDER + "/base.dll": b"dll"})

    def test_exe_sem_a_versao_em_pasta_nao_instala(self):
        self.put(self.mei, {"base.dll": b"dll"})
        self.patch(sys, _MEIPASS=self.mei)
        with self.assertRaises(OSError):
            pacote.install_files(self.home)
        self.assertEqual(os.listdir(self.home), [])


class PeloZip(Base):
    def test_arquivo_igual_nao_e_regravado(self):
        """Reinstalar a mesma versão com o programa aberto: as DLLs em uso não aceitam escrita."""
        self.put(self.home, {"app-9.0/a.dll": b"igual", "app-9.0/b.txt": b"velho"})
        real = os.replace
        with mock.patch("os.replace", side_effect=lambda a, b: self.fail("regravou") if b.endswith("a.dll") else real(a, b)):
            pacote.unpack(self.zip({"WebDark.exe": EXE_BYTES, "app-9.0/a.dll": b"igual", "app-9.0/b.txt": b"novo"}), self.home, "x.new")
        self.assertEqual(self.tree(self.home), {"x.new": EXE_BYTES, "app-9.0/a.dll": b"igual", "app-9.0/b.txt": b"novo"})

    def test_zip_que_escreve_fora_da_pasta_e_recusado(self):
        for bad in ("../fora.txt", "app-9.0/../../fora.txt", "C:/fora.txt", "/fora.txt", "outra/x.txt", "solto.dll", "app-9.0/x:y"):
            with self.assertRaises(ValueError, msg=bad):
                pacote.unpack(self.zip({"WebDark.exe": EXE_BYTES, "app-9.0/ok.txt": b"x", bad: b"x"}), self.home, "x.new")
            self.assertEqual(self.tree(self.home), {}, bad)

    def test_zip_sem_exe_ou_com_duas_versoes_e_recusado(self):
        for files in ({"app-9.0/a": b"x"}, {"WebDark.exe": EXE_BYTES}, {"WebDark.exe": EXE_BYTES, "app-9.0/a": b"x", "app-8.0/a": b"x"}):
            with self.assertRaises(ValueError):
                pacote.unpack(self.zip(files), self.home, "x.new")


class Limpeza(Base):
    def test_apaga_so_as_versoes_que_nao_estao_em_uso(self):
        self.put(self.home, {"app-1.0/a": b"x", "app-2.0/a": b"x", "outra/a": b"x", "WebDark.exe": b"x"})
        self.patch(sys, frozen=True, executable=os.path.join(self.home, "WebDark.exe"), _MEIPASS=os.path.join(self.home, "app-2.0"))
        pacote.clean(self.home)
        self.assertEqual(sorted(os.listdir(self.home)), ["WebDark.exe", "app-2.0", "outra"])

    def test_sem_estar_em_pasta_nao_apaga_nada(self):
        self.put(self.home, {"app-1.0/a": b"x"})
        self.patch(sys, frozen=True, executable=os.path.join(self.home, "WebDark.exe"), _MEIPASS=self.mei)
        pacote.clean(self.home)
        self.assertEqual(os.listdir(self.home), ["app-1.0"])


class Atualizar(Base):
    def setUp(self):
        super().setUp()
        self.exe = os.path.join(self.home, "WebDark.exe")
        self.put(self.home, {"WebDark.exe": b"velho", "app-1.0/a.txt": b"1"})
        self.patch(sys, frozen=True, executable=self.exe, _MEIPASS=os.path.join(self.home, "app-1.0"))

    def apply(self, files, **k):
        path = self.zip(files)
        updater.apply(path, sha256=updater._sha256(path), restart=False, **k)

    def test_grava_a_versao_nova_e_so_troca_o_exe_no_fim(self):
        started = []
        with mock.patch.object(updater.subprocess, "Popen", lambda cmd, **k: started.append((cmd, k))):
            self.apply({"WebDark.exe": EXE_BYTES, "app-2.0/a.txt": b"2"})
        t = self.tree(self.home)
        bat = t.pop("WebDark.exe.atualizar.bat")
        self.assertEqual(t, {"WebDark.exe": b"velho", "WebDark.exe.new": EXE_BYTES, "app-1.0/a.txt": b"1", "app-2.0/a.txt": b"2"})
        self.assertTrue(bat)
        (cmd, k), = started                                # agora de verdade: o script troca o .exe
        subprocess.run(cmd, timeout=60, stdin=subprocess.DEVNULL, capture_output=True, creationflags=0x08000000)
        self.assertEqual(self.tree(self.home)["WebDark.exe"], EXE_BYTES)
        self.assertNotIn("WebDark.exe.new", self.tree(self.home))

    def test_falha_no_meio_nao_deixa_sobra(self):
        for files in ({"WebDark.exe": b"nao e exe" * 9, "app-2.0/a.txt": b"2"}, {"WebDark.exe": EXE_BYTES, "../x": b"x"}):
            with self.assertRaises(ValueError):
                self.apply(files)
            self.assertEqual(self.tree(self.home), {"WebDark.exe": b"velho", "app-1.0/a.txt": b"1"})

    def test_zip_trocado_depois_do_download_e_recusado(self):
        path = self.zip({"WebDark.exe": EXE_BYTES, "app-2.0/a.txt": b"2"})
        with self.assertRaises(ValueError):
            updater.apply(path, sha256="0" * 64, restart=False)
        self.assertEqual(self.tree(self.home), {"WebDark.exe": b"velho", "app-1.0/a.txt": b"1"})


class Procurar(Base):
    """Qual arquivo do lançamento serve para esta cópia."""

    def check(self, assets):
        data = {"tag_name": "v99", "assets": [{"name": n, "browser_download_url": "https://github.com/" + n, "size": 5,
                                               "digest": "sha256:" + "a" * 64} for n in assets]}
        with mock.patch.object(updater.urllib.request, "urlopen"), mock.patch.object(updater.json, "load", return_value=data):
            return updater.check()

    def folder(self):
        self.patch(sys, frozen=True, executable=os.path.join(self.home, "WebDark.exe"), _MEIPASS=os.path.join(self.home, "app-1.0"))

    def test_instalado_em_pasta_pega_o_zip(self):
        self.folder()
        self.assertTrue(self.check(["WebDark.exe", "WebDark.zip"]).url.endswith("WebDark.zip"))

    def test_exe_unico_pega_o_exe(self):
        self.patch(sys, frozen=True, executable=os.path.join(self.down, "WebDark.exe"), _MEIPASS=self.mei)
        self.assertTrue(self.check(["WebDark.zip", "WebDark.exe"]).url.endswith("WebDark.exe"))

    def test_lancamento_sem_zip_avisa_da_versao_mas_nao_se_troca(self):
        """Sem SHA-256 a tela oferece a página de download (webapi._self_ok)."""
        self.folder()
        up = self.check(["WebDark.exe"])
        self.assertEqual((up.version, up.sha256), ("99", ""))


class Instalador(Base):
    def test_instalar_usa_a_pasta_e_o_exe_pequeno(self):
        self.put(self.mei, {"web/index.html": b"oi", pacote.INNER_EXE: b"exe pequeno"})
        self.patch(sys, _MEIPASS=self.mei)
        self.patch(installer, INSTALL_DIR=self.home, EXE=os.path.join(self.home, "WebDark.exe"), register=lambda desktop: None,
                   autostart_set=lambda *a: True, _was_installed=lambda: True, _task_state=lambda: "on", _leave_old_place=lambda: None)
        self.assertTrue(installer.install())
        self.assertEqual(self.tree(self.home), {"WebDark.exe": b"exe pequeno", pacote.FOLDER + "/web/index.html": b"oi"})


if __name__ == "__main__":
    unittest.main()
