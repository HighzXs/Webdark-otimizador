"""Leitura de hardware e BIOS do PC.

Este módulo SÓ LÊ. Nunca muda nada na BIOS nem no Windows: só consulta o que o
sistema já sabe (CIM/WMI e registro). Funciona sem administrador; o que exigir
admin ou falhar volta como vazio/None, sem erro.
"""
import json
import time

import backend as bk

# Um único PowerShell lê tudo e devolve um JSON. Cada pedaço tem try/catch próprio.
_SCRIPT = r"""
$e='SilentlyContinue'; $ErrorActionPreference=$e;
function D($x){ try{ if($x){ ([datetime]$x).ToString('yyyy-MM-dd') } else { '' } }catch{ '' } }
$r=[ordered]@{};
try{ $bb=Get-CimInstance Win32_BaseBoard -EA $e|Select -First 1; $r.bb=@{maker=[string]$bb.Manufacturer;model=[string]$bb.Product} }catch{}
try{ $cs=Get-CimInstance Win32_ComputerSystem -EA $e|Select -First 1; $r.cs=@{maker=[string]$cs.Manufacturer;model=[string]$cs.Model;mobile=([int]$cs.PCSystemType -eq 2)} }catch{}
try{ $b=Get-CimInstance Win32_BIOS -EA $e|Select -First 1; $r.bios=@{vendor=[string]$b.Manufacturer;version=[string]$b.SMBIOSBIOSVersion;date=(D $b.ReleaseDate)} }catch{}
try{ $r.fw=(Get-ItemProperty 'HKLM:\SYSTEM\CurrentControlSet\Control' -EA $e).PEFirmwareType }catch{}
if(-not $r.fw){ try{ Add-Type -Namespace W -Name F -MemberDefinition '[DllImport("kernel32.dll")] public static extern bool GetFirmwareType(ref uint t);' -EA $e; $ft=[uint32]0; if([W.F]::GetFirmwareType([ref]$ft)){ $r.fw=[int]$ft } }catch{} }
if(-not $r.fw -and (Test-Path 'HKLM:\SYSTEM\CurrentControlSet\Control\SecureBoot\State')){ $r.fw=2 }
try{ $r.sb=(Get-ItemProperty 'HKLM:\SYSTEM\CurrentControlSet\Control\SecureBoot\State' -EA $e).UEFISecureBootEnabled }catch{}
$adm=([Security.Principal.WindowsPrincipal][Security.Principal.WindowsIdentity]::GetCurrent()).IsInRole('Administrator');
try{ if($adm){ $t=Get-CimInstance -Namespace root/cimv2/security/microsofttpm -ClassName Win32_Tpm -EA $e|Select -First 1; if($t){ $r.tpm=@{present=$true;version=[string]$t.SpecVersion} } } }catch{}
if(-not $r.tpm){ try{ $p=Get-CimInstance Win32_PnPEntity -EA $e|Where-Object{ $_.Name -like 'Trusted Platform Module*' }|Select -First 1; if($p){ $v=''; if($p.Name -match '(\d+\.\d+)'){ $v=$Matches[1] }; $r.tpm=@{present=$true;version=$v} } }catch{} }
try{ $c=Get-CimInstance Win32_Processor -EA $e|Select -First 1; $r.cpu=@{name=[string]$c.Name;cores=[int]$c.NumberOfCores;threads=[int]$c.NumberOfLogicalProcessors;on=[int]$c.NumberOfEnabledCore;mhz=[int]$c.MaxClockSpeed;virt=$c.VirtualizationFirmwareEnabled} }catch{}
try{ $r.slots=[int](Get-CimInstance Win32_PhysicalMemoryArray -EA $e|Measure-Object MemoryDevices -Sum).Sum }catch{}
try{ $r.mem=@(Get-CimInstance Win32_PhysicalMemory -EA $e|ForEach-Object{ @{slot=[string]$_.DeviceLocator;size=[int64]$_.Capacity;speed=[int]$_.Speed;conf=[int]$_.ConfiguredClockSpeed;type=[int]$_.SMBIOSMemoryType} }) }catch{}
try{ $r.ramtotal=[int64](Get-CimInstance Win32_ComputerSystem -EA $e).TotalPhysicalMemory }catch{}
$vr=@{};
try{ Get-ChildItem 'HKLM:\SYSTEM\CurrentControlSet\Control\Class\{4d36e968-e325-11ce-bfc1-08002be10318}' -EA $e|ForEach-Object{ try{ $q=Get-ItemProperty $_.PSPath -EA $e; $m=$q.'HardwareInformation.qwMemorySize'; if($m -is [byte[]]){ $m=[BitConverter]::ToInt64(([byte[]]$m+(,0*8))[0..7],0) }; if($q.DriverDesc -and $m){ $vr[[string]$q.DriverDesc]=[int64]$m } }catch{} } }catch{}
try{ $r.gpu=@(Get-CimInstance Win32_VideoController -EA $e|Where-Object{ $_.Name -notmatch 'Basic Display|Remote Display|Mirror|Virtual' }|ForEach-Object{ $v=[int64]0; if($vr.ContainsKey([string]$_.Name)){ $v=$vr[[string]$_.Name] } elseif($_.AdapterRAM){ $v=[int64]$_.AdapterRAM }; @{name=[string]$_.Name;vram=$v;driver=[string]$_.DriverVersion;date=(D $_.DriverDate)} }) }catch{}
$sysn=$null; try{ $sysn=(Get-Partition -DriveLetter C -EA $e|Get-Disk -EA $e).Number }catch{}
try{ $r.disk=@(Get-PhysicalDisk -EA $e|ForEach-Object{ @{name=[string]$_.FriendlyName;media=[string]$_.MediaType;bus=[string]$_.BusType;size=[int64]$_.Size;sys=($null -ne $sysn -and [string]$_.DeviceId -eq [string]$sysn)} }) }catch{}
try{ $ns=@('nvidia-smi.exe',"$env:SystemRoot\System32\nvidia-smi.exe","$env:ProgramFiles\NVIDIA Corporation\NVSMI\nvidia-smi.exe")|ForEach-Object{ if(Test-Path $_ -EA $e){$_} elseif(Get-Command $_ -EA $e){$_} }|Select -First 1; if($ns){ $o=(& $ns -q 2>$null)|Out-String; if($o -match '(?s)BAR1 Memory Usage\s*Total\s*:\s*(\d+)\s*MiB'){ $r.bar1=[int]$Matches[1] } } }catch{}
try{ $r.post=[int](Get-ItemProperty 'HKLM:\SYSTEM\CurrentControlSet\Control\Session Manager\Power' -EA $e).FwPOSTTime }catch{}
$r|ConvertTo-Json -Depth 5 -Compress
"""


