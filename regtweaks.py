"""Ajustes de sistema por registro, fsutil, powercfg e tarefas agendadas (precisam de administrador).

Mesma ideia de system.SysTweak: cada ajuste tem texto de aviso e dá pra desfazer. Estado e aplicação ficam aqui;
a Api (webapi.py) mistura esta lista com SYS_TWEAKS na tela Desempenho.
"""
import re
import subprocess
import winreg
from dataclasses import dataclass, field

import backend as bk

NO_WINDOW = bk.CREATE_NO_WINDOW
HKLM, HKCU = winreg.HKEY_LOCAL_MACHINE, winreg.HKEY_CURRENT_USER
DWORD, SZ = winreg.REG_DWORD, winreg.REG_SZ

_VIEW = winreg.KEY_WOW64_64KEY


@dataclass
class RegTweak:
    key: str
    group: str
    name: str
    desc: str
    what: str
    risks: str
    regs: list = field(default_factory=list)   # (hive, caminho, valor, tipo, ligado, desligado); desligado None = apagar o valor
    getter: object = None                      # () -> True/False/None (None = não existe neste PC)
    setter: object = None                      # (on) -> (ok, msg)
    reboot: bool = False
    hdd_warning: str = ""
    legacy: bool = False


# --------------------------------------------------------------------------- registro
def _read(hive, path, name):
    try:
        with winreg.OpenKey(hive, path, 0, winreg.KEY_READ | _VIEW) as k:
            return winreg.QueryValueEx(k, name)[0]
    except OSError:
        return None


def _write(hive, path, name, typ, value):
    with winreg.CreateKeyEx(hive, path, 0, winreg.KEY_SET_VALUE | _VIEW) as k:
        winreg.SetValueEx(k, name, 0, typ, value)


def _delete(hive, path, name):
    try:
        with winreg.OpenKey(hive, path, 0, winreg.KEY_SET_VALUE | _VIEW) as k:
            winreg.DeleteValue(k, name)
    except OSError:
        pass


def _regs_state(t):
    return all(_read(h, p, n) == on for h, p, n, _t, on, _off in t.regs)


def _regs_apply(t, on):
    try:
        for h, p, n, typ, v_on, v_off in t.regs:
            val = v_on if on else v_off
            if val is None:
                _delete(h, p, n)
            else:
                _write(h, p, n, typ, val)
        return True, ""
    except OSError as e:
        return False, str(e)[:200]


# --------------------------------------------------------------------------- comandos
def _run(args):
    r = subprocess.run(args, capture_output=True, stdin=subprocess.DEVNULL, creationflags=NO_WINDOW)
    return r.returncode, r.stdout.decode("cp850", errors="replace")


def _fsutil_get(name):
    rc, out = _run(["fsutil", "behavior", "query", name])
    m = re.search(r"=\s*(\d+)", out)
    return int(m.group(1)) if (rc == 0 and m) else None


def _fsutil_set(name, value):
    rc, out = _run(["fsutil", "behavior", "set", name, str(value)])
    return (rc == 0), ("" if rc == 0 else out.strip()[:200])


def _lastaccess_get():
    v = _fsutil_get("disablelastaccess")
    return None if v is None else v in (1, 3)


def _lastaccess_set(on):
    return _fsutil_set("disablelastaccess", 1 if on else 2)


def _memusage_get():
    v = _fsutil_get("memoryusage")
    return None if v is None else v == 2


def _memusage_set(on):
    return _fsutil_set("memoryusage", 2 if on else 1)


# --- placa de rede
def _nic_get():
    raw = bk.ps("$r=@(Get-NetAdapter -Physical -ErrorAction SilentlyContinue | ForEach-Object { "
                "(Get-NetAdapterPowerManagement -Name $_.Name -ErrorAction SilentlyContinue).AllowComputerToTurnOffDevice }) "
                "| Where-Object { $_ -in 'Enabled','Disabled' }; "
                "if (-not $r) { 'NONE' } elseif ($r -contains 'Enabled') { 'OFF' } else { 'ON' }", timeout=60).strip()
    return {"ON": True, "OFF": False}.get(raw)


