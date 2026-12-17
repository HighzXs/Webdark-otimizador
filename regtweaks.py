"""Ajustes de sistema por registro, fsutil, powercfg e tarefas agendadas (precisam de administrador).

Mesma ideia de system.SysTweak: cada ajuste tem texto de aviso e dá pra desfazer. Estado e aplicação ficam aqui;
a Api (webapi.py) mistura esta lista com SYS_TWEAKS na tela Desempenho.
"""
import contextlib
import json
import os
import re
import subprocess
import threading
import time
import winreg
from dataclasses import dataclass, field

import backend as bk
import tweakstore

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
    screen: str = ""                           # aba da interface: fps, input, system, mem, net, storage, privacy
    risk: str = ""                             # "", "medio" ou "alto" (a interface mostra a etiqueta e o aviso começa por ela)
    only_if: object = None                     # () -> bool; False = o ajuste nem aparece na varredura
    auto_if: object = None                     # () -> bool; False = o "Otimizar tudo" pula (continua aparecendo para ligar à mão)


# --------------------------------------------------------------------------- registro
def _read(hive, path, name):
    try:
        with winreg.OpenKey(hive, path, 0, winreg.KEY_READ | _VIEW) as k:
            return winreg.QueryValueEx(k, name)[0]
    except OSError:
        return None


def _write(hive, path, name, typ, value):
    tweakstore.remember(hive, path, name, value, _VIEW)
    with winreg.CreateKeyEx(hive, path, 0, winreg.KEY_SET_VALUE | _VIEW) as k:
        winreg.SetValueEx(k, name, 0, typ, value)


def _delete(hive, path, name):
    tweakstore.remember(hive, path, name, None, _VIEW)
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


# --- leitura em lote
# Vários ajustes só se leem pelo PowerShell (~1 s cada, um processo por ajuste). A varredura (webapi.systweaks_scan)
# roda todos os scripts de leitura num PowerShell só (batch) e os getters pegam a resposta pronta com _pread.
# Fora de uma varredura (ou se o lote falhou), _pread roda o script sozinho, como sempre.
_tl = threading.local()

_NIC_PS = ("$a=@(Get-NetAdapter -Physical -ErrorAction SilentlyContinue); if (-not $a) { 'NONE' } else { "
           "$r=@($a | ForEach-Object { "
           "(Get-NetAdapterPowerManagement -Name $_.Name -ErrorAction SilentlyContinue).AllowComputerToTurnOffDevice }) "
           "| Where-Object { $_ -in 'Enabled','Disabled' }; "
           "if (-not $r) { 'ERR' } elseif ($r -contains 'Enabled') { 'OFF' } else { 'ON' } }")
_MEMCOMP_PS = ("if (-not (Get-Command Get-MMAgent -ErrorAction SilentlyContinue)) { 'NONE' } else { "
               "try { if ((Get-MMAgent -ErrorAction Stop).MemoryCompression) { 'OFF' } else { 'ON' } } catch { 'ERR' } }")
_IPV6_PS = ("if (-not (Get-Command Get-NetAdapterBinding -ErrorAction SilentlyContinue)) { 'NONE' } else { "
            "$r=@(Get-NetAdapter -Physical -ErrorAction SilentlyContinue | ForEach-Object { "
            "(Get-NetAdapterBinding -Name $_.Name -ComponentID ms_tcpip6 -ErrorAction SilentlyContinue).Enabled }) "
            "| Where-Object { $_ -ne $null }; "
            "if (-not $r) { 'NONE' } elseif ($r -contains $true) { 'OFF' } else { 'ON' } }")
_RSC_PS = ("if (-not (Get-Command Get-NetOffloadGlobalSetting -ErrorAction SilentlyContinue)) { 'NONE' } else { "
           "try { if ((Get-NetOffloadGlobalSetting -ErrorAction Stop).ReceiveSegmentCoalescing -eq 'Enabled') "
           "{ 'ON' } else { 'OFF' } } catch { 'ERR' } }")
_GPU_PS = "Get-PnpDevice -Class Display -PresentOnly -ErrorAction SilentlyContinue | ForEach-Object { $_.InstanceId }"
_CENSUS_DIR, _CENSUS_NAMES = "\\Microsoft\\Windows\\Device Information\\", ("Device", "Device User")
_CENSUS_PS = (f"$t=@(Get-ScheduledTask -TaskPath '{_CENSUS_DIR}' -ErrorAction SilentlyContinue | "
              "Where-Object { $_.TaskName -in " + ",".join(f"'{n}'" for n in _CENSUS_NAMES) + " }); "
              "if (-not $t) { 'NONE' } elseif ($t | Where-Object { $_.State -ne 'Disabled' }) { 'OFF' } else { 'ON' }")
_BATCH = {"nic": _NIC_PS, "memcomp": _MEMCOMP_PS, "ipv6": _IPV6_PS, "rsc": _RSC_PS, "gpu": _GPU_PS, "census": _CENSUS_PS}


def _pread(key, script):
    pre = getattr(_tl, "pre", None)
    if pre and pre.get(key) is not None:
        return pre[key]
    return bk.ps(script, timeout=60)


@contextlib.contextmanager
def batch(extra=None):
    """Lê todos os scripts de leitura de uma vez (um PowerShell só). Entrega as respostas de `extra` (chave -> script)
    em um dict; dentro do bloco, os getters daqui usam as respostas prontas."""
    scripts = {**_BATCH, **(extra or {})}
    body = "; ".join("try { $o['" + k + "']=(@(& { " + s + " }) -join \"`n\") } catch { $o['" + k + "']=$null }"
                     for k, s in scripts.items())
    try:
        raw = bk.ps("$o=@{}; " + body + "; $o | ConvertTo-Json -Compress", timeout=90)
        pre = json.loads(raw) if raw.strip() else {}
    except Exception:
        pre = {}
    _tl.pre = pre
    try:
        yield pre
    finally:
        _tl.pre = None


# --- placa de rede
def _nic_get():
    raw = _pread("nic", _NIC_PS).strip()
    return {"ON": True, "OFF": False, "NONE": None}.get(raw, False)      # ERR = placa existe mas não deu para ler (sem admin)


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
    rc, out = _run(["powercfg", "/qh", "SCHEME_CURRENT", _USB_SUB, _USB_SET])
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
    return {"ON": True, "OFF": False}.get(_pread("census", _CENSUS_PS).strip())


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




# --------------------------------------------------------------------------- powercfg (valor guardado antes do 1º ajuste)
_SUB_PROC = "54533251-82be-4824-96c1-47b60b740d00"
_SUB_PCIE = "501a4d13-42af-4429-9fd1-a8218c268e20"
_GUID = re.compile(r"[0-9a-fA-F]{8}-(?:[0-9a-fA-F]{4}-){3}[0-9a-fA-F]{12}")


def _pc_query(sub, setting):
    """(AC, DC) do plano ativo, ou None se o plano/CPU não expõe a configuração. Lê só 0x........ (sem texto)."""
    rc, out = _run(["powercfg", "/qh", "SCHEME_CURRENT", sub, setting])
    vals = [int(v, 16) for v in re.findall(r":\s*0x([0-9a-fA-F]{8})\s*$", out, re.M)]
    if rc != 0 or not vals:
        return None
    return (vals[-2], vals[-1]) if len(vals) >= 2 else (vals[-1], vals[-1])


