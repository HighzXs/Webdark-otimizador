"""Gravação segura (jsonfile.py) e quem depende dela: tweakstore, svcopt e settings."""
import glob
import json
import os
import tempfile
import threading
import unittest
import winreg
from unittest import mock

import jsonfile
import settings
import svcopt
import system
import tweakstore


class Base(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(tmp.cleanup)
        self.dir = tmp.name
        for name in ("paths.data_dir", "paths.shared_dir"):
            p = mock.patch(name, lambda: self.dir)
            p.start()
            self.addCleanup(p.stop)

    def file(self, name):
        return os.path.join(self.dir, name)

    def write(self, name, text):
        with open(self.file(name), "w", encoding="utf-8") as f:
            f.write(text)

    def read(self, name):
        with open(self.file(name), encoding="utf-8") as f:
            return json.load(f)

    def together(self, *jobs):
        """Roda os trabalhos ao mesmo tempo e devolve os erros que apareceram."""
        errors, gate = [], threading.Barrier(len(jobs))

        def go(job):
            gate.wait()
            try:
                job()
            except Exception as e:
                errors.append(e)
        ts = [threading.Thread(target=go, args=(j,)) for j in jobs]
        for t in ts:
            t.start()
        for t in ts:
            t.join()
        return errors


class Arquivo(Base):
    def setUp(self):
        super().setUp()
        self.store = jsonfile.JsonFile(lambda: self.file("x.json"))

    def test_sem_arquivo_e_vazio(self):
        self.assertEqual(self.store.load(), {})

    def test_falha_no_meio_da_gravacao_deixa_o_arquivo_antigo(self):
        self.store.save({"a": 1})
        with mock.patch("os.replace", side_effect=PermissionError("em uso")), mock.patch("time.sleep"):
            with self.assertRaises(OSError):
                self.store.save({"b": 2})
        self.assertEqual(self.store.load(), {"a": 1})
        self.assertEqual(os.listdir(self.dir), ["x.json"])       # não deixa sobra na pasta

    def test_arquivo_em_uso_por_um_instante_tenta_de_novo(self):
        real, calls = os.replace, []

        def busy(a, b):
            calls.append(1)
            if len(calls) < 3:
                raise PermissionError("em uso")
            real(a, b)
        with mock.patch("os.replace", busy), mock.patch("time.sleep"):
            self.store.save({"a": 1})
        self.assertEqual(self.store.load(), {"a": 1})

    def test_arquivo_estragado_e_guardado_ao_lado(self):
        self.write("x.json", '{"a": 1, "b"')
        with self.store.edit() as d:
            d["c"] = 3
        self.assertEqual(self.store.load(), {"c": 3})
        (saved,) = glob.glob(self.file("x.json.estragado*"))
        with open(saved, encoding="utf-8") as f:
            self.assertEqual(f.read(), '{"a": 1, "b"')

    def test_sem_conseguir_ler_nao_grava_por_cima(self):
        """Arquivo preso por outro programa não é arquivo vazio."""
        self.store.save({"a": 1})
        real = open

        def locked(path, mode="r", *a, **k):
            if str(path).endswith("x.json") and "r" in mode:
                raise PermissionError("em uso")
            return real(path, mode, *a, **k)
        with mock.patch("builtins.open", locked), mock.patch("time.sleep"):
            with self.assertRaises(OSError):
                with self.store.edit() as d:
                    d["b"] = 2
        self.assertEqual(self.store.load(), {"a": 1})

    def test_erro_durante_a_mudanca_nao_grava(self):
        self.store.save({"a": 1})
        with self.assertRaises(KeyError):
            with self.store.edit() as d:
                d["a"] = 2
                raise KeyError("x")
        self.assertEqual(self.store.load(), {"a": 1})


class Desfazer(Base):
    def test_ajustes_ao_mesmo_tempo_nao_se_apagam(self):
        errors = self.together(*[lambda n=n: [tweakstore.set_value(f"{n}-{i}", i) for i in range(15)] for n in "abc"])
        self.assertEqual(errors, [])
        self.assertEqual(len(self.read("tweak_prev.json")), 45)

    def test_sem_guardar_o_original_o_ajuste_nao_segue(self):
        """Mudar o Windows sem ter anotado o valor antigo tiraria o desfazer."""
        with mock.patch("os.replace", side_effect=PermissionError("em uso")), mock.patch("time.sleep"):
            with self.assertRaises(OSError):
                tweakstore.put_once("hpet", {"removed": True})
            with mock.patch("winreg.OpenKey"), mock.patch("winreg.QueryValueEx", return_value=(5, winreg.REG_DWORD)):
                with self.assertRaises(OSError), tweakstore.recording("reg:x"):
                    tweakstore.remember(winreg.HKEY_CURRENT_USER, "Teste", "v", 1)

    def test_marca_depois_do_ajuste_nao_derruba_a_tela(self):
        with mock.patch("os.replace", side_effect=PermissionError("em uso")), mock.patch("time.sleep"):
            tweakstore.set_value("applied:x", True)
            tweakstore.drop("applied:x")

    def test_o_primeiro_original_vale(self):
        tweakstore.put_once("k", 1)
        tweakstore.put_once("k", 2)
        self.assertEqual(tweakstore.get("k"), 1)


class Servicos(Base):
    """apply_tweak com o Windows de mentira: enquanto o PowerShell roda, outra tela mexe no mesmo registro."""

    def tweak(self, key, service):
        return mock.Mock(key=key, on_modes={service: "Disabled"}, off_modes={service: "Manual"}, on_ok=("Disabled",),
                         stop_on=False, start_off=())

    def apply(self, t, on, during=lambda: None, out="OK"):
        def ps(_script, timeout=0):
            during()
            return out
        with mock.patch.object(system.bk, "ps", ps), mock.patch.object(svcopt, "_read", lambda n: (2, True)), \
             mock.patch.object(svcopt, "_sc_config", lambda n, m: (during(), (True, ""))[1]):
            return system.apply_tweak(t, on)

    def test_ligar_dois_ajustes_juntos_guarda_os_dois_originais(self):
        a, b = self.tweak("a", "SvcA"), self.tweak("b", "SvcB")
        self.assertTrue(self.apply(a, True, during=lambda: self.apply(b, True))[0])
        self.assertEqual(self.read("services.json"), {"SvcA": {"start": 2, "delayed": True}, "SvcB": {"start": 2, "delayed": True}})

    def test_desfazer_um_nao_apaga_o_original_de_outro(self):
        a, b = self.tweak("a", "SvcA"), self.tweak("b", "SvcB")
        self.apply(a, True)
        self.assertTrue(self.apply(a, False, during=lambda: self.apply(b, True))[0])
        self.assertEqual(list(self.read("services.json")), ["SvcB"])

    def test_ligar_que_falhou_nao_deixa_original_sobrando(self):
        a, b = self.tweak("a", "SvcA"), self.tweak("b", "SvcB")
        self.assertFalse(self.apply(a, True, during=lambda: self.apply(b, True), out="FAIL|negado")[0])
        self.assertEqual(list(self.read("services.json")), ["SvcB"])

    def test_sem_guardar_o_original_o_servico_fica_como_esta(self):
        ran = []
        with mock.patch("os.replace", side_effect=PermissionError("em uso")), mock.patch("time.sleep"):
            ok, msg = self.apply(self.tweak("a", "SvcA"), True, during=lambda: ran.append(1))
        self.assertFalse(ok)
        self.assertTrue(msg)
        self.assertEqual(ran, [])


class Preferencias(Base):
    def test_gravar_enquanto_outra_tela_muda_as_preferencias(self):
        prefs = {f"k{i}": i for i in range(300)}
        stop = threading.Event()

        def change():
            n = 0
            while not stop.is_set():
                n += 1
                prefs[f"novo{n % 50}"] = n
                prefs.pop(f"novo{(n + 25) % 50}", None)
        t = threading.Thread(target=change)
        t.start()
        try:
            errors = self.together(*[lambda: [settings.save(prefs) for _ in range(20)]] * 2)
        finally:
            stop.set()
            t.join()
        self.assertEqual(errors, [])
        self.assertEqual(settings.load()["k299"], 299)

    def test_disco_cheio_nao_apaga_as_preferencias(self):
        settings.save({"a": 1})
        with mock.patch("os.replace", side_effect=OSError("disco cheio")), mock.patch("time.sleep"):
            settings.save({"a": 2})
        self.assertEqual(settings.load()["a"], 1)

    def test_preferencias_estragadas_viram_padrao(self):
        self.write("preferences.json", "[1, 2]")
        self.assertEqual(settings.load(), settings.DEFAULTS)


if __name__ == "__main__":
    unittest.main()