def _nic_set(on):
    val = "Disabled" if on else "Enabled"
    out = bk.ps("try { Get-NetAdapter -Physical | ForEach-Object { $pm = Get-NetAdapterPowerManagement -Name $_.Name "
                "-ErrorAction SilentlyContinue; if ($pm -and $pm.AllowComputerToTurnOffDevice -in 'Enabled','Disabled') { "
                f"Set-NetAdapterPowerManagement -Name $_.Name -AllowComputerToTurnOffDevice {val} -ErrorAction Stop }} }}; 'OK' }} "
                "catch { 'FAIL|' + $_.Exception.Message }", timeout=90).strip()
    return (out.endswith("OK"), "" if out.endswith("OK") else out.split("|", 1)[-1][:200])


# --- suspensão seletiva de USB (subgrupo USB, configuração "USB selective suspend")
_USB_SUB, _USB_SET = "2a737441-1930-4402-8d77-b2bebba308a3", "48e6b7a6-50f5-4782-a5d4-53bb8f07e226"


def _usb_get():
    rc, out = _run(["powercfg", "/query", "SCHEME_CURRENT", _USB_SUB, _USB_SET])
    vals = re.findall(r":\s*0x([0-9a-fA-F]{8})\s*$", out, re.M)   # independe do idioma do Windows
    if rc != 0 or not vals:
        return None
    return all(int(v, 16) == 0 for v in vals)


def _usb_set(on):
    v = "0" if on else "1"
    for kind in ("setacvalueindex", "setdcvalueindex"):
        rc, out = _run(["powercfg", f"/{kind}", "SCHEME_CURRENT", _USB_SUB, _USB_SET, v])
        if rc != 0:
            return False, out.strip()[:200]
    rc, out = _run(["powercfg", "/setactive", "SCHEME_CURRENT"])
    return (rc == 0), ("" if rc == 0 else out.strip()[:200])


# --- tarefas agendadas de coleta (Device Census)
_CENSUS = ("\\Microsoft\\Windows\\Device Information\\", ("Device", "Device User"))


def _census_get():
    path, names = _CENSUS
    flt = ",".join(f"'{n}'" for n in names)
    raw = bk.ps(f"$t=@(Get-ScheduledTask -TaskPath '{path}' -ErrorAction SilentlyContinue | "
                f"Where-Object {{ $_.TaskName -in {flt} }}); "
                "if (-not $t) { 'NONE' } elseif ($t | Where-Object { $_.State -ne 'Disabled' }) { 'OFF' } else { 'ON' }",
                timeout=60).strip()
    return {"ON": True, "OFF": False}.get(raw)


def _census_set(on):
    path, names = _CENSUS
    verb = "Disable" if on else "Enable"
    flt = ",".join(f"'{n}'" for n in names)
    out = bk.ps(f"try {{ Get-ScheduledTask -TaskPath '{path}' -ErrorAction Stop | Where-Object {{ $_.TaskName -in {flt} }} | "
                f"{verb}-ScheduledTask -ErrorAction Stop | Out-Null; 'OK' }} catch {{ 'FAIL|' + $_.Exception.Message }}",
                timeout=60).strip()
    return (out.endswith("OK"), "" if out.endswith("OK") else out.split("|", 1)[-1][:200])


# --- telemetria da NVIDIA (só existe com o driver da NVIDIA instalado)
_NV = r"SOFTWARE\NVIDIA Corporation\NvControlPanel2\Client"


def _nvidia_get():
    try:
        with winreg.OpenKey(HKLM, r"SOFTWARE\NVIDIA Corporation", 0, winreg.KEY_READ | _VIEW):
            pass
    except OSError:
        return None
    return _read(HKLM, _NV, "OptInOrOutPreference") == 0


def _nvidia_set(on):
    try:
        if on:
            _write(HKLM, _NV, "OptInOrOutPreference", DWORD, 0)
        else:
            _delete(HKLM, _NV, "OptInOrOutPreference")
        return True, ""
    except OSError as e:
        return False, str(e)[:200]


# --------------------------------------------------------------------------- lista
KERNEL = r"SYSTEM\CurrentControlSet\Control\Session Manager\kernel"
ENV = r"SYSTEM\CurrentControlSet\Control\Session Manager\Environment"
CV = r"SOFTWARE\Microsoft\Windows\CurrentVersion"

