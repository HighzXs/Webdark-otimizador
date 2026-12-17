"""Ajustes de desempenho/privacidade do usuário (HKCU, sem admin, todos reversíveis)."""
import ctypes
import sys
import winreg
from dataclasses import dataclass, field

import tweakstore

HKCU = winreg.HKEY_CURRENT_USER
CDM = r"Software\Microsoft\Windows\CurrentVersion\ContentDeliveryManager"


@dataclass
class Tweak:
    key: str
    name: str
    desc: str
    regs: list = field(default_factory=list)   # (caminho, valor, otimizado, padrão)
    getter: object = None
    setter: object = None
    privacy: bool = False                      # privacidade/conforto, não desempenho
    screen: str = ""                           # aba da interface: fps, input, system, mem, net, storage, privacy
    group: str = ""                            # grupo dentro da aba
    risk: str = ""                             # "", "medio" ou "alto"
    auto: bool = True                          # False = gosto pessoal: fora do "Otimizar tudo" e da nota
    refresh: object = None                     # depois de voltar o registro, avisa o Windows do valor restaurado

    def is_on(self):
        """True se a otimização está aplicada."""
        if self.getter:
            return self.getter()
        return all(_read(p, n, d) == o for p, n, o, d in self.regs)

    def apply(self, on):
        key = "user:" + self.key
        if on:
            with tweakstore.recording(key):
                self._change(on)
        else:
            self._change(on)
            if tweakstore.restore(key) and self.refresh:
                self.refresh()
        ctypes.windll.user32.SendMessageTimeoutW(0xFFFF, 0x1A, 0, "ImmersiveColorSet", 2, 2000, None)

    def _change(self, on):
        if self.setter:
            self.setter(on)
        else:
            for p, n, o, d in self.regs:
                v = o if on else d
                if v is None:
                    _delete(p, n)          # padrão = não ter o valor
                else:
                    _write(p, n, v)


def _read(path, name, default):
    try:
        with winreg.OpenKey(HKCU, path) as k:
            return winreg.QueryValueEx(k, name)[0]
    except OSError:
        return default


def _write(path, name, value, typ=winreg.REG_DWORD):
    tweakstore.remember(HKCU, path, name, int(value) if typ == winreg.REG_DWORD else value)
    with winreg.CreateKeyEx(HKCU, path, 0, winreg.KEY_SET_VALUE) as k:
        winreg.SetValueEx(k, name, 0, typ, int(value) if typ == winreg.REG_DWORD else value)


def _delete(path, name):
    tweakstore.remember(HKCU, path, name, None)
    try:
        with winreg.OpenKey(HKCU, path, 0, winreg.KEY_SET_VALUE) as k:
            winreg.DeleteValue(k, name)
    except OSError:
        pass


class _AnimInfo(ctypes.Structure):
    _fields_ = [("cbSize", ctypes.c_uint), ("iMinAnimate", ctypes.c_int)]


def _anim_off():
    i = _AnimInfo(ctypes.sizeof(_AnimInfo), 0)
    ctypes.windll.user32.SystemParametersInfoW(0x0048, i.cbSize, ctypes.byref(i), 0)
    return i.iMinAnimate == 0


def _set_anim(off):
    i = _AnimInfo(ctypes.sizeof(_AnimInfo), 0 if off else 1)
    ctypes.windll.user32.SystemParametersInfoW(0x0049, i.cbSize, ctypes.byref(i), 3)


# --- atraso do menu, aceleração do mouse, tela cheia (getter/setter próprios)
_DESK, _MOUSE = r"Control Panel\Desktop", r"Control Panel\Mouse"


def _menu_get():
    try:
        return int(_read(_DESK, "MenuShowDelay", "400")) <= 50
    except (TypeError, ValueError):
        return False


def _menu_set(on):
    v = "50" if on else "400"
    _write(_DESK, "MenuShowDelay", v, winreg.REG_SZ)
    ctypes.windll.user32.SystemParametersInfoW(0x006B, int(v), None, 3)     # SPI_SETMENUSHOWDELAY


def _accel_get():
    return all(str(_read(_MOUSE, n, d)) == "0" for n, d in (("MouseSpeed", "1"), ("MouseThreshold1", "6"), ("MouseThreshold2", "10")))


def _accel_set(on):
    speed, t1, t2 = (0, 0, 0) if on else (1, 6, 10)
    for n, v in (("MouseSpeed", speed), ("MouseThreshold1", t1), ("MouseThreshold2", t2)):
        _write(_MOUSE, n, str(v), winreg.REG_SZ)
    arr = (ctypes.c_int * 3)(t1, t2, speed)
    ctypes.windll.user32.SystemParametersInfoW(0x0004, 0, arr, 3)           # SPI_SETMOUSE: {limiar1, limiar2, aceleração}