def _pc_active():
    rc, out = _run(["powercfg", "/getactivescheme"])
    m = _GUID.search(out)
    return m.group(0).lower() if (rc == 0 and m) else None


def _pc_write(scheme, sub, setting, ac, dc):
    for kind, v in (("setacvalueindex", ac), ("setdcvalueindex", dc)):
        if v is None:
            continue
        rc, out = _run(["powercfg", f"/{kind}", scheme, sub, setting, str(int(v))])
        if rc != 0:
            return False, out.strip()[:200] or "O powercfg não aceitou o valor."
    if scheme == "SCHEME_CURRENT" or scheme.lower() == _pc_active():
        rc, out = _run(["powercfg", "/setactive", "SCHEME_CURRENT"])
        if rc != 0:
            return False, out.strip()[:200]
    return True, ""


def _pc_tweak(key, sub, setting, on_ac, on_dc, fb_ac, fb_dc):
    """Getter e setter de uma configuração do plano de energia. on_dc/fb_dc None = não mexe na bateria."""
    def get():
        q = _pc_query(sub, setting)
        if q is None:
            return None
        return q[0] == on_ac and (on_dc is None or q[1] == on_dc)

    def set_(on):
        if on:
            q = _pc_query(sub, setting)
            if q is None:
                return False, "Este plano de energia não tem essa configuração."
            tweakstore.put_once(key, {"scheme": _pc_active() or "SCHEME_CURRENT", "ac": q[0], "dc": q[1]})
            return _pc_write("SCHEME_CURRENT", sub, setting, on_ac, on_dc)
        prev = tweakstore.get(key) or {}
        ac, dc = prev.get("ac"), prev.get("dc")
        if ac is None or ac == on_ac:
            ac = fb_ac
        dc = None if on_dc is None else (fb_dc if (dc is None or dc == on_dc) else dc)
        ok, msg = _pc_write(prev.get("scheme") or "SCHEME_CURRENT", sub, setting, ac, dc)
        if ok:
            tweakstore.drop(key)
        return ok, msg
    return get, set_


_corepark_get, _corepark_set = _pc_tweak("core_park", _SUB_PROC, "0cc5b647-c1df-4637-891a-dec35c318583", 100, 100, 10, 10)
_cpuperf_get, _cpuperf_set = _pc_tweak("cpu_perf", _SUB_PROC, "36687f9e-e3a5-4dbf-b1dc-15eb381c6863", 0, None, 33, None)
_aspm_get, _aspm_set = _pc_tweak("pcie_aspm", _SUB_PCIE, "ee12f906-d277-404b-b6da-e5fa1a576df5", 0, 0, 1, 2)


# --------------------------------------------------------------------------- BCD (bcdedit)
def _bcd_enum():
    return _run(["bcdedit", "/enum", "{current}"])


def _bcd_value(out, name):
    m = re.search(rf"^\s*{name}\s+(.+?)\s*$", out, re.I | re.M)
    return m.group(1) if m else None


def _dyntick_get():
    rc, out = _bcd_enum()
    if rc != 0:
        return False          # sem administrador não lê
    v = _bcd_value(out, "disabledynamictick")
    return v is not None and not v.lower().startswith("n")    # No / Não / Nein... = continua ligado


def _dyntick_set(on):
    args = ["bcdedit", "/set", "disabledynamictick", "yes"] if on else ["bcdedit", "/deletevalue", "disabledynamictick"]
    rc, out = _run(args)
    if rc != 0 and not on and _dyntick_get() is False:
        return True, ""       # já não existia
    return (rc == 0), ("" if rc == 0 else out.strip()[:200])


def _hpet_get():
    rc, out = _bcd_enum()
    if rc != 0:
        return False
    return _bcd_value(out, "useplatformclock") is None


def _hpet_set(on):
    if on:
        rc, out = _bcd_enum()
        existed = rc == 0 and _bcd_value(out, "useplatformclock") is not None
        if not existed:
            return rc == 0, ("" if rc == 0 else out.strip()[:200])
        tweakstore.put_once("hpet", {"removed": True})
        rc, out = _run(["bcdedit", "/deletevalue", "useplatformclock"])
        return (rc == 0), ("" if rc == 0 else out.strip()[:200])
    if not (tweakstore.get("hpet") or {}).get("removed"):
        return True, ""       # o app não removeu nada, então não tem o que recolocar
    rc, out = _run(["bcdedit", "/set", "useplatformclock", "true"])
    if rc == 0:
        tweakstore.drop("hpet")
    return (rc == 0), ("" if rc == 0 else out.strip()[:200])


# --------------------------------------------------------------------------- integridade de memória (HVCI)
_HVCI = r"SYSTEM\CurrentControlSet\Control\DeviceGuard\Scenarios\HypervisorEnforcedCodeIntegrity"
_DG_POLICY = r"SOFTWARE\Policies\Microsoft\Windows\DeviceGuard"


def _hvci_running():
    raw = bk.ps("try { @((Get-CimInstance -Namespace root\\Microsoft\\Windows\\DeviceGuard -ClassName Win32_DeviceGuard "
                "-ErrorAction Stop).SecurityServicesRunning) -join ',' } catch { 'ERR' }", timeout=60).strip()
    if raw == "ERR":
        return None
    return "2" in raw.split(",")


def _hvci_get():
    e = _read(HKLM, _HVCI, "Enabled")
    if e is not None:
        return e == 0
    return _hvci_running() is False


def _hvci_set(on):
    if on:
        locked = _read(HKLM, _HVCI, "Locked") == 1
        policy = any(_read(HKLM, _DG_POLICY, n) is not None for n in ("HypervisorEnforcedCodeIntegrity", "EnableVirtualizationBasedSecurity"))
        if locked or policy:
            return False, ("Está travado por política/UEFI; desligue em Segurança do Windows > Isolamento de núcleo")
    try:
        _write(HKLM, _HVCI, "Enabled", DWORD, 0 if on else 1)
        return True, ""
    except OSError as e:
        return False, str(e)[:200]


# --------------------------------------------------------------------------- GPU: MSI e afinidade de interrupção
_gpu_cache = [0.0, []]


def _gpu_ids():
    """InstanceId das placas de vídeo PCI presentes (cache curto: a varredura chama isto 2 vezes)."""
    if time.time() - _gpu_cache[0] < 20:
        return _gpu_cache[1]
    raw = _pread("gpu", _GPU_PS)
    ids = [ln.strip() for ln in raw.splitlines() if ln.strip().upper().startswith("PCI\\")]
    _gpu_cache[0], _gpu_cache[1] = time.time(), ids
    return ids


def _intr(iid, sub):
    return rf"SYSTEM\CurrentControlSet\Enum\{iid}\Device Parameters\Interrupt Management\{sub}"


_MSI = "MessageSignaledInterruptProperties"


def _msi_get():
    ids = _gpu_ids()
    if not ids:
        return None
    return all(_read(HKLM, _intr(i, _MSI), "MSISupported") == 1 for i in ids)