REG_TWEAKS = [
    # ---- Debloat
    RegTweak("tailored", "Debloat", "Desativar experiências personalizadas",
             "O Windows para de usar seus dados de diagnóstico para sugerir dicas e anúncios sob medida.",
             "Grava TailoredExperiencesWithDiagnosticDataEnabled=0 na sua conta (HKCU).",
             "Quase nenhum risco. Você deixa de ver dicas personalizadas do Windows.",
             [(HKCU, CV + r"\Privacy", "TailoredExperiencesWithDiagnosticDataEnabled", DWORD, 0, 1)]),
    RegTweak("office_telem", "Debloat", "Desativar telemetria do Office",
             "O Office para de enviar dados de uso e diagnóstico para a Microsoft.",
             "Grava as chaves de política DisableTelemetry e sendtelemetry do Office na sua conta (HKCU).",
             "Quase nenhum risco. Pode reduzir recursos de 'melhorias conectadas' do Office. Só vale se você usa Office.",
             [(HKCU, r"Software\Microsoft\Office\Common\ClientTelemetry", "DisableTelemetry", DWORD, 1, None),
              (HKCU, r"Software\Policies\Microsoft\office\common\clienttelemetry", "sendtelemetry", DWORD, 3, None)]),
    RegTweak("nvidia_telem", "Debloat", "Desativar telemetria da NVIDIA",
             "O painel da NVIDIA para de enviar dados de uso.",
             "Grava OptInOrOutPreference=0 em HKLM\\SOFTWARE\\NVIDIA Corporation\\NvControlPanel2\\Client.",
             "Quase nenhum risco. Um driver novo pode religar isso.",
             getter=_nvidia_get, setter=_nvidia_set),
    RegTweak("census", "Debloat", "Desativar o Device Census",
             "O Windows para de rodar a tarefa que coleta dados do seu equipamento.",
             "Desativa as tarefas agendadas 'Device' e 'Device User' em Microsoft\\Windows\\Device Information.",
             "Quase nenhum risco. Algumas atualizações do Windows podem religar a tarefa. Se o Windows negar a mudança, o app avisa.",
             getter=_census_get, setter=_census_set),
    RegTweak("ps7_telem", "Debloat", "Desativar telemetria do PowerShell 7",
             "O PowerShell 7 para de enviar dados de uso.",
             "Cria a variável de ambiente do sistema POWERSHELL_TELEMETRY_OPTOUT=1.",
             "Nenhum risco. Vale mesmo sem o PowerShell 7 instalado (fica pronto se instalar). Programas abertos só leem depois de reabrir.",
             [(HKLM, ENV, "POWERSHELL_TELEMETRY_OPTOUT", SZ, "1", None)]),
    # ---- Jogos
    RegTweak("gb_welcome", "Jogos", "Desativar o painel de boas-vindas da Game Bar",
             "Some a janelinha 'Pressione Win+G para abrir a Game Bar' que aparece ao abrir jogos.",
             "Grava ShowStartupPanel=0 em HKCU\\Software\\Microsoft\\GameBar.",
             "Nenhum risco. A Game Bar continua abrindo com Win+G.",
             [(HKCU, r"Software\Microsoft\GameBar", "ShowStartupPanel", DWORD, 0, None)]),
    RegTweak("gamemode", "Jogos", "Ativar o Modo Jogo",
             "O Windows dá prioridade ao jogo e segura tarefas de segundo plano (como atualizações) enquanto você joga.",
             "Grava AllowAutoGameMode=1 e AutoGameModeEnabled=1 em HKCU\\Software\\Microsoft\\GameBar.",
             "Em casos raros o Modo Jogo causa engasgos em alguns jogos. Se acontecer, desligue este interruptor.",
             [(HKCU, r"Software\Microsoft\GameBar", "AllowAutoGameMode", DWORD, 1, None),
              (HKCU, r"Software\Microsoft\GameBar", "AutoGameModeEnabled", DWORD, 1, None)]),
    RegTweak("windowed", "Jogos", "Otimizações para jogos em janela",
             "Jogos em janela ou sem borda usam o modo mais rápido de apresentar imagem (menos atraso).",
             "Grava SwapEffectUpgradeEnable=1 em HKCU\\Software\\Microsoft\\DirectX\\UserGpuPreferences.",
             "Só afeta jogos DirectX 10/11 em janela. Raro, mas um jogo antigo pode ter falhas de imagem.",
             [(HKCU, r"Software\Microsoft\DirectX\UserGpuPreferences", "DirectXUserGlobalSettings", SZ,
               "SwapEffectUpgradeEnable=1;", None)]),
    # ---- Armazenamento
    RegTweak("lastaccess", "Armazenamento", "Desativar 'último acesso' do NTFS",
             "O Windows deixa de gravar a data do último acesso a cada arquivo lido. Menos escrita no disco.",
             "Roda: fsutil behavior set disablelastaccess 1.",
             "Alguns programas de backup e de limpeza que olham 'último acesso' deixam de enxergar essa data. Vale a partir do próximo uso.",
             getter=_lastaccess_get, setter=_lastaccess_set),
    RegTweak("ntfsmem", "Armazenamento", "Ampliar o cache de metadados do NTFS",
             "O Windows guarda mais informação das pastas na RAM. Ajuda em disco com muitos arquivos.",
             "Roda: fsutil behavior set memoryusage 2.",
             "Usa um pouco mais de memória do sistema. Em PC com 4 GB de RAM ou menos, não compensa.",
             getter=_memusage_get, setter=_memusage_set, reboot=True),
    # ---- Rede
    RegTweak("nic_power", "Rede", "Desativar economia de energia da placa de rede",
             "O Windows deixa de desligar a placa de rede para poupar energia.",
             "Desliga 'Permitir que o computador desligue este dispositivo' nas placas de rede físicas.",
             "Em notebook gasta um pouco mais de bateria. Em Wi-Fi, a conexão pode piscar um instante ao aplicar.",
             getter=_nic_get, setter=_nic_set),
    # ---- Mouse e teclado
    RegTweak("timer", "Mouse e teclado", "Timer de alta resolução para todo o sistema",
             "Deixa o relógio do Windows mais fino para todos os programas, o que ajuda a resposta do mouse e do teclado em jogos.",
             "Grava GlobalTimerResolutionRequests=1 em HKLM\\SYSTEM\\CurrentControlSet\\Control\\Session Manager\\kernel.",
             "Gasta um pouco mais de CPU e de bateria. Só tem efeito no Windows 11 / 10 recente. Precisa reiniciar o PC.",
             [(HKLM, KERNEL, "GlobalTimerResolutionRequests", DWORD, 1, None)], reboot=True),
    # ---- Energia
    RegTweak("usb_suspend", "Energia", "Desativar suspensão seletiva de USB",
             "O Windows deixa de 'adormecer' portas USB paradas. Evita mouse e teclado atrasando para acordar.",
             "No plano de energia ativo, põe 'Configuração de suspensão seletiva de USB' em Desabilitado (bateria e tomada).",
             "Em notebook gasta um pouco mais de bateria. Vale só para o plano ativo; se trocar de plano, aplique de novo.",
             getter=_usb_get, setter=_usb_set),
    # ---- CPU e kernel
    RegTweak("throttle", "CPU e kernel", "Desativar o Power Throttling",
             "O Windows deixa de reduzir a velocidade da CPU para programas em segundo plano.",
             "Grava PowerThrottlingOff=1 em HKLM\\SYSTEM\\CurrentControlSet\\Control\\Power\\PowerThrottling.",
             "Gasta mais bateria e esquenta mais em notebook. Programas em segundo plano passam a competir de igual com o jogo.",
             [(HKLM, r"SYSTEM\CurrentControlSet\Control\Power\PowerThrottling", "PowerThrottlingOff", DWORD, 1, None)]),
    # ---- GPU
    RegTweak("mpo", "GPU", "Desativar sobreposição de camadas (MPO)",
             "Resolve tremidas, tela preta e piscadas em alguns jogos e drivers de vídeo.",
             "Grava OverlayTestMode=5 em HKLM\\SOFTWARE\\Microsoft\\Windows\\Dwm.",
             "Pode aumentar um pouco o uso da GPU ao tocar vídeo. Só vale se você tem esses sintomas. Precisa reiniciar o PC.",
             [(HKLM, r"SOFTWARE\Microsoft\Windows\Dwm", "OverlayTestMode", DWORD, 5, None)], reboot=True),
]


# --------------------------------------------------------------------------- API do módulo
def state(t):
    """True/False se aplicado; None se não existe neste PC."""
    try:
        return t.getter() if t.getter else _regs_state(t)
    except Exception:
        return None


def apply(t, on):
    """-> (ok, mensagem). Precisa de administrador."""
    try:
        return t.setter(on) if t.setter else _regs_apply(t, on)
    except Exception as e:
        return False, str(e)[:200]


def warning_text(t, disk_kind=""):
    txt = (f"{t.name}\n\n"
           f"O QUE FAZ:\n{t.what}\n\n"
           f"O QUE PODE DAR ERRADO:\n{t.risks}\n\n"
           "COMO DESFAZER: desligue este mesmo interruptor.")
    if t.reboot:
        txt += "\n\nPrecisa reiniciar o PC para valer."
    return txt + "\n\nQuer mesmo continuar?"