_GCS = r"System\GameConfigStore"


def _fso_get():
    return _read(_GCS, "GameDVR_HonorUserFSEBehaviorMode", 0) == 1 and _read(_GCS, "GameDVR_DXGIHonorFSEWindowsCompatible", 0) == 1


def _fso_set(on):
    if on:
        for n, v in (("GameDVR_FSEBehaviorMode", 2), ("GameDVR_FSEBehavior", 2),
                     ("GameDVR_HonorUserFSEBehaviorMode", 1), ("GameDVR_DXGIHonorFSEWindowsCompatible", 1)):
            _write(_GCS, n, v)
    else:
        _write(_GCS, "GameDVR_HonorUserFSEBehaviorMode", 0)
        _write(_GCS, "GameDVR_DXGIHonorFSEWindowsCompatible", 0)
        _delete(_GCS, "GameDVR_FSEBehavior")


def _menu_refresh():
    try:
        ctypes.windll.user32.SystemParametersInfoW(0x006B, int(_read(_DESK, "MenuShowDelay", "400")), None, 3)
    except (TypeError, ValueError):
        pass


def _accel_refresh():
    try:
        arr = (ctypes.c_int * 3)(int(_read(_MOUSE, "MouseThreshold1", "6")), int(_read(_MOUSE, "MouseThreshold2", "10")),
                                 int(_read(_MOUSE, "MouseSpeed", "1")))
        ctypes.windll.user32.SystemParametersInfoW(0x0004, 0, arr, 3)
    except (TypeError, ValueError):
        pass


# --- atalhos de acessibilidade (5x Shift, segurar Num Lock, segurar Shift): só o bit 4 (o atalho) muda
_ACC = r"Control Panel\Accessibility"
_ACCKEYS = (("StickyKeys", "510", 0x003A, 0x003B, 2), ("ToggleKeys", "62", 0x0034, 0x0035, 2),
            ("Keyboard Response", "126", 0x0032, 0x0033, 6))     # subchave, padrão, SPI_GET, SPI_SET, campos


def _flags(sub, default):
    try:
        return int(_read(_ACC + "\\" + sub, "Flags", default))
    except (TypeError, ValueError):
        return int(default)


def _access_get():
    return all(not _flags(sub, d) & 4 for sub, d, *_ in _ACCKEYS)


def _access_sync():
    """Aplica na sessão o que está no registro (senão só vale no próximo login)."""
    for sub, default, spi_get, spi_set, size in _ACCKEYS:
        buf = (ctypes.c_uint * size)(size * 4)
        if ctypes.windll.user32.SystemParametersInfoW(spi_get, size * 4, buf, 0):
            buf[1] = (buf[1] & ~4) | (_flags(sub, default) & 4)
            ctypes.windll.user32.SystemParametersInfoW(spi_set, size * 4, buf, 0)


def _access_set(on):
    for sub, default, *_ in _ACCKEYS:
        v = _flags(sub, default)
        _write(_ACC + "\\" + sub, "Flags", str(v & ~4 if on else v | 4), winreg.REG_SZ)
    _access_sync()


# --- Num Lock ligado ao entrar (bit 2 do InitialKeyboardIndicators; o bit alto que o Windows usa fica)
_KBD = r"Control Panel\Keyboard"


def _numlock():
    try:
        return int(_read(_KBD, "InitialKeyboardIndicators", "0"))
    except (TypeError, ValueError):
        return 0


def _numlock_get():
    return bool(_numlock() & 2)


def _numlock_set(on):
    v = _numlock()
    _write(_KBD, "InitialKeyboardIndicators", str(v | 2 if on else v & ~2), winreg.REG_SZ)


# --- menu do botão direito completo (Windows 11): basta a chave existir com o valor padrão vazio
_CLSID = r"Software\Classes\CLSID\{86ca1aa0-34aa-4e8b-a509-50c905bae2a2}"


def _classic_get():
    try:
        with winreg.OpenKey(HKCU, _CLSID + r"\InprocServer32") as k:
            return winreg.QueryValueEx(k, "")[0] == ""
    except OSError:
        return False