def _msi_set(on):
    ids = _gpu_ids()
    if not ids:
        return False, "Não achei placa de vídeo PCI."
    try:
        if on:
            tweakstore.put_once("gpu_msi", {i: _read(HKLM, _intr(i, _MSI), "MSISupported") for i in ids})
            for i in ids:
                _write(HKLM, _intr(i, _MSI), "MSISupported", DWORD, 1)
        else:
            prev = tweakstore.get("gpu_msi") or {}
            for i in ids:
                v = prev.get(i)
                if v is None:
                    _delete(HKLM, _intr(i, _MSI), "MSISupported")
                else:
                    _write(HKLM, _intr(i, _MSI), "MSISupported", DWORD, int(v))
            tweakstore.drop("gpu_msi")
        return True, ""
    except OSError as e:
        return False, str(e)[:200]


_AFF = "Affinity Policy"


def _aff_mask():
    return (2 if (os.cpu_count() or 1) >= 4 else 1).to_bytes(8, "little")


def _aff_get():
    ids = _gpu_ids()
    if not ids:
        return None
    mask = _aff_mask()
    return all(_read(HKLM, _intr(i, _AFF), "DevicePolicy") == 4 and _read(HKLM, _intr(i, _AFF), "AssignmentSetOverride") == mask
               for i in ids)


def _aff_set(on):
    ids = _gpu_ids()
    if not ids:
        return False, "Não achei placa de vídeo PCI."
    try:
        for i in ids:
            if on:
                _write(HKLM, _intr(i, _AFF), "DevicePolicy", DWORD, 4)
                _write(HKLM, _intr(i, _AFF), "AssignmentSetOverride", winreg.REG_BINARY, _aff_mask())
            else:
                _delete(HKLM, _intr(i, _AFF), "DevicePolicy")
                _delete(HKLM, _intr(i, _AFF), "AssignmentSetOverride")
        return True, ""
    except OSError as e:
        return False, str(e)[:200]


# --------------------------------------------------------------------------- jogos em janela (preserva o resto da string)
_DXG = r"Software\Microsoft\DirectX\UserGpuPreferences"


def _dx_pairs():
    raw = _read(HKCU, _DXG, "DirectXUserGlobalSettings")
    pairs = []
    for part in (raw if isinstance(raw, str) else "").split(";"):
        if part.strip():
            k, _, v = part.partition("=")
            pairs.append((k.strip(), v.strip()))
    return pairs


def _windowed_get():
    return ("SwapEffectUpgradeEnable", "1") in _dx_pairs()


def _windowed_set(on):
    pairs = [p for p in _dx_pairs() if p[0] != "SwapEffectUpgradeEnable"]
    if on:
        pairs.append(("SwapEffectUpgradeEnable", "1"))
    try:
        if pairs:
            _write(HKCU, _DXG, "DirectXUserGlobalSettings", SZ, "".join(f"{k}={v};" for k, v in pairs))
        else:
            _delete(HKCU, _DXG, "DirectXUserGlobalSettings")
        return True, ""
    except OSError as e:
        return False, str(e)[:200]


# --------------------------------------------------------------------------- memória e rede (PowerShell / netsh)
def _ps_flag(key, script):
    """Roda um script que devolve ON, OFF, NONE (o recurso não existe) ou outra coisa (falha, ex.: sem admin)."""
    raw = _pread(key, script).strip().splitlines()
    word = raw[-1].strip() if raw else ""
    return {"ON": True, "OFF": False, "NONE": None}.get(word, False)


def _ps_ok(out):
    out = out.strip()
    return (out.endswith("OK"), "" if out.endswith("OK") else out.split("|", 1)[-1][:200])


def _memcomp_get():
    return _ps_flag("memcomp", _MEMCOMP_PS)


def _memcomp_set(on):
    verb = "Disable" if on else "Enable"
    return _ps_ok(bk.ps(f"try {{ {verb}-MMAgent -MemoryCompression -ErrorAction Stop; 'OK' }} catch {{ 'FAIL|' + $_.Exception.Message }}",
                        timeout=60))


def _ipv6_get():
    return _ps_flag("ipv6", _IPV6_PS)


def _ipv6_set(on):
    verb = "Disable" if on else "Enable"
    return _ps_ok(bk.ps("try { Get-NetAdapter -Physical | ForEach-Object { "
                        f"{verb}-NetAdapterBinding -Name $_.Name -ComponentID ms_tcpip6 -ErrorAction Stop }}; 'OK' }} "
                        "catch { 'FAIL|' + $_.Exception.Message }", timeout=90))


def _rsc_get():
    return _ps_flag("rsc", _RSC_PS)


def _rsc_set(on):
    val = "Enabled" if on else "Disabled"
    return _ps_ok(bk.ps(f"try {{ Set-NetOffloadGlobalSetting -ReceiveSegmentCoalescing {val} -ErrorAction Stop; 'OK' }} "
                        "catch { 'FAIL|' + $_.Exception.Message }", timeout=60))


_TCP_LEVELS = ("disabled", "highlyrestricted", "restricted", "normal", "experimental")


def _tcp_level():
    """Nível atual do Auto-Tuning em minúsculas (os valores do netsh não mudam com o idioma), ou None."""
    rc, out = _run(["netsh", "int", "tcp", "show", "global"])
    if rc == 0:
        rows = [ln.rsplit(":", 1)[-1].strip().lower() for ln in out.splitlines() if ":" in ln]
        if len(rows) >= 2 and rows[1] in _TCP_LEVELS:     # a 2ª linha é sempre o Auto-Tuning, em qualquer idioma
            return rows[1]
    raw = bk.ps("try { (Get-NetTCPSetting -SettingName Internet -ErrorAction Stop).AutoTuningLevelLocal } catch { '' }",
                timeout=60).strip().lower()
    return raw if raw in _TCP_LEVELS else None


def _tcp_get():
    lvl = _tcp_level()
    return None if lvl is None else lvl == "normal"


def _tcp_set(on):
    if on:
        lvl = _tcp_level()
        if lvl and lvl != "normal":
            tweakstore.put_once("tcp_autotune", lvl)
        rc, out = _run(["netsh", "int", "tcp", "set", "global", "autotuninglevel=normal"])
        return (rc == 0), ("" if rc == 0 else out.strip()[:200])
    prev = tweakstore.get("tcp_autotune")
    if prev not in _TCP_LEVELS or prev == "normal":
        return True, ""       # não havia nada guardado: Normal já era o valor do PC
    rc, out = _run(["netsh", "int", "tcp", "set", "global", f"autotuninglevel={prev}"])
    if rc == 0:
        tweakstore.drop("tcp_autotune")
    return (rc == 0), ("" if rc == 0 else out.strip()[:200])


# --- Nagle (TcpAckFrequency / TCPNoDelay nas interfaces com IP)
_IFACES = r"SYSTEM\CurrentControlSet\Services\Tcpip\Parameters\Interfaces"


def _nagle_paths():
    out = []
    try:
        with winreg.OpenKey(HKLM, _IFACES, 0, winreg.KEY_READ | _VIEW) as k:
            n = winreg.QueryInfoKey(k)[0]
            guids = [winreg.EnumKey(k, i) for i in range(n)]
    except OSError:
        return out
    for g in guids:
        p = _IFACES + "\\" + g
        ips = [_read(HKLM, p, "DhcpIPAddress"), _read(HKLM, p, "IPAddress")]
        flat = []
        for v in ips:
            flat += v if isinstance(v, list) else [v]
        if any(isinstance(x, str) and x.strip() and x.strip() != "0.0.0.0" for x in flat):
            out.append(p)
    return out


