"""Teste 3D num processo à parte: só ele pede a placa de vídeo mais forte (notebook com duas placas).

O WebView2 do app fica na placa integrada, para não gastar bateria nem esquentar à toa. A opção vale por processo, por
isso o teste abre outro, com pasta de dados própria, escreve o resultado em `out` e fecha.
"""
import json
import os
import subprocess
import sys
import tempfile

import backend as bk

ARG = "--gpu3d"
TIMEOUT = 60
GPU_FLAG = "--force_high_performance_gpu"


def _ask_for_strong_gpu():
    """O pywebview monta os argumentos do navegador sozinho (e ignora a variável de ambiente do WebView2), sem opção
    para acrescentar. Ele lê REMOTE_DEBUGGING_PORT logo depois de montar: aproveitamos a leitura para somar o nosso."""
    from webview.platforms import edgechromium

    class Settings:
        def __init__(self, real):
            self.real = real

        def __getitem__(self, key):
            props = sys._getframe(1).f_locals.get("props")
            if key == "REMOTE_DEBUGGING_PORT" and props is not None and GPU_FLAG not in props.AdditionalBrowserArguments:
                props.AdditionalBrowserArguments += " " + GPU_FLAG
            return self.real[key]

    edgechromium.webview_settings = Settings(edgechromium.webview_settings)


def window(out, page):
    """Roda no processo do teste."""
    import shutil

    import webview

    _ask_for_strong_gpu()

    class Api:
        def done(self, fps, gpu):
            with open(out, "w", encoding="utf-8") as f:
                json.dump({"fps": fps, "gpu": gpu}, f)
            win.destroy()

    # não usar mkdtemp: no Python 3.14 a pasta sai só para administradores, e o Edge larga o administrador sozinho
    # (daí "não pode ler e gravar no diretório de dados"). makedirs herda as permissões do %TEMP%.
    folder = os.path.join(tempfile.gettempdir(), f"webdark-3d-{os.getpid()}")
    os.makedirs(folder, exist_ok=True)
    win = webview.create_window("WebDark: teste 3D", url=page, js_api=Api(), width=960, height=570, on_top=True)
    try:
        webview.start(private_mode=False, storage_path=folder)
    finally:
        shutil.rmtree(folder, ignore_errors=True)


def run():
    """-> {"fps", "gpu"} ou {} se a janela não abriu, foi fechada ou demorou demais."""
    fd, out = tempfile.mkstemp(suffix=".json")
    os.close(fd)
    cmd = [sys.executable] if getattr(sys, "frozen", False) else [sys.executable, os.path.join(os.path.dirname(os.path.abspath(__file__)), "webapp.py")]
    try:
        subprocess.run(cmd + [ARG, out], timeout=TIMEOUT, env=bk.fresh_start_env(), stdin=subprocess.DEVNULL,
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        with open(out, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError, subprocess.SubprocessError):
        return {}
    finally:
        try:
            os.remove(out)
        except OSError:
            pass
