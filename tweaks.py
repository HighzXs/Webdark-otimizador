"""Ajustes de desempenho/privacidade do usuário (HKCU, sem admin, todos reversíveis)."""
import ctypes
import winreg
from dataclasses import dataclass, field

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

    def is_on(self):
        """True se a otimização está aplicada."""
        if self.getter:
            return self.getter()
        return all(_read(p, n, d) == o for p, n, o, d in self.regs)

    def apply(self, on):
        if self.setter:
            self.setter(on)
        else:
            for p, n, o, d in self.regs:
                v = o if on else d
                if v is None:
                    _delete(p, n)          # padrão = não ter o valor
                else:
                    _write(p, n, v)
        ctypes.windll.user32.SendMessageTimeoutW(0xFFFF, 0x1A, 0, "ImmersiveColorSet", 2, 2000, None)


def _read(path, name, default):
    try:
        with winreg.OpenKey(HKCU, path) as k:
            return winreg.QueryValueEx(k, name)[0]
    except OSError:
        return default


def _write(path, name, value, typ=winreg.REG_DWORD):
    with winreg.CreateKeyEx(HKCU, path, 0, winreg.KEY_SET_VALUE) as k:
        winreg.SetValueEx(k, name, 0, typ, int(value) if typ == winreg.REG_DWORD else value)


def _delete(path, name):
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


def make_tweaks():
    cdm_vals = ["SubscribedContent-338388Enabled", "SubscribedContent-338389Enabled", "SubscribedContent-353694Enabled",
                "SubscribedContent-353696Enabled", "SubscribedContent-310093Enabled", "SystemPaneSuggestionsEnabled",
                "SilentInstalledAppsEnabled", "ContentDeliveryAllowed", "OemPreInstalledAppsEnabled",
                "PreInstalledAppsEnabled", "PreInstalledAppsEverEnabled"]
    adv = r"Software\Microsoft\Windows\CurrentVersion\Explorer\Advanced"
    return [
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
              getter=_menu_get, setter=_menu_set, screen="system", group="Desempenho e interface"),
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
              getter=_accel_get, setter=_accel_set, screen="input", group="Mouse e teclado"),
    ]