def _nagle_get():
    paths = _nagle_paths()
    if not paths:
        return None
    return all(_read(HKLM, p, "TcpAckFrequency") == 1 and _read(HKLM, p, "TCPNoDelay") == 1 for p in paths)


def _nagle_set(on):
    try:
        for p in _nagle_paths():
            for n in ("TcpAckFrequency", "TCPNoDelay"):
                if on:
                    _write(HKLM, p, n, DWORD, 1)
                else:
                    _delete(HKLM, p, n)
        return True, ""
    except OSError as e:
        return False, str(e)[:200]


def _p2p_get():
    import netopt
    return bool(netopt.delivery_state()["p2p_off"])


def _p2p_set(on):
    import netopt
    return netopt.delivery_set(p2p_off=bool(on))


def _ram_gb():
    import psutil
    return psutil.virtual_memory().total / 1024 ** 3


def _never():
    return False


def _ram_enough():
    import psutil
    return psutil.virtual_memory().total >= 15.5 * 1024 ** 3


# --------------------------------------------------------------------------- lista
KERNEL = r"SYSTEM\CurrentControlSet\Control\Session Manager\kernel"
MEMMAN = r"SYSTEM\CurrentControlSet\Control\Session Manager\Memory Management"
ENV = r"SYSTEM\CurrentControlSet\Control\Session Manager\Environment"
CV = r"SOFTWARE\Microsoft\Windows\CurrentVersion"
GFX = r"SYSTEM\CurrentControlSet\Control\GraphicsDrivers"
MMPROF = r"SOFTWARE\Microsoft\Windows NT\CurrentVersion\Multimedia\SystemProfile"
DATACOL = r"SOFTWARE\Policies\Microsoft\Windows\DataCollection"
_PERF = r"SYSTEM\CurrentControlSet\Services\{}\Performance"

_TEL, _PROG, _GAMES, _GPU, _STO, _NET = ("Telemetria e anúncios", "Programas instalados", "Jogos", "GPU", "Armazenamento", "Rede")