def _classic_set(on):
    if on:
        with winreg.CreateKeyEx(HKCU, _CLSID + r"\InprocServer32", 0, winreg.KEY_SET_VALUE) as k:
            winreg.SetValueEx(k, "", 0, winreg.REG_SZ, "")
        return
    for sub in (_CLSID + r"\InprocServer32", _CLSID):
        try:
            winreg.DeleteKey(HKCU, sub)
        except OSError:                      # já não existe (ou alguém pôs outra coisa dentro)
            pass


def _win11():
    return sys.getwindowsversion().build >= 22000


def make_tweaks():
    cdm_vals = ["SubscribedContent-338388Enabled", "SubscribedContent-338389Enabled", "SubscribedContent-353694Enabled",
                "SubscribedContent-353696Enabled", "SubscribedContent-310093Enabled", "SystemPaneSuggestionsEnabled",
                "SilentInstalledAppsEnabled", "ContentDeliveryAllowed", "OemPreInstalledAppsEnabled",
                "PreInstalledAppsEnabled", "PreInstalledAppsEverEnabled"]
    adv = r"Software\Microsoft\Windows\CurrentVersion\Explorer\Advanced"
    theme = r"Software\Microsoft\Windows\CurrentVersion\Themes\Personalize"
    look = dict(screen="privacy", group="Explorer e barra de tarefas", auto=False)     # gosto: nunca no "Otimizar tudo"
    out = [
        Tweak("sensor", "Limpeza automática de lixo (Sensor de Armazenamento)",
              "O próprio Windows apaga temporários e esvazia a lixeira de tempos em tempos.",
              [(r"Software\Microsoft\Windows\CurrentVersion\StorageSense\Parameters\StoragePolicy", "01", 1, 0)],
              screen="storage", group="Armazenamento"),
        Tweak("ads", "Parar propagandas e apps patrocinados do Windows",
              "Tira sugestões do menu Iniciar e impede o Windows de reinstalar Candy Crush e cia.",
              [(CDM, v, 0, 1) for v in cdm_vals], privacy=True, screen="privacy", group="Telemetria e anúncios"),
        Tweak("bg", "Impedir apps de rodar escondidos em segundo plano",
              "Economiza memória e bateria. Apps abertos por você continuam normais, mas apps da Microsoft Store "
              "(WhatsApp, Teams novo, Telefone) podem parar de mostrar notificações.",
              [(r"Software\Microsoft\Windows\CurrentVersion\BackgroundAccessApplications", "GlobalUserDisabled", 1, 0)],
              screen="system", group="Desempenho e interface", risk="medio"),
        Tweak("gamedvr", "Desligar gravação de jogos em segundo plano (Game Bar)",
              "Deixa os jogos mais leves. Você ainda pode abrir a Game Bar com Win+G.",
              [(r"System\GameConfigStore", "GameDVR_Enabled", 0, 1),
               (r"Software\Microsoft\Windows\CurrentVersion\GameDVR", "AppCaptureEnabled", 0, 1)],
              screen="fps", group="Jogos"),
        Tweak("fso_off", "Desligar as otimizações de tela cheia do Windows",
              "Jogos em tela cheia passam a ser tela cheia de verdade, sem a camada do Windows no meio. Pode reduzir o atraso. Atenção: com isto ligado, transmitir ou gravar o jogo (Meet, Discord, OBS) pode mostrar tela preta.",
              getter=_fso_get, setter=_fso_set, screen="fps", group="Jogos", risk="medio"),
        Tweak("transp", "Desligar efeitos de transparência",
              "Menos trabalho para a placa de vídeo. Ajuda em PC fraco.",
              [(r"Software\Microsoft\Windows\CurrentVersion\Themes\Personalize", "EnableTransparency", 0, 1)],
              screen="system", group="Desempenho e interface"),
        Tweak("anim", "Desligar animações de janelas",
              "Janelas abrem e fecham na hora, sem efeito. Dá sensação de PC mais rápido.",
              getter=_anim_off, setter=_set_anim, screen="system", group="Desempenho e interface"),
        Tweak("startup_delay", "Tirar a espera dos programas de início",
              "Os programas que abrem junto com o Windows deixam de esperar alguns segundos para começar.",
              [(r"Software\Microsoft\Windows\CurrentVersion\Explorer\Serialize", "StartupDelayInMSec", 0, None),
               (r"Software\Microsoft\Windows\CurrentVersion\Explorer\Serialize", "WaitForIdleState", 0, None)],
              screen="system", group="Desempenho e interface"),
        Tweak("menu_delay", "Menus abrindo na hora",
              "Tira a pausa de meio segundo antes de os submenus aparecerem.",
              getter=_menu_get, setter=_menu_set, refresh=_menu_refresh, screen="system", group="Desempenho e interface"),
        Tweak("adid", "Desligar ID de propaganda personalizada",
              "O Windows para de usar seu perfil para escolher anúncios.",
              [(r"Software\Microsoft\Windows\CurrentVersion\AdvertisingInfo", "Enabled", 0, 1)], privacy=True,
              screen="privacy", group="Telemetria e anúncios"),
        Tweak("ext", "Mostrar a extensão dos arquivos (.exe, .jpg, .pdf…)",
              "Ajuda a perceber vírus disfarçado de foto. Reabra as pastas para ver.",
              [(adv, "HideFileExt", 0, 1)], privacy=True, screen="privacy", group="Explorer e barra de tarefas"),
        Tweak("endtask", "Botão 'Finalizar tarefa' na barra de tarefas",
              "Clique direito num programa travado na barra de tarefas e feche ele na hora. Só no Windows 11 recente.",
              [(adv + r"\TaskbarDeveloperSettings", "TaskbarEndTask", 1, 0)], screen="privacy",
              group="Explorer e barra de tarefas"),
        Tweak("hidden", "Mostrar arquivos e pastas ocultos",
              "O Explorador de Arquivos passa a mostrar o que o Windows esconde por padrão. Reabra as pastas para ver.",
              [(adv, "Hidden", 1, 2)], screen="privacy", group="Explorer e barra de tarefas"),
        Tweak("scrollbars", "Barras de rolagem sempre visíveis",
              "As barras de rolagem deixam de sumir quando você não usa. Vale ao entrar de novo no Windows.",
              [(r"Control Panel\Accessibility", "DynamicScrollbars", 0, 1)], screen="privacy",
              group="Explorer e barra de tarefas"),
        Tweak("mouse_accel", "Desligar a aceleração do mouse",
              "O ponteiro anda sempre a mesma distância para o mesmo movimento da mão. Melhora a mira em jogos.",
              getter=_accel_get, setter=_accel_set, refresh=_accel_refresh, screen="input", group="Mouse e teclado"),
        Tweak("access_keys", "Desligar os atalhos de acessibilidade do teclado",
              "Apertar Shift 5 vezes ou segurar uma tecla deixa de abrir a janela das Teclas de Aderência no meio do jogo. "
              "Quem usa esses recursos ligados continua com eles.",
              getter=_access_get, setter=_access_set, refresh=_access_sync, screen="input", group="Mouse e teclado"),
        Tweak("numlock", "Num Lock ligado ao entrar no Windows",
              "O teclado numérico já vem ligado. Vale no próximo login.",
              getter=_numlock_get, setter=_numlock_set, screen="input", group="Mouse e teclado", auto=False),
        Tweak("toasts", "Desligar as notificações do Windows",
              "Nenhum aviso aparece no canto da tela, nem de WhatsApp, Discord, e-mail ou antivírus, até você desfazer.",
              [(r"Software\Microsoft\Windows\CurrentVersion\PushNotifications", "ToastEnabled", 0, 1)],
              screen="system", group="Desempenho e interface", risk="medio", auto=False),
        Tweak("dark", "Tema escuro", "Apps e barra de tarefas no modo escuro.",
              [(theme, "AppsUseLightTheme", 0, 1), (theme, "SystemUsesLightTheme", 0, 1)], **look),
        Tweak("this_pc", "Explorador de Arquivos abre em Este Computador", "Em vez da página Início, com os arquivos recentes.",
              [(adv, "LaunchTo", 1, 2)], **look),
        Tweak("search_icon", "Pesquisa da barra de tarefas só como ícone", "A caixa grande de pesquisa vira um ícone.",
              [(r"Software\Microsoft\Windows\CurrentVersion\Search", "SearchboxTaskbarMode", 1, 2)], **look),
        Tweak("taskview", "Esconder o botão Visão de Tarefas", "Win+Tab continua funcionando.",
              [(adv, "ShowTaskViewButton", 0, 1)], **look),
    ]
    if _win11():
        out += [
            Tweak("classic_menu", "Menu do botão direito completo",
                  "Volta o menu com todas as opções, sem precisar de \"Mostrar mais opções\". Vale depois de reiniciar o "
                  "Explorador de Arquivos ou o PC.", getter=_classic_get, setter=_classic_set, **look),
            Tweak("taskbar_left", "Barra de tarefas à esquerda", "Ícones do canto esquerdo, como no Windows 10.",
                  [(adv, "TaskbarAl", 0, 1)], **look),
        ]
    return out
