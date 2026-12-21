"""WebDark Otimizador: janela com interface HTML (pywebview + WebView2).

Uso:  python webapp.py            abre normal
      python webapp.py second     abre na segunda tela (testes)
"""
import os
import sys
import threading
import time

import webview

import backend as bk
import installer
import gamequiet
import single
import version
import winframe
from webapi import TITLE, Api


def resource(name):
    base = getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(__file__)))
    return os.path.join(base, name)


WIN_SIZE = (1489, 812)        # tamanho pedido, em pixels lógicos (100% de escala); winframe multiplica pela escala da tela
MIN_SIZE = (980, 640)


def selftest(out_path):
    """Sem janela: confere que tudo foi empacotado e que as chamadas de leitura funcionam (para depurar o .exe)."""
    res = {}
    try:
        res["web"] = os.path.exists(resource(os.path.join("web", "index.html")))
        res["icon"] = os.path.exists(resource("icon.png"))
        api = Api()
        res["info"] = sorted(api.info())
        res["plans"] = len(api.power_info()["plans"])
        res["tweaks"] = len(api.tweaks_list())
        res["sec"] = sorted(api.sec_state())[:3]
        res["procs"] = len(api.proc_list()["rows"]) > 5
        import netopt
        res["dns"] = len(netopt.DNS_SERVERS)
        res["help"] = api.help_state()
        res["fila"] = sorted(api.home_state(False)["cards"])
        import autopt, modelo, paths, popup
        import travadas
        res["travadas"] = [travadas.presentmon_path() is not None, len(travadas.snapshot()) > 20]
        res["beta"] = [paths.FOLDER, round(modelo.score({"ram_used": .95, "cpu_total": .3, "ram_mb": 500, "cpu": 0, "gpu": 0,
                                                         "idle_min": 600, "week_min": 0}), 2),
                       len(popup.ask_page([{"exe": "a.exe", "name": "A", "ram_mb": 100}], [], False)) > 500,
                       autopt.mode({}, "leve", 10)]
        import updater
        res["updater"] = updater.check()
        import pystray, psutil  # noqa: F401
        import cache, memtrim
        res["trim"] = memtrim.shrink()[1] >= 1           # consegue soltar a RAM de reserva do próprio processo
        import gamepower
        res["power_plan"] = gamepower.active() is not None       # lê o plano ativo pela powrprof (energia de jogo)
        res["gm_opts"] = api.gm_state().get("opts")
        res["dock"] = api.dock_state()["available"]               # o lumina.exe veio dentro do pacote (pasta dock/)
        cache.put("selftest", 1)
        res["cache"] = cache.get("selftest") == 1
        res["ok"] = True
        api._shutdown()
    except Exception:
        import traceback
        res["erro"] = traceback.format_exc()
    with open(out_path, "w", encoding="utf-8") as f:
        f.write(repr(res))


def relaunch_test(out_path, reset):
    """Abre o próprio .exe de novo e sai na hora (como o 'Reabrir como administrador' e a atualização fazem)."""
    import subprocess
    import backend
    env = backend.fresh_start_env() if reset else dict(os.environ)
    subprocess.Popen([sys.executable, "--selftest", out_path], env=env, stdin=subprocess.DEVNULL,
                     stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, creationflags=backend.CREATE_NO_WINDOW)