REG_TWEAKS = [
    # ---- Privacidade: telemetria e anúncios
    RegTweak("tailored", _TEL, "Desativar experiências personalizadas",
             "O Windows para de usar seus dados de diagnóstico para sugerir dicas e anúncios sob medida.",
             "Grava TailoredExperiencesWithDiagnosticDataEnabled=0 na sua conta (HKCU).",
             "Quase nenhum risco. Você deixa de ver dicas personalizadas do Windows.",
             [(HKCU, CV + r"\Privacy", "TailoredExperiencesWithDiagnosticDataEnabled", DWORD, 0, 1)], screen="privacy"),
    RegTweak("census", _TEL, "Desativar o Device Census",
             "O Windows para de rodar a tarefa que coleta dados do seu equipamento.",
             "Desativa as tarefas agendadas 'Device' e 'Device User' em Microsoft\\Windows\\Device Information.",
             "Quase nenhum risco. Algumas atualizações do Windows podem religar a tarefa. Se o Windows negar a mudança, o app avisa.",
             getter=_census_get, setter=_census_set, screen="privacy"),
    RegTweak("telem_policy", _TEL, "Reduzir a telemetria para o mínimo (política)",
             "Pede ao Windows que envie só o mínimo de dados de diagnóstico para a Microsoft.",
             "Grava AllowTelemetry=0 em HKLM\\SOFTWARE\\Policies\\Microsoft\\Windows\\DataCollection.",
             "Quase nenhum risco. No Windows Home e Pro o valor vale como o nível mínimo, 'Obrigatório' (só no Enterprise "
             "chega a desligar de vez). O Hub de Feedback e o programa Insider podem parar de funcionar direito.",
             [(HKLM, DATACOL, "AllowTelemetry", DWORD, 0, None)], screen="privacy"),
    RegTweak("feedback", _TEL, "Desativar pedidos de feedback do Windows",
             "Some a janelinha 'O que você achou do Windows?' que aparece de tempos em tempos.",
             "Grava NumberOfSIUFInPeriod=0 (sua conta) e DoNotShowFeedbackNotifications=1 (HKLM, política DataCollection).",
             "Nenhum risco. Você deixa de ser convidado a dar opinião sobre o Windows.",
             [(HKCU, r"Software\Microsoft\Siuf\Rules", "NumberOfSIUFInPeriod", DWORD, 0, None),
              (HKLM, DATACOL, "DoNotShowFeedbackNotifications", DWORD, 1, None)], screen="privacy"),
    RegTweak("input_collect", _TEL, "Parar a coleta do que você digita e fala",
             "O Windows deixa de guardar amostras da sua escrita, de contatos e de voz para 'personalizar' sugestões.",
             "Grava RestrictImplicitTextCollection=1, RestrictImplicitInkCollection=1, HarvestContacts=0, "
             "AcceptedPrivacyPolicy=0 e HasAccepted=0 na sua conta (HKCU).",
             "Quase nenhum risco. A previsão de texto e o ditado por voz online podem ficar menos precisos. "
             "Ao desfazer, os valores são apagados e o Windows volta ao padrão dele.",
             [(HKCU, r"Software\Microsoft\InputPersonalization", "RestrictImplicitTextCollection", DWORD, 1, None),
              (HKCU, r"Software\Microsoft\InputPersonalization", "RestrictImplicitInkCollection", DWORD, 1, None),
              (HKCU, r"Software\Microsoft\InputPersonalization\TrainedDataStore", "HarvestContacts", DWORD, 0, None),
              (HKCU, r"Software\Microsoft\Personalization\Settings", "AcceptedPrivacyPolicy", DWORD, 0, None),
              (HKCU, r"Software\Microsoft\Speech_OneCore\Settings\OnlineSpeechPrivacy", "HasAccepted", DWORD, 0, None)],
             screen="privacy"),
    RegTweak("wpbt", _TEL, "Bloquear programas que o fabricante injeta no boot (WPBT)",
             "Impede que a BIOS do PC instale programas do fabricante no Windows toda vez que ele liga.",
             "Grava DisableWpbtExecution=1 em HKLM\\SYSTEM\\CurrentControlSet\\Control\\Session Manager.",
             "Alguns notebooks usam isso para um recurso do fabricante (por exemplo, o software de antirroubo). "
             "Se algum recurso do fabricante parar, desfaça. Precisa reiniciar o PC.",
             [(HKLM, r"SYSTEM\CurrentControlSet\Control\Session Manager", "DisableWpbtExecution", DWORD, 1, None)],
             reboot=True, screen="privacy"),
    # ---- Privacidade: programas instalados
    RegTweak("office_telem", _PROG, "Desativar telemetria do Office",
             "O Office para de enviar dados de uso e diagnóstico para a Microsoft.",
             "Grava as chaves de política DisableTelemetry e sendtelemetry do Office na sua conta (HKCU).",
             "Quase nenhum risco. Pode reduzir recursos de 'melhorias conectadas' do Office. Só vale se você usa Office.",
             [(HKCU, r"Software\Microsoft\Office\Common\ClientTelemetry", "DisableTelemetry", DWORD, 1, None),
              (HKCU, r"Software\Policies\Microsoft\office\common\clienttelemetry", "sendtelemetry", DWORD, 3, None)],
             screen="privacy"),
    RegTweak("nvidia_telem", _PROG, "Desativar telemetria da NVIDIA",
             "O painel da NVIDIA para de enviar dados de uso.",
             "Grava OptInOrOutPreference=0 em HKLM\\SOFTWARE\\NVIDIA Corporation\\NvControlPanel2\\Client.",
             "Quase nenhum risco. Um driver novo pode religar isso.",
             getter=_nvidia_get, setter=_nvidia_set, screen="privacy"),
    RegTweak("ps7_telem", _PROG, "Desativar telemetria do PowerShell 7",
             "O PowerShell 7 para de enviar dados de uso.",
             "Cria a variável de ambiente do sistema POWERSHELL_TELEMETRY_OPTOUT=1.",
             "Nenhum risco. Vale mesmo sem o PowerShell 7 instalado (fica pronto se instalar). Programas abertos só leem depois de reabrir.",
             [(HKLM, ENV, "POWERSHELL_TELEMETRY_OPTOUT", SZ, "1", None)], screen="privacy"),
    # ---- Privacidade: Explorer
    RegTweak("settings_home", "Explorer e barra de tarefas", "Esconder a página Início do app Configurações",
             "Tira a página 'Início' do Configurações, que mostra sugestões e anúncios da Microsoft.",
             "Grava SettingsPageVisibility=hide:home em HKLM\\SOFTWARE\\Microsoft\\Windows\\CurrentVersion\\Policies\\Explorer.",
             "Nenhum risco para o PC. Essa política é documentada para Windows Pro, Enterprise e Education; "
             "no Home pode não fazer efeito.",
             [(HKLM, CV + r"\Policies\Explorer", "SettingsPageVisibility", SZ, "hide:home", None)], screen="privacy"),
    # ---- Jogos e GPU
    RegTweak("gb_welcome", _GAMES, "Desativar o painel de boas-vindas da Game Bar",
             "Some a janelinha 'Pressione Win+G para abrir a Game Bar' que aparece ao abrir jogos.",
             "Grava ShowStartupPanel=0 em HKCU\\Software\\Microsoft\\GameBar.",
             "Nenhum risco. A Game Bar continua abrindo com Win+G.",
             [(HKCU, r"Software\Microsoft\GameBar", "ShowStartupPanel", DWORD, 0, None)], screen="fps"),
    RegTweak("gamemode", _GAMES, "Ativar o Modo Jogo",
             "O Windows dá prioridade ao jogo e segura tarefas de segundo plano (como atualizações) enquanto você joga.",
             "Grava AllowAutoGameMode=1 e AutoGameModeEnabled=1 em HKCU\\Software\\Microsoft\\GameBar.",
             "Em casos raros o Modo Jogo causa engasgos em alguns jogos. Se acontecer, clique em Desfazer neste ajuste.",
             [(HKCU, r"Software\Microsoft\GameBar", "AllowAutoGameMode", DWORD, 1, None),
              (HKCU, r"Software\Microsoft\GameBar", "AutoGameModeEnabled", DWORD, 1, None)], screen="fps"),
    RegTweak("windowed", _GAMES, "Otimizações para jogos em janela",
             "Jogos em janela ou sem borda usam o modo mais rápido de apresentar imagem (menos atraso).",
             "Liga SwapEffectUpgradeEnable=1 dentro de DirectXUserGlobalSettings, em HKCU\\Software\\Microsoft\\DirectX\\UserGpuPreferences. "
             "Os outros valores dessa linha (como o HDR automático) ficam como estão.",
             "Só afeta jogos DirectX 10/11 em janela. Raro, mas um jogo antigo pode ter falhas de imagem.",
             getter=_windowed_get, setter=_windowed_set, screen="fps"),
    RegTweak("hags", _GPU, "Agendamento de GPU acelerado por hardware (HAGS)",
             "A placa de vídeo organiza a própria fila de trabalho, o que pode reduzir o atraso em alguns jogos.",
             "Grava HwSchMode=2 em HKLM\\SYSTEM\\CurrentControlSet\\Control\\GraphicsDrivers.",
             "Depende da placa e do driver: em alguns PCs ajuda, em outros causa engasgos ou travadas. Se piorar, desfaça. "
             "Precisa reiniciar o PC.",
             [(HKLM, GFX, "HwSchMode", DWORD, 2, 1)], reboot=True, screen="fps", risk="medio"),
    RegTweak("game_prio", _GAMES, "Dar prioridade de jogo ao sistema",
             "Jogos ganham mais prioridade de CPU e de GPU frente aos programas de segundo plano.",
             "Em HKLM\\SOFTWARE\\Microsoft\\Windows NT\\CurrentVersion\\Multimedia\\SystemProfile\\Tasks\\Games grava "
             "GPU Priority=8, Priority=6, Scheduling Category=High e SFIO Priority=High.",
             "O efeito é pequeno e varia de jogo para jogo. Programas em segundo plano (gravação, streaming, downloads) "
             "podem ficar mais lentos enquanto você joga. Ao desfazer, volta aos valores padrão do Windows.",
             [(HKLM, MMPROF + r"\Tasks\Games", "GPU Priority", DWORD, 8, 8),
              (HKLM, MMPROF + r"\Tasks\Games", "Priority", DWORD, 6, 2),
              (HKLM, MMPROF + r"\Tasks\Games", "Scheduling Category", SZ, "High", "Medium"),
              (HKLM, MMPROF + r"\Tasks\Games", "SFIO Priority", SZ, "High", "Normal")], screen="fps", risk="medio"),
    RegTweak("tdr", _GPU, "Dar mais tempo à placa de vídeo antes do Windows resetá-la (TDR)",
             "Evita que o driver de vídeo seja reiniciado (tela preta rápida) quando a GPU demora a responder.",
             "Grava TdrDelay=10 (o padrão é 2 segundos) em HKLM\\SYSTEM\\CurrentControlSet\\Control\\GraphicsDrivers.",
             "Se a placa travar de verdade, a tela fica congelada até 10 segundos antes de o Windows tentar recuperar. "
             "Só vale se você vê a tela apagar e voltar em jogos. Precisa reiniciar o PC.",
             [(HKLM, GFX, "TdrDelay", DWORD, 10, None)], reboot=True, screen="fps", risk="medio"),
    RegTweak("mpo", _GPU, "Desativar sobreposição de camadas (MPO)",
             "Resolve tremidas, tela preta e piscadas em alguns jogos e drivers de vídeo.",
             "Grava OverlayTestMode=5 em HKLM\\SOFTWARE\\Microsoft\\Windows\\Dwm.",
             "Pode aumentar um pouco o uso da GPU ao tocar vídeo. Só vale se você tem esses sintomas. Precisa reiniciar o PC.",
             [(HKLM, r"SOFTWARE\Microsoft\Windows\Dwm", "OverlayTestMode", DWORD, 5, None)], reboot=True, screen="fps",
             auto_if=_never),                  # só para quem tem os sintomas: nunca no "Otimizar tudo"
    RegTweak("gpu_msi", _GPU, "Interrupções por mensagem (MSI) na placa de vídeo",
             "A placa de vídeo avisa a CPU de um jeito mais moderno e leve, o que pode reduzir engasgos.",
             "Grava MSISupported=1 em Interrupt Management\\MessageSignaledInterruptProperties de cada placa de vídeo PCI "
             "(HKLM\\SYSTEM\\CurrentControlSet\\Enum). O valor que estava antes fica guardado para desfazer.",
             "A maioria das placas modernas já usa MSI. Em driver ou placa que não lida bem com isso, pode dar tela preta ou "
             "travar ao ligar. Se o PC não subir direito, entre no Modo de Segurança e desfaça. Precisa reiniciar o PC.",
             getter=_msi_get, setter=_msi_set, reboot=True, screen="fps", risk="medio"),
    RegTweak("gpu_affinity", _GPU, "Fixar as interrupções da placa de vídeo em um núcleo",
             "As interrupções da placa de vídeo passam a ser tratadas sempre pelo mesmo núcleo da CPU.",
             "Grava DevicePolicy=4 e AssignmentSetOverride (um núcleo lógico) em Interrupt Management\\Affinity Policy "
             "de cada placa de vídeo PCI. Desfazer apaga os dois valores.",
             "O ganho depende do PC e muitas vezes é nenhum. Um núcleo sobrecarregado pode causar engasgos. "
             "Precisa reiniciar o PC.",
             getter=_aff_get, setter=_aff_set, reboot=True, screen="fps", risk="medio"),
    # ---- Armazenamento
    RegTweak("lastaccess", _STO, "Desativar 'último acesso' do NTFS",
             "O Windows deixa de gravar a data do último acesso a cada arquivo lido. Menos escrita no disco.",
             "Roda: fsutil behavior set disablelastaccess 1.",
             "Alguns programas de backup e de limpeza que olham 'último acesso' deixam de enxergar essa data. Vale a partir do próximo uso.",
             getter=_lastaccess_get, setter=_lastaccess_set, screen="storage"),
    RegTweak("ntfsmem", _STO, "Ampliar o cache de metadados do NTFS",
             "O Windows guarda mais informação das pastas na RAM. Ajuda em disco com muitos arquivos.",
             "Roda: fsutil behavior set memoryusage 2.",
             "Usa um pouco mais de memória do sistema. Em PC com 4 GB de RAM ou menos, não compensa.",
             getter=_memusage_get, setter=_memusage_set, reboot=True, screen="storage",
             auto_if=lambda: _ram_gb() > 4.5),
    RegTweak("prefetch", _STO, "Desativar o Prefetch",
             "O Windows deixa de gravar o histórico de programas abertos para carregá-los mais rápido da próxima vez.",
             "Grava EnablePrefetcher=0 em HKLM\\SYSTEM\\CurrentControlSet\\Control\\Session Manager\\Memory Management\\PrefetchParameters.",
             "Em SSD o ganho é pequeno. Programas e o boot podem demorar um pouco mais na primeira abertura.",
             [(HKLM, MEMMAN + r"\PrefetchParameters", "EnablePrefetcher", DWORD, 0, 3)],
             hdd_warning="Em HD, desligar o Prefetch deixa o boot e a abertura de programas mais lentos.",
             screen="storage", risk="medio"),
    RegTweak("no8dot3", _STO, "Parar de criar nomes curtos 8.3 nos arquivos",
             "O NTFS deixa de criar um segundo nome curto (como PROGRA~1) para cada arquivo novo. Menos trabalho no disco.",
             "Grava NtfsDisable8dot3NameCreation=1 em HKLM\\SYSTEM\\CurrentControlSet\\Control\\FileSystem.",
             "Instaladores e programas muito antigos (de 16 bits) podem não achar seus arquivos. Vale só para arquivos criados "
             "depois da mudança; os nomes curtos que já existem continuam.",
             [(HKLM, r"SYSTEM\CurrentControlSet\Control\FileSystem", "NtfsDisable8dot3NameCreation", DWORD, 1, 2)],
             screen="storage", risk="medio"),
    # ---- Memória
    RegTweak("paging_exec", "Memória", "Manter o núcleo do Windows sempre na RAM",
             "O Windows deixa de mandar o próprio núcleo e os drivers para o arquivo de paginação.",
             "Grava DisablePagingExecutive=1 em HKLM\\SYSTEM\\CurrentControlSet\\Control\\Session Manager\\Memory Management.",
             "Usa um pouco mais de RAM fixa. Só vale em PC com bastante memória (16 GB ou mais). Precisa reiniciar o PC.",
             [(HKLM, MEMMAN, "DisablePagingExecutive", DWORD, 1, 0)], reboot=True, screen="mem",
             auto_if=_ram_enough),
    RegTweak("mem_compress", "Memória", "Desativar a compressão de memória",
             "O Windows deixa de comprimir a memória quase cheia. Gasta menos CPU em PC com RAM sobrando.",
             "Roda: Disable-MMAgent -MemoryCompression.",
             "Só aparece em PC com 16 GB de RAM ou mais. Se a RAM encher, o PC passa a usar mais o disco e pode engasgar. "
             "Precisa reiniciar o PC.",
             getter=_memcomp_get, setter=_memcomp_set, reboot=True, screen="mem", risk="medio", only_if=_ram_enough),
    # ---- Rede
    RegTweak("nic_power", _NET, "Desativar economia de energia da placa de rede",
             "O Windows deixa de desligar a placa de rede para poupar energia.",
             "Desliga 'Permitir que o computador desligue este dispositivo' nas placas de rede físicas.",
             "Em notebook gasta um pouco mais de bateria. Em Wi-Fi, a conexão pode piscar um instante ao aplicar.",
             getter=_nic_get, setter=_nic_set, screen="net"),
    RegTweak("net_throttle", _NET, "Tirar o limite de rede para multimídia",
             "O Windows deixa de limitar pacotes de rede enquanto toca áudio e vídeo ou roda jogos.",
             "Grava NetworkThrottlingIndex=0xFFFFFFFF em HKLM\\SOFTWARE\\Microsoft\\Windows NT\\CurrentVersion\\Multimedia\\SystemProfile.",
             "O efeito é pequeno e só aparece em alguns PCs. Pode usar um pouco mais de CPU com internet muito rápida. "
             "Ao desfazer, volta ao padrão do Windows (10).",
             [(HKLM, MMPROF, "NetworkThrottlingIndex", DWORD, 0xFFFFFFFF, 10)], screen="net"),
    RegTweak("do_p2p", _NET, "Desativar P2P do Windows Update",
             "O Windows deixa de enviar pedaços de atualização para outros PCs pela sua internet.",
             "Grava DODownloadMode=0 em HKLM\\SOFTWARE\\Policies\\Microsoft\\Windows\\DeliveryOptimization (a mesma opção da tela Rede).",
             "Quase nenhum risco. As atualizações vêm só dos servidores da Microsoft, o que pode ser um pouco mais lento em rede com vários PCs.",
             getter=_p2p_get, setter=_p2p_set, screen="net"),
    RegTweak("ipv6_off", _NET, "Desativar o IPv6 nas placas de rede",
             "Desliga o protocolo IPv6 nas placas físicas. Em algumas redes isso evita lentidão ao abrir sites.",
             "Roda: Disable-NetAdapterBinding -ComponentID ms_tcpip6 nas placas de rede físicas.",
             "Sites e serviços que só funcionam em IPv6 deixam de abrir, e alguns recursos da Microsoft podem reclamar. "
             "A conexão pode piscar ao aplicar.",
             getter=_ipv6_get, setter=_ipv6_set, screen="net", risk="medio"),
    RegTweak("tcp_autotune", _NET, "Otimizar TCP Auto-Tuning",
             "Deixa o Windows ajustar sozinho o tamanho da janela de recepção, o que ajuda em downloads rápidos.",
             "Roda: netsh int tcp set global autotuninglevel=normal. O valor que estava antes fica guardado para desfazer.",
             "Quase nenhum risco, é o padrão do Windows. Alguns roteadores muito antigos ficam lentos com isso; se ficar, desfaça.",
             getter=_tcp_get, setter=_tcp_set, screen="net"),
    RegTweak("rsc", _NET, "Ativar Receive Segment Coalescing (RSC)",
             "A placa de rede junta pacotes recebidos antes de entregar ao Windows: menos trabalho para a CPU em downloads.",
             "Roda: Set-NetOffloadGlobalSetting -ReceiveSegmentCoalescing Enabled (vale para as placas que suportam).",
             "Quase nenhum risco. Em raros drivers de rede antigos pode aumentar um pouco o ping; se notar, clique em Desfazer neste ajuste.",
             getter=_rsc_get, setter=_rsc_set, screen="net"),
    RegTweak("nagle", _NET, "Desativar o algoritmo de Nagle (menos atraso)",
             "Os dados de jogos e de programas online saem na hora, sem esperar para juntar pacotes pequenos.",
             "Grava TcpAckFrequency=1 e TCPNoDelay=1 nas interfaces de rede que têm IP, em "
             "HKLM\\SYSTEM\\CurrentControlSet\\Services\\Tcpip\\Parameters\\Interfaces.",
             "Reduz o atraso em alguns jogos, mas manda mais pacotes pequenos. Em Wi-Fi ruim pode piorar. "
             "Se trocar de rede ou de placa, aplique de novo. Precisa reiniciar o PC.",
             getter=_nagle_get, setter=_nagle_set, reboot=True, screen="net", risk="medio"),
    # ---- Timer, mouse e teclado
    RegTweak("timer", "Timer e kernel", "Timer de alta resolução para todo o sistema",
             "Deixa o relógio do Windows mais fino para todos os programas, o que ajuda a resposta do mouse e do teclado em jogos.",
             "Grava GlobalTimerResolutionRequests=1 em HKLM\\SYSTEM\\CurrentControlSet\\Control\\Session Manager\\kernel.",
             "Gasta um pouco mais de CPU e de bateria. Só tem efeito no Windows 11 / 10 recente. Precisa reiniciar o PC.",
             [(HKLM, KERNEL, "GlobalTimerResolutionRequests", DWORD, 1, None)], reboot=True, screen="input"),
    RegTweak("dyntick", "Timer e kernel", "Desativar o 'dynamic tick' do timer",
             "O relógio do Windows deixa de pular ciclos para poupar energia. Pode deixar a resposta mais constante.",
             "Roda: bcdedit /set disabledynamictick yes. Desfazer roda bcdedit /deletevalue disabledynamictick.",
             "Gasta mais energia e mais bateria. O ganho é pequeno e depende do PC. Mexe nas opções de boot do Windows. "
             "Precisa reiniciar o PC.",
             getter=_dyntick_get, setter=_dyntick_set, reboot=True, screen="input", risk="medio"),
    RegTweak("hpet", "Timer e kernel", "Remover o HPET forçado no boot",
             "Tira da configuração de boot a ordem que obriga o Windows a usar o relógio HPET, que é mais lento.",
             "Roda: bcdedit /deletevalue useplatformclock. Desfazer só recoloca a ordem se o app a removeu.",
             "Se o PC não tem essa ordem (o normal), nada muda e este ajuste já aparece como aplicado. Mexe nas opções de boot "
             "do Windows. Precisa reiniciar o PC.",
             getter=_hpet_get, setter=_hpet_set, reboot=True, screen="input", risk="medio"),
    RegTweak("input_queue", "Mouse e teclado", "Fila de dados do mouse e do teclado em 20 (ajuste antigo)",
             "Ajuste antigo que diminuía a fila do mouse e do teclado (o padrão do Windows é 100). Desligue para voltar ao padrão.",
             "Grava MouseDataQueueSize=20 em Services\\mouclass\\Parameters e KeyboardDataQueueSize=20 em Services\\kbdclass\\Parameters (HKLM).",
             "O ganho é pequeno. Se o mouse ou o teclado se comportarem de forma estranha depois, desfaça (apaga os dois valores). "
             "Precisa reiniciar o PC.",
             [(HKLM, r"SYSTEM\CurrentControlSet\Services\mouclass\Parameters", "MouseDataQueueSize", DWORD, 20, None),
              (HKLM, r"SYSTEM\CurrentControlSet\Services\kbdclass\Parameters", "KeyboardDataQueueSize", DWORD, 20, None)],
             # legacy: o padrão do Windows é 100, então gravar 20 DIMINUI a fila (mouse de 1000 Hz pode perder
             # movimentos). Só aparece para quem já ligou, para desfazer.
             reboot=True, screen="input", risk="medio", legacy=True),
    # ---- Energia
    RegTweak("usb_suspend", "Energia", "Desativar suspensão seletiva de USB",
             "O Windows deixa de 'adormecer' portas USB paradas. Evita mouse e teclado atrasando para acordar.",
             "No plano de energia ativo, põe 'Configuração de suspensão seletiva de USB' em Desabilitado (bateria e tomada).",
             "Em notebook gasta um pouco mais de bateria. Vale só para o plano ativo; se trocar de plano, aplique de novo.",
             getter=_usb_get, setter=_usb_set, screen="system"),
    RegTweak("pcie_aspm", "Energia", "Desativar a economia de energia do PCI Express (ASPM)",
             "As conexões da placa de vídeo e do SSD deixam de entrar em modo econômico, o que evita pequenos atrasos ao acordar.",
             "No plano de energia ativo, põe 'Gerenciamento de energia do estado da conexão' em Desligado (bateria e tomada). "
             "O valor que estava antes fica guardado para desfazer.",
             "Em notebook gasta mais bateria e esquenta um pouco mais. Vale só para o plano ativo; se trocar de plano, aplique de novo.",
             getter=_aspm_get, setter=_aspm_set, screen="system"),
    # ---- CPU e kernel
    RegTweak("bsod_info", "CPU e kernel", "Mostrar os detalhes na tela azul",
             "Na tela azul aparecem o código e os parâmetros do erro, para descobrir a causa.",
             "Grava DisplayParameters=1 em HKLM\\SYSTEM\\CurrentControlSet\\Control\\CrashControl.",
             "Nenhum: só muda o texto da tela azul. Vale depois de reiniciar o PC.",
             [(HKLM, r"SYSTEM\CurrentControlSet\Control\CrashControl", "DisplayParameters", DWORD, 1, None)],
             reboot=True, screen="system", auto_if=_never),
    RegTweak("throttle", "CPU e kernel", "Desativar o Power Throttling",
             "O Windows deixa de reduzir a velocidade da CPU para programas em segundo plano.",
             "Grava PowerThrottlingOff=1 em HKLM\\SYSTEM\\CurrentControlSet\\Control\\Power\\PowerThrottling.",
             "Gasta mais bateria e esquenta mais em notebook. Programas em segundo plano passam a competir de igual com o jogo.",
             [(HKLM, r"SYSTEM\CurrentControlSet\Control\Power\PowerThrottling", "PowerThrottlingOff", DWORD, 1, None)],
             screen="system"),
    RegTweak("core_park", "CPU e kernel", "Desativar o 'core parking' (núcleos adormecidos)",
             "O Windows deixa de pôr núcleos da CPU para dormir, então todos ficam prontos na hora.",
             "No plano de energia ativo, põe 'Mínimo de núcleos ativos' em 100% (bateria e tomada). "
             "O valor que estava antes fica guardado para desfazer.",
             "Gasta mais energia e esquenta mais. Em notebook, reduz a bateria. Vale só para o plano ativo. "
             "Se o seu plano não tem essa opção, o ajuste fica indisponível.",
             getter=_corepark_get, setter=_corepark_set, screen="system", risk="medio"),
    RegTweak("cpu_perf", "CPU e kernel", "Priorizar desempenho do processador",
             "A CPU passa a aumentar a velocidade mais depressa quando precisa, em vez de economizar energia.",
             "No plano de energia ativo (tomada), põe 'Preferência de desempenho energético' em 0. "
             "O valor que estava antes fica guardado para desfazer.",
             "Gasta mais energia e esquenta um pouco mais. Só existe em CPUs e planos que expõem essa configuração; "
             "nos outros o ajuste fica indisponível.",
             getter=_cpuperf_get, setter=_cpuperf_set, screen="system"),
    RegTweak("spectre", "CPU e kernel", "Desligar as proteções Spectre e Meltdown",
             "Tira as correções do Windows contra falhas de hardware da CPU. Em CPU mais antiga pode dar uns pontos de FPS.",
             "Grava FeatureSettingsOverride=3 e FeatureSettingsOverrideMask=3 em "
             "HKLM\\SYSTEM\\CurrentControlSet\\Control\\Session Manager\\Memory Management. Desfazer apaga os dois valores.",
             "Remove a proteção contra falhas de hardware da CPU (Spectre e Meltdown): sites e programas maliciosos podem "
             "conseguir ler a memória de outros programas, como senhas. O antivírus pode reclamar. Em CPU nova o ganho é quase zero. "
             "Precisa reiniciar o PC.",
             [(HKLM, MEMMAN, "FeatureSettingsOverride", DWORD, 3, None),
              (HKLM, MEMMAN, "FeatureSettingsOverrideMask", DWORD, 3, None)], reboot=True, screen="system", risk="alto"),
    RegTweak("hvci", "CPU e kernel", "Desligar a Integridade de memória (HVCI)",
             "Desliga a verificação de integridade do núcleo feita por virtualização, que pesa um pouco no desempenho.",
             "Grava Enabled=0 em HKLM\\SYSTEM\\CurrentControlSet\\Control\\DeviceGuard\\Scenarios\\HypervisorEnforcedCodeIntegrity. "
             "Desfazer grava Enabled=1.",
             "Devolve de 2% a 5% de FPS (até 15% em CPU antiga), ao custo da verificação de integridade do núcleo: um driver "
             "malicioso passa a ter mais facilidade de agir. Alguns jogos com anticheat (como Valorant/Vanguard e FACEIT) e o "
             "Windows 11 em PC de empresa podem exigir que fique ligado. Se estiver travado por política ou UEFI, o app avisa. "
             "Precisa reiniciar o PC.",
             getter=_hvci_get, setter=_hvci_set, reboot=True, screen="system", risk="alto"),
    # ---- Desempenho
    RegTweak("perf_counters", "Desempenho e interface", "Desligar os contadores de desempenho",
             "O Windows para de manter os contadores internos que medem uso de CPU, disco e rede.",
             "Grava 'Disable Performance Counters'=1 em HKLM\\SYSTEM\\CurrentControlSet\\Services\\PerfDisk, PerfNet, PerfOS e PerfProc "
             "(chave Performance). Desfazer apaga os valores.",
             "Quebra as medidas de uso do PC: o Gerenciador de Tarefas e o Monitor de Desempenho podem mostrar zero ou vazio, e "
             "overlays de FPS e de temperatura (MSI Afterburner, RTSS) podem parar de mostrar uso de CPU e de disco. "
             "No próprio WebDark, o vigia de temperatura e a leitura do clock da CPU usam esses contadores e param de funcionar. "
             "O ganho de desempenho é mínimo. Precisa reiniciar o PC.",
             [(HKLM, _PERF.format(s), "Disable Performance Counters", DWORD, 1, None)
              for s in ("PerfDisk", "PerfNet", "PerfOS", "PerfProc")], reboot=True, screen="system", risk="alto",
             legacy=True),                     # quebra o vigia e o clock do próprio app: só aparece para desfazer
]