def _s(v):
    return v.strip() if isinstance(v, str) else ""


def _i(v):
    try:
        return int(v)
    except (TypeError, ValueError):
        return 0


def _b(v):
    return v if isinstance(v, bool) else None


def _list(v):
    if isinstance(v, list):
        return [x for x in v if isinstance(x, dict)]
    return [v] if isinstance(v, dict) else []


_DDR = {24: "DDR3", 26: "DDR4", 34: "DDR5"}


def _empty():
    return {
        "board": {"maker": "", "model": ""},
        "bios": {"vendor": "", "version": "", "date": "", "mode": "", "secure_boot": None,
                 "tpm": {"present": None, "version": ""}},
        "cpu": {"name": "", "cores": 0, "threads": 0, "max_mhz": 0, "virt": None, "enabled": 0},
        "post_ms": 0,
        "ram": {"total": 0, "slots": 0, "modules": []},
        "gpus": [], "disks": [], "rebar": None,
    }


def read():
    """Lê placa, BIOS, CPU, RAM, vídeo e discos. Nunca levanta erro."""
    out = _empty()
    try:
        raw = bk.ps(_SCRIPT, timeout=30).strip()
        d = json.loads(raw[raw.find("{"):]) if "{" in raw else {}
    except Exception:
        return out
    if not isinstance(d, dict):
        return out
    try:
        bb, cs = d.get("bb") or {}, d.get("cs") or {}
        out["board"] = {"maker": _s(bb.get("maker")) or _s(cs.get("maker")),
                        "model": _s(bb.get("model")) or _s(cs.get("model"))}
        out["laptop"] = bool(cs.get("mobile"))          # PCSystemType 2 = notebook
        b = d.get("bios") or {}
        fw = d.get("fw")
        sb = d.get("sb")
        tpm = d.get("tpm") or {}
        ver = _s(tpm.get("version")).split(",")[0].split(" ")[0] if tpm else ""
        out["bios"] = {
            "vendor": _s(b.get("vendor")), "version": _s(b.get("version")), "date": _s(b.get("date")),
            "mode": {1: "Legacy", 2: "UEFI"}.get(fw, ""),
            "secure_boot": None if sb is None else bool(sb),
            "tpm": {"present": True if tpm else None, "version": ver},
        }
        c = d.get("cpu") or {}
        out["cpu"] = {"name": _s(c.get("name")), "cores": _i(c.get("cores")), "threads": _i(c.get("threads")),
                      "max_mhz": _i(c.get("mhz")), "virt": _b(c.get("virt")), "enabled": _i(c.get("on"))}
        out["post_ms"] = _i(d.get("post"))             # quanto a BIOS levou antes de chamar o Windows
        mods = [{"slot": _s(m.get("slot")), "size": _i(m.get("size")), "speed": _i(m.get("speed")),
                 "configured": _i(m.get("conf")), "type": _DDR.get(_i(m.get("type")), "")}
                for m in _list(d.get("mem"))]
        out["ram"] = {"total": _i(d.get("ramtotal")) or sum(m["size"] for m in mods),
                      "slots": _i(d.get("slots")), "modules": mods}
        out["gpus"] = [{"name": _s(g.get("name")), "vram": _i(g.get("vram")), "driver": _s(g.get("driver")),
                        "driver_date": _s(g.get("date"))} for g in _list(d.get("gpu"))]
        out["disks"] = [{"name": _s(k.get("name")),
                         "media": k.get("media") if k.get("media") in ("SSD", "HDD") else "",
                         "bus": _s(k.get("bus")), "size": _i(k.get("size")), "system": bool(k.get("sys"))}
                        for k in _list(d.get("disk"))]
        bar = _i(d.get("bar1"))
        out["rebar"] = (bar > 256) if bar else None
    except Exception:
        pass
    return out