def main():
    if "--netmon" in sys.argv:                 # processo à parte que mede a rede por app (precisa de admin); ver netmon.py
        import netmon
        netmon.main()
        os._exit(0)
    if len(sys.argv) > 2 and sys.argv[1] == "--gpu3d":     # janela do teste 3D (gpu3d.py)
        import gpu3d
        gpu3d.window(sys.argv[2], resource(os.path.join("web", "gpu3d.html")))
        os._exit(0)
    if len(sys.argv) > 2 and sys.argv[1] == "--selftest":
        selftest(sys.argv[2])
        os._exit(0)
    if len(sys.argv) > 2 and sys.argv[1] == "--relaunch-test":
        relaunch_test(sys.argv[2], "--no-reset" not in sys.argv)
        os._exit(0)
    if "--uninstall" in sys.argv:
        installer.uninstall()
        os._exit(0)
    if not version.BETA and installer.is_frozen() and not installer.is_installed_copy() and "--elevated" not in sys.argv:
        import settings
        if installer.offer(settings.load()):   # .exe solto: oferece instalar (menu Iniciar) e abre a cópia instalada
            os._exit(0)
    autostart = installer.AUTOSTART_ARG in sys.argv        # aberto pelo Windows no login: sobe escondido na bandeja
    # sempre como administrador: sem isso não fecha nem pausa o que roda elevado. No login (autostart) fica sem, porque o
    # aviso do Windows apareceria toda vez que o PC ligasse. Se você recusar o aviso, abre normal.
    import bench
    if autostart and bench.pending():
        return                                 # a tarefa do benchmark abre a cópia elevada
    if not autostart and "--elevated" not in sys.argv and not bk.is_admin() and bk.relaunch_as_admin():
        os._exit(0)
    import betaswap
    if version.BETA:
        if not betaswap.take_over():
            return
    elif betaswap.beta_running():
        return                                 # a beta está no lugar; ela reabre este quando fechar
    if not single.acquire(wait=12 if "--elevated" in sys.argv or bench.ARG in sys.argv else 0):
        if not autostart:
            single.focus_existing(TITLE)
        return
    import bugreport
    bugreport.install_hooks()                  # erro solto em qualquer thread vai para o erros.log (relatório de bug)
    winframe.set_app_id()                      # barra de tarefas com o ícone do WebDark, mesmo rodando pelo python.exe
    api = Api()
    second = "second" in sys.argv
    size, min_size = winframe.fit_size(WIN_SIZE, MIN_SIZE)  # tela pequena (1366x768 em 125%): o mínimo não pode passar da tela
    frame = winframe.Frame(TITLE, min_size)
    window = webview.create_window(TITLE, url=resource(os.path.join("web", "index.html")), js_api=api,
                                   width=size[0], height=size[1], min_size=min_size, background_color="#0c0d0f", hidden=autostart,
                                   frameless=True, easy_drag=False, shadow=True,     # moldura própria (web/index.html)
                                   x=1960 if second else None, y=30 if second else None)
    frame.bind(window)                         # HWND vem da própria janela, não de procurar pelo título
    api.attach(window, frame)
    window.events.restored += frame.refresh    # voltou de minimizada: refaz cantos e ícone (barato, idempotente)

    def on_start():
        window.events.shown.wait(10)           # o pywebview posiciona a janela ao mostrar; só depois dá para acertar
        for _ in range(100):
            if frame.hwnd:
                break
            time.sleep(0.05)
        frame.setup(resource("icon.ico"))      # cantos arredondados (Windows 11) e ícone da janela
        if not second:
            frame.center(*size)                # tamanho exato da janela inteira (na escala da tela), no meio da tela
        # a janelinha da temperatura não nasce aqui: o Python cria quando precisar mostrar (webapi._overlay_create)
        threading.Timer(25.0, api.shrink_self).start()   # depois da abertura assentar, devolve ao Windows a RAM de reserva
        if autostart:
            if not api._tray_start():          # sem o ícone da bandeja não haveria como abrir o app: mostra a janela
                api._show_window()
        elif api._prefs.get("background"):
            api._tray_start()                  # modo segundo plano ligado: volta pra bandeja
        # procurar atualização espera a abertura (e o login, quando abriu com o Windows) assentar
        if not version.BETA:
            threading.Timer(240.0 if autostart else 60.0, api.update_check).start()
            betaswap.yield_when_beta(api.quit)
        if not version.BETA and installer.is_frozen() and installer.is_installed_copy():
            def keep():
                installer.register_if_needed()                                  # atalho e versão em dia após atualizar (só se mudou)
                installer.ensure_autostart()                                    # abrir com o Windows: sempre ligado
            t = threading.Timer(20.0, keep)
            t.daemon = True
            t.start()

    webview.start(on_start, gui="edgechromium")
    api._shutdown()
    if version.BETA:
        betaswap.hand_back(gamequiet.launch_user)
    os._exit(0)


if __name__ == "__main__":
    main()