# --------------------------------------------------------------------------- API do módulo
def state(t):
    """True/False se aplicado; None se não existe neste PC. Falta de permissão para ler conta como não aplicado."""
    try:
        return t.getter() if t.getter else _regs_state(t)
    except PermissionError:
        return False
    except Exception:
        return None


_SURGICAL = {"windowed"}     # mexe só num pedaço de um texto: devolver o texto inteiro apagaria mudanças de fora


def apply(t, on):
    """-> (ok, mensagem). Precisa de administrador.
    Ao aplicar, guarda os valores que havia; ao desfazer, volta a eles (o padrão fixo só vale sem nada guardado)."""
    key = "reg:" + t.key
    try:
        if on and t.key not in _SURGICAL:
            with tweakstore.recording(key):
                return t.setter(on) if t.setter else _regs_apply(t, on)
        ok, msg = t.setter(on) if t.setter else _regs_apply(t, on)
        if ok and not on:
            tweakstore.restore(key, _VIEW)
        return ok, msg
    except Exception as e:
        return False, str(e)[:200]


_RISK_LINE = {"alto": "RISCO ALTO.", "medio": "RISCO MÉDIO."}


def warning_text(t, disk_kind=""):
    txt = (f"{t.name}\n\n"
           f"O QUE FAZ:\n{t.what}\n\n"
           f"O QUE PODE DAR ERRADO:\n{t.risks}\n\n"
           "COMO DESFAZER: clique em Desfazer neste mesmo ajuste.")
    if t.hdd_warning and disk_kind == "HDD":
        txt += f"\n\nATENÇÃO: {t.hdd_warning}"
    if t.reboot:
        txt += "\n\nPrecisa reiniciar o PC para valer."
    txt += "\n\nQuer mesmo continuar?"
    return (_RISK_LINE[t.risk] + "\n\n" + txt) if t.risk in _RISK_LINE else txt