_STATUS = {"ok": "OK", "adjust": "AJUSTAR", "info": "INFO", "unknown": "SEM LEITURA"}


def _gb(n):
    return f"{n / 1024 ** 3:.0f} GB" if n else "?"


def report_text(data, checks):
    """Relatório em texto simples (português) para salvar num .txt."""
    data = data or {}
    bd, bi = data.get("board") or {}, data.get("bios") or {}
    L = ["WebDark Otimizador - Relatório de hardware e BIOS",
         time.strftime("Gerado em %d/%m/%Y às %H:%M"), "", "Placa e BIOS",
         f"  Placa-mãe: {bd.get('maker', '')} {bd.get('model', '')}".rstrip(),
         f"  BIOS: {bi.get('vendor', '')} {bi.get('version', '')}".rstrip(),
         f"  Data da BIOS: {bi.get('date') or 'sem leitura'}",
         f"  Modo de boot: {bi.get('mode') or 'sem leitura'}"]
    sb = bi.get("secure_boot")
    L.append("  Secure Boot: " + ("sem leitura" if sb is None else "ligado" if sb else "desligado"))
    cpu = data.get("cpu") or {}
    if cpu.get("name"):
        L.append(f"  Processador: {cpu['name']} ({cpu.get('cores', 0)} núcleos, {cpu.get('threads', 0)} threads)")
    ram = data.get("ram") or {}
    if ram.get("total"):
        L.append(f"  Memória: {_gb(ram['total'])}")
    for g in data.get("gpus") or []:
        L.append(f"  Vídeo: {g.get('name', '')} ({_gb(g.get('vram', 0))})")
    for k in data.get("disks") or []:
        L.append(f"  Disco: {k.get('name', '')} {k.get('media', '')} {_gb(k.get('size', 0))}".rstrip())
    groups = {}
    for c in checks or []:
        groups.setdefault(c.get("group", ""), []).append(c)
    for name, items in groups.items():
        L += ["", name]
        for c in items:
            L.append(f"[{_STATUS.get(c.get('status'), 'SEM LEITURA')}] {c.get('title', '')}: {c.get('value', '')}")
            if c.get("desc"):
                L.append("    " + str(c["desc"]))
    return "\r\n".join(L) + "\r\n"
