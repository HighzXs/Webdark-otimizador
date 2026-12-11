"""Rede: melhor DNS, adaptadores e Wi-Fi, Otimização de Entrega do Windows, limite de banda por programa,
drivers de rede e comandos de reparo. Só lógica (sem interface)."""
import ctypes
import json
import os
import random
import re
import socket
import statistics
import struct
import subprocess
import sys
import threading
import time
import winreg
from concurrent.futures import ThreadPoolExecutor

import psutil

import backend as bk
import health
import system

# (nome, DNS principal, DNS reserva, para que serve)
DNS_SERVERS = [
    ("Cloudflare", "1.1.1.1", "1.0.0.1", "Rápido e privado"),
    ("Google", "8.8.8.8", "8.8.4.4", "Estável e muito usado"),
    ("Quad9", "9.9.9.9", "149.112.112.112", "Bloqueia sites perigosos"),
    ("OpenDNS", "208.67.222.222", "208.67.220.220", "Estável, da Cisco"),
    ("AdGuard", "94.140.14.14", "94.140.15.15", "Bloqueia anúncios e rastreadores"),
    ("CleanBrowsing", "185.228.168.9", "185.228.169.9", "Filtro para família"),
    ("NextDNS", "45.90.28.0", "45.90.30.0", "Privado e configurável"),
    ("Quad9 sem bloqueio", "9.9.9.10", "149.112.112.10", "Rápido, sem bloquear sites"),
    ("AdGuard sem filtro", "94.140.14.140", "94.140.14.141", "Privado, sem bloquear anúncios"),
    ("Comodo Secure", "8.26.56.26", "8.20.247.20", "Bloqueia sites perigosos"),
    ("Cloudflare Segurança", "1.1.1.2", "1.0.0.2", "Rápido, bloqueia malware"),
]
TEST_NAMES = ["google.com", "youtube.com", "facebook.com", "wikipedia.org", "microsoft.com", "amazon.com", "netflix.com", "instagram.com"]
_IPV4 = re.compile(r"^(\d{1,3}\.){3}\d{1,3}$")


def _as_list(raw):
    raw = (raw or "").strip()
    if not raw:
        return []
    try:
        d = json.loads(raw)
    except ValueError:
        return []
    return d if isinstance(d, list) else [d]


# ------------------------------------------------------------------- DNS
def dns_query_ms(server, name, timeout=1.5):
    """Manda uma pergunta DNS de verdade (UDP, porta 53) e devolve em quantos ms veio a resposta, ou None."""
    qid = random.randrange(65536)
    packet = struct.pack(">HHHHHH", qid, 0x0100, 1, 0, 0, 0)
    packet += b"".join(bytes([len(p)]) + p.encode() for p in name.split(".")) + b"\x00" + struct.pack(">HH", 1, 1)
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    s.settimeout(timeout)
    try:
        t = time.perf_counter()
        s.sendto(packet, (server, 53))
        data, _ = s.recvfrom(1024)
        ms = (time.perf_counter() - t) * 1000
    except OSError:
        return None
    finally:
        s.close()
    if len(data) < 12 or struct.unpack(">H", data[:2])[0] != qid or (data[3] & 0x0F) != 0:
        return None
    return ms


def _bench_one(ip):
    times = [dns_query_ms(ip, n) for n in TEST_NAMES]
    ok = [t for t in times if t is not None]
    return {"ms": round(statistics.median(ok), 1) if ok else None, "fail": len(times) - len(ok)}


def current_dns():
    """DNS em uso nos adaptadores ligados: [{index, name, servers}]."""
    script = (
        "$up=Get-NetAdapter -Physical -EA SilentlyContinue|?{$_.Status -eq 'Up'}|%{$_.ifIndex};"
        "@(Get-DnsClientServerAddress -AddressFamily IPv4 -EA SilentlyContinue|?{$up -contains $_.InterfaceIndex}|"
        "Select @{n='index';e={$_.InterfaceIndex}},@{n='name';e={$_.InterfaceAlias}},@{n='servers';e={@($_.ServerAddresses)}})|ConvertTo-Json -Compress")
    cur = _as_list(bk.ps(script, timeout=30))
    for c in cur:
        s = c.get("servers")
        if isinstance(s, dict):                      # o PowerShell 5.1 embrulha o array: {"value": [...], "Count": n}
            s = s.get("value")
        c["servers"] = [s] if isinstance(s, str) else list(s or [])
    return cur


def dns_benchmark(progress=None):
    """Testa os DNS da lista e os que você usa hoje. Devolve do mais rápido pro mais lento."""
    cur = current_dns()
    used = []
    for c in cur:
        for ip in c.get("servers") or []:
            if _IPV4.match(ip) and ip not in used:
                used.append(ip)
    known = {s[1] for s in DNS_SERVERS}
    jobs = [(n, p, s, d, "list") for n, p, s, d in DNS_SERVERS] + [("Atual (" + ip + ")", ip, "", "O que o seu PC usa agora", "current") for ip in used if ip not in known]
    results = []
    with ThreadPoolExecutor(max_workers=len(jobs) or 1) as ex:
        futs = [(j, ex.submit(_bench_one, j[1])) for j in jobs]
        for n, (j, f) in enumerate(futs):
            r = f.result()
            results.append({"name": j[0], "primary": j[1], "secondary": j[2], "note": j[3], "kind": j[4],
                            "ms": r["ms"], "fail": r["fail"], "in_use": j[1] in used})
            if progress:
                progress(n + 1, len(futs))
    results.sort(key=lambda r: (r["ms"] is None, r["ms"] or 0, r["fail"]))
    return {"results": results, "current": cur}


def set_dns(primary, secondary):
    """Troca o DNS dos adaptadores ligados (precisa de administrador). Só aceita IPv4 válido."""
    addrs = [a for a in (primary, secondary) if a]
    if not addrs or not all(_IPV4.match(a) and all(0 <= int(x) <= 255 for x in a.split(".")) for a in addrs):
        return False, "Endereço de DNS inválido."
    out = bk.ps("$up=Get-NetAdapter -Physical|?{$_.Status -eq 'Up'};foreach($a in $up){try{Set-DnsClientServerAddress -InterfaceIndex $a.ifIndex "
                f"-ServerAddresses ({','.join(repr(a) for a in addrs)}) -ErrorAction Stop;'OK'}}catch{{'ERR|'+$_.Exception.Message}}}};ipconfig /flushdns|Out-Null", timeout=60)
    if "ERR|" in out or "OK" not in out:
        return False, (out.split("ERR|", 1)[1].strip()[:160] if "ERR|" in out else "Nenhum adaptador ligado.")
    return True, "DNS trocado."


def reset_dns():
    out = bk.ps("$up=Get-NetAdapter -Physical|?{$_.Status -eq 'Up'};foreach($a in $up){try{Set-DnsClientServerAddress -InterfaceIndex $a.ifIndex "
                "-ResetServerAddresses -ErrorAction Stop;'OK'}catch{'ERR|'+$_.Exception.Message}};ipconfig /flushdns|Out-Null", timeout=60)
    if "ERR|" in out or "OK" not in out:
        return False, (out.split("ERR|", 1)[1].strip()[:160] if "ERR|" in out else "Nenhum adaptador ligado.")
    return True, "DNS voltou ao automático."


# ----------------------------------------------------------- adaptadores e Wi-Fi
_TX = re.compile(r"transmit\s*power|tx\s*power|pot[eê]ncia\s+de\s+(transmiss|tx)", re.I)


def wifi_info():
    """Sinal do Wi-Fi pela API nativa do Windows. -> {"status": "ok"|"blocked"|"none", ...}.
    "blocked" = o Windows só libera o sinal com a Localização ligada (ou como administrador)."""
    from ctypes import POINTER, Structure, byref, c_void_p, c_ubyte, c_ulong, c_wchar, wintypes

    class GUID(Structure):
        _fields_ = [("a", wintypes.DWORD), ("b", wintypes.WORD), ("c", wintypes.WORD), ("d", c_ubyte * 8)]

    class IFACE(Structure):
        _fields_ = [("guid", GUID), ("desc", c_wchar * 256), ("state", wintypes.DWORD)]

    class IFLIST(Structure):
        _fields_ = [("n", wintypes.DWORD), ("idx", wintypes.DWORD), ("items", IFACE * 1)]

    class SSID(Structure):
        _fields_ = [("len", c_ulong), ("ssid", c_ubyte * 32)]

    class ASSOC(Structure):
        _fields_ = [("ssid", SSID), ("bss", c_ulong), ("bssid", c_ubyte * 6), ("phy", c_ulong), ("phyidx", c_ulong),
                    ("quality", c_ulong), ("rx", c_ulong), ("tx", c_ulong)]

    class CONN(Structure):
        _fields_ = [("state", c_ulong), ("mode", c_ulong), ("profile", c_wchar * 256), ("assoc", ASSOC)]

    try:
        w = ctypes.WinDLL("wlanapi")
    except OSError:
        return {"status": "none"}
    h, ver = wintypes.HANDLE(), wintypes.DWORD()
    if w.WlanOpenHandle(2, None, byref(ver), byref(h)) != 0:
        return {"status": "none"}
    lst = c_void_p()
    try:
        if w.WlanEnumInterfaces(h, None, byref(lst)) != 0 or not lst:
            return {"status": "none"}
        il = ctypes.cast(lst, POINTER(IFLIST)).contents
        if il.n < 1:
            return {"status": "none"}
        size, data, op = wintypes.DWORD(), c_void_p(), c_ulong()
        r = w.WlanQueryInterface(h, byref(il.items[0].guid), 7, None, byref(size), byref(data), byref(op))
        if r == 5:
            return {"status": "blocked"}
        if r != 0 or not data:
            return {"status": "none"}
        c = ctypes.cast(data, POINTER(CONN)).contents
        phy = {4: "802.11a", 5: "802.11b", 6: "802.11g", 7: "802.11n (Wi-Fi 4)", 8: "802.11ac (Wi-Fi 5)", 10: "802.11ax (Wi-Fi 6)", 11: "802.11be (Wi-Fi 7)"}
        out = {"status": "ok", "ssid": bytes(c.assoc.ssid.ssid[:c.assoc.ssid.len]).decode("utf-8", errors="replace"), "signal": int(c.assoc.quality),
               "rx": round(c.assoc.rx / 1000), "tx": round(c.assoc.tx / 1000), "radio": phy.get(c.assoc.phy, "")}
        w.WlanFreeMemory(data)
        return out
    finally:
        if lst:
            w.WlanFreeMemory(lst)
        w.WlanCloseHandle(h, None)

class WifiGame:
    """Wi-Fi sem varredura de fundo durante o jogo (Modo game > "Wi-Fi sem picos").

    A cada ~60 s o Wi-Fi procura outras redes mesmo conectado; nessa hora o ping dá picos de dezenas de ms.
    on(): nas placas Wi-Fi conectadas, desliga a varredura de fundo (background_scan_enabled = 0) e liga o modo de
    streaming do driver (media_streaming_mode = 1). off(): devolve e fecha o handle.
    Não grava nada: o Windows desfaz sozinho se a rede cair, e o pedido é deste cliente (handle), então fechar o
    WebDark também devolve. Sem Wi-Fi conectado (cabo), não faz nada.
    """
    _BG_SCAN, _STREAMING, _CONNECTED = 2, 3, 1

    def __init__(self):
        self._w, self._h, self._ifs = None, None, []

    @property
    def active(self):
        return bool(self._ifs)

    def _set(self, guid, opcode, value):
        from ctypes import byref, sizeof, wintypes
        v = wintypes.BOOL(value)
        return self._w.WlanSetInterface(self._h, byref(guid), opcode, sizeof(v), byref(v), None) == 0

    def on(self):
        """-> quantas placas mudaram (0 = nada a fazer ou o driver recusou)."""
        from ctypes import POINTER, Structure, byref, c_ubyte, c_void_p, c_wchar, wintypes
        if self._ifs:
            return len(self._ifs)

        class GUID(Structure):
            _fields_ = [("a", wintypes.DWORD), ("b", wintypes.WORD), ("c", wintypes.WORD), ("d", c_ubyte * 8)]

        class IFACE(Structure):
            _fields_ = [("guid", GUID), ("desc", c_wchar * 256), ("state", wintypes.DWORD)]

        try:
            w = ctypes.WinDLL("wlanapi")
        except (OSError, AttributeError):
            return 0
        h, ver = wintypes.HANDLE(), wintypes.DWORD()
        if w.WlanOpenHandle(2, None, byref(ver), byref(h)) != 0:
            return 0
        self._w, self._h = w, h
        lst = c_void_p()
        try:
            if w.WlanEnumInterfaces(h, None, byref(lst)) != 0 or not lst:
                return 0
            n = ctypes.cast(lst, POINTER(wintypes.DWORD))[0]
            first = ctypes.cast(lst.value + 8, POINTER(IFACE))          # WLAN_INTERFACE_INFO_LIST: 2 DWORD + itens
            for i in range(n):
                it = first[i]
                if it.state != self._CONNECTED:
                    continue
                g = GUID()
                ctypes.memmove(byref(g), byref(it.guid), ctypes.sizeof(GUID))
                bg = self._set(g, self._BG_SCAN, 0)
                ms = self._set(g, self._STREAMING, 1)
                if bg or ms:
                    self._ifs.append(g)
        finally:
            if lst:
                w.WlanFreeMemory(lst)
            if not self._ifs:
                self.off()
        return len(self._ifs)

    def off(self):
        if self._h is None:
            return
        try:
            for g in self._ifs:
                self._set(g, self._BG_SCAN, 1)
                self._set(g, self._STREAMING, 0)
            self._w.WlanCloseHandle(self._h, None)
        except Exception:
            pass
        self._w, self._h, self._ifs = None, None, []


def adapters_info():
    """Adaptadores físicos, sinal do Wi-Fi e potência de transmissão fora do padrão do driver (para desfazer)."""
    script = (
        "$a=@(Get-NetAdapter -Physical -EA SilentlyContinue|Select Name,InterfaceDescription,Status,LinkSpeed,PhysicalMediaType);"
        "$t=@(Get-NetAdapterAdvancedProperty -EA SilentlyContinue|?{$_.DisplayName -match 'Transmit Power|Tx Power|Pot.ncia de (Transmiss|Tx)'}|"
        "?{$_.DefaultDisplayValue -and $_.DisplayValue -ne $_.DefaultDisplayValue}|Select Name,DisplayName,DisplayValue,DefaultDisplayValue,RegistryKeyword);"
        "[pscustomobject]@{adapters=$a;tx=$t}|ConvertTo-Json -Depth 4 -Compress")
    try:
        d = json.loads(bk.ps(script, timeout=40) or "{}")
    except ValueError:
        d = {}
    adapters = d.get("adapters") or []
    adapters = adapters if isinstance(adapters, list) else [adapters]
    tx = d.get("tx") or []
    tx = tx if isinstance(tx, list) else [tx]
    wifi = wifi_info()
    return {"adapters": adapters, "wifi": wifi, "txpower": tx}


def reset_tx_power(adapter, keyword):
    """Volta a potência de transmissão do Wi-Fi ao padrão do driver (versões antigas deixavam mudar; saiu do app)."""
    esc = lambda s: str(s).replace("'", "''")
    out = bk.ps(f"try{{Reset-NetAdapterAdvancedProperty -Name '{esc(adapter)}' -RegistryKeyword '{esc(keyword)}' -ErrorAction Stop;'OK'}}"
                "catch{'ERR|'+$_.Exception.Message}", timeout=60)
    return ("OK" in out and "ERR|" not in out), (out.split("ERR|", 1)[1].strip()[:160] if "ERR|" in out else "Potência do Wi-Fi de volta ao padrão. O Wi-Fi pode piscar um instante.")


# ------------------------------------------------- Otimização de Entrega do Windows
DO_POLICY = r"SOFTWARE\Policies\Microsoft\Windows\DeliveryOptimization"


def _reg_get(name):
    try:
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, DO_POLICY) as k:
            return winreg.QueryValueEx(k, name)[0]
    except OSError:
        return None


def delivery_state():
    """DODownloadMode: 0 = só da Microsoft (sem repassar pra outros PCs), 99/100 = também sem rede local. Sem valor = padrão do Windows."""
    mode, cap = _reg_get("DODownloadMode"), _reg_get("DOPercentageMaxBackgroundBandwidth")
    return {"p2p_off": mode in (0, 99, 100), "cap": cap if isinstance(cap, int) and 0 < cap < 100 else 0}


def delivery_set(p2p_off=None, cap=None):
    """Liga/desliga o compartilhamento de atualizações com outros PCs e o limite de banda de fundo. Precisa de administrador."""
    try:
        with winreg.CreateKeyEx(winreg.HKEY_LOCAL_MACHINE, DO_POLICY, 0, winreg.KEY_SET_VALUE) as k:
            if p2p_off is not None:
                if p2p_off:
                    winreg.SetValueEx(k, "DODownloadMode", 0, winreg.REG_DWORD, 0)
                else:
                    _del(k, "DODownloadMode")
            if cap is not None:
                cap = int(cap)
                if 5 <= cap <= 95:
                    winreg.SetValueEx(k, "DOPercentageMaxBackgroundBandwidth", 0, winreg.REG_DWORD, cap)
                else:
                    _del(k, "DOPercentageMaxBackgroundBandwidth")
    except OSError as e:
        return False, str(e)
    return True, "Pronto. Vale a partir do próximo download do Windows."


def _del(key, name):
    try:
        winreg.DeleteValue(key, name)
    except OSError:
        pass


# ---------------------------------------------- limite de banda dos programas (QoS)
QOS_PREFIX = "WebDark - "
_APP = re.compile(r"^[\w .()\-]{1,80}\.exe$", re.I)
_SKIP = {"system", "idle", "registry", "svchost.exe", "system idle process", "lsass.exe", "services.exe", "wininit.exe", "csrss.exe"}


def net_apps():
    """Programas que estão usando a internet agora (conexões abertas), do que tem mais conexões pro que tem menos."""
    me = os.getpid()
    count, hosts = {}, {}
    try:
        conns = psutil.net_connections(kind="inet")
    except (psutil.AccessDenied, OSError):
        conns = []
    for c in conns:
        if c.pid and c.pid not in (me, 0, 4) and c.raddr and c.status == psutil.CONN_ESTABLISHED and not c.raddr.ip.startswith(("127.", "::1")):
            count[c.pid] = count.get(c.pid, 0) + 1
            hosts.setdefault(c.pid, set()).add(c.raddr.ip)
    by_name = {}
    for pid, n in count.items():
        try:
            p = psutil.Process(pid)
            name = p.name()
        except psutil.Error:
            continue
        if name.lower() in _SKIP or not _APP.match(name):
            continue
        a = by_name.setdefault(name, {"name": name, "conns": 0, "hosts": 0, "mem": 0})
        a["conns"] += n
        a["hosts"] += len(hosts[pid])
        try:
            a["mem"] += p.memory_info().rss
        except psutil.Error:
            pass
    return sorted(by_name.values(), key=lambda a: -a["conns"])


def qos_list():
    script = ("@(Get-NetQosPolicy -PolicyStore ActiveStore -EA SilentlyContinue|?{$_.Name -like 'WebDark - *'}|"
              "Select Name,AppPathNameMatchCondition,ThrottleRateActionBitsPerSecond)|ConvertTo-Json -Compress")
    return _as_list(bk.ps(script, timeout=30))


def qos_limit(app, kbytes_per_s):
    """Limita o que o programa ENVIA e marca o tráfego dele como "de fundo". Vale até reiniciar o PC. Precisa de administrador."""
    if not _APP.match(app or ""):
        return False, "Nome de programa inválido."
    bps = int(kbytes_per_s) * 8 * 1024
    if not 8 * 1024 <= bps <= 8 * 1024 * 1024 * 100:
        return False, "Limite fora do permitido."
    name = (QOS_PREFIX + app).replace("'", "''")
    out = bk.ps(f"try{{Get-NetQosPolicy -PolicyStore ActiveStore -Name '{name}' -EA SilentlyContinue|Remove-NetQosPolicy -PolicyStore ActiveStore -Confirm:$false;"
                f"New-NetQosPolicy -Name '{name}' -AppPathNameMatchCondition '{app.replace(chr(39), chr(39) * 2)}' -ThrottleRateActionBitsPerSecond {bps} "
                "-DSCPAction 8 -PolicyStore ActiveStore -ErrorAction Stop|Out-Null;'OK'}catch{'ERR|'+$_.Exception.Message}", timeout=60)
    return ("OK" in out and "ERR|" not in out), (out.split("ERR|", 1)[1].strip()[:160] if "ERR|" in out else "Limite aplicado.")


def qos_remove(name):
    if not name.startswith(QOS_PREFIX) or name not in {p.get("Name") for p in qos_list()}:
        return False, "Limite não encontrado."
    out = bk.ps(f"try{{Remove-NetQosPolicy -Name '{name.replace(chr(39), chr(39) * 2)}' -PolicyStore ActiveStore -Confirm:$false -ErrorAction Stop;'OK'}}"
                "catch{'ERR|'+$_.Exception.Message}", timeout=60)
    return ("OK" in out and "ERR|" not in out), "Limite removido."


# ---------------------------------------------------------------- drivers de rede
def net_drivers():
    """Drivers de placa de rede (Wi-Fi, cabo) que não são da Microsoft, com a idade deles."""
    script = ("@(Get-CimInstance Win32_PnPSignedDriver|?{$_.DeviceClass -eq 'NET' -and $_.DeviceName -and $_.DriverDate -and $_.Manufacturer -notmatch 'Microsoft'}|"
              "Select DeviceName,Manufacturer,DriverVersion,@{n='date';e={$_.DriverDate.ToString('yyyy-MM-dd')}})|ConvertTo-Json -Compress")
    out, seen = [], set()
    for d in _as_list(bk.ps(script, timeout=60)):
        if d.get("DeviceName") in seen or re.search(r"virtual|vpn|tunnel|miniport|tap-|vmware|hyper-v|bluetooth", d.get("DeviceName", ""), re.I):
            continue
        seen.add(d.get("DeviceName"))
        try:
            age = (time.time() - time.mktime(time.strptime(d["date"], "%Y-%m-%d"))) / (365.25 * 86400)
        except (ValueError, KeyError):
            age = 0
        d["age"] = round(age, 1)
        out.append(d)
    return sorted(out, key=lambda d: -d["age"])


def driver_updates():
    """Procura no Windows Update o que é driver (ou parece de rede). Só procura, não instala. Leva de 20 s a 1 min."""
    ups, err = system.pending_updates()
    pick = [u for u in ups if u.get("Driver") or re.search(r"wi-?fi|wireless|ethernet|network|realtek|intel\(r\).*(wi|lan)|qualcomm|atheros|mediatek|broadcom", u.get("Title", ""), re.I)]
    return {"updates": pick, "error": err, "total": len(ups)}


# ------------------------------------------------------------- comandos de reparo
def repair_renew():
    """Renova a conexão: solta o IP, pede outro e limpa o cache de nomes."""
    yield "ipconfig /release  (a internet cai por um instante)"
    yield from health.stream_cmd(["ipconfig", "/release"])
    yield "ipconfig /renew"
    yield from health.stream_cmd(["ipconfig", "/renew"])
    yield "ipconfig /flushdns"
    yield from health.stream_cmd(["ipconfig", "/flushdns"])


def repair_reset():
    """Zera a pilha de rede do Windows. Precisa reiniciar o PC depois."""
    yield "netsh int ip reset"
    yield from health.stream_cmd(["netsh", "int", "ip", "reset"])
    yield "netsh winsock reset"
    yield from health.stream_cmd(["netsh", "winsock", "reset"])
    yield "Pronto. REINICIE o PC para valer."


def repair_all():
    """Renova a conexão e depois zera a pilha de rede (os 5 comandos)."""
    yield from repair_renew()
    yield from repair_reset()


# ------------------------------------------------- uso da rede agora (gráfico e apps da aba Conexão)
# Placas que não são a saída real: contar elas somaria o mesmo tráfego duas vezes (VPN, máquina virtual, loopback).
# Reserva por nome, para quando o Windows não disser quais placas são de hardware (ver _hw_nics).
_VIRTUAL_NIC = re.compile(r"loopback|pseudo|isatap|teredo|6to4|vethernet|hyper-v|vmware|virtualbox|zerotier|hamachi|radmin|"
                          r"wireguard|openvpn|wintun|tap-|nordlynx|tailscale|vpn|npcap|wsl", re.I)


class _IfRow2(ctypes.Structure):
    """MIB_IF_ROW2 (netioapi.h), linha de GetIfTable2. 1352 bytes no Windows de 64 bits."""
    _fields_ = [("InterfaceLuid", ctypes.c_uint64), ("InterfaceIndex", ctypes.c_ulong), ("InterfaceGuid", ctypes.c_ubyte * 16),
                ("Alias", ctypes.c_wchar * 257), ("Description", ctypes.c_wchar * 257),
                ("PhysicalAddressLength", ctypes.c_ulong), ("PhysicalAddress", ctypes.c_ubyte * 32),
                ("PermanentPhysicalAddress", ctypes.c_ubyte * 32), ("Mtu", ctypes.c_ulong), ("Type", ctypes.c_ulong),
                ("TunnelType", ctypes.c_int), ("MediaType", ctypes.c_int), ("PhysicalMediumType", ctypes.c_int),
                ("AccessType", ctypes.c_int), ("DirectionType", ctypes.c_int),
                ("Flags", ctypes.c_ubyte),           # InterfaceAndOperStatusFlags: bit 0 HardwareInterface, bit 1 FilterInterface
                ("OperStatus", ctypes.c_int), ("AdminStatus", ctypes.c_int), ("MediaConnectState", ctypes.c_int),
                ("NetworkGuid", ctypes.c_ubyte * 16), ("ConnectionType", ctypes.c_int),
                ("TransmitLinkSpeed", ctypes.c_uint64), ("ReceiveLinkSpeed", ctypes.c_uint64)]
    _fields_ += [(n, ctypes.c_uint64) for n in ("InOctets", "InUcastPkts", "InNUcastPkts", "InDiscards", "InErrors",
                                                "InUnknownProtos", "InUcastOctets", "InMulticastOctets", "InBroadcastOctets",
                                                "OutOctets", "OutUcastPkts", "OutNUcastPkts", "OutDiscards", "OutErrors",
                                                "OutUcastOctets", "OutMulticastOctets", "OutBroadcastOctets", "OutQLen")]


_HW = {"at": -1e9, "nics": None, "dll": None}


def _hw_nics():
    """{nome da placa: ligada agora?} só das placas de hardware (Wi-Fi, cabo, modem USB), como o Windows marca cada uma.

    VPN, máquina virtual, loopback e filtros ficam de fora mesmo com nome genérico (a VPN do Kaspersky se chama
    "Conexão Local"). Os nomes são os mesmos do psutil. Lê de novo a cada 10 s (leva poucos ms); None se falhar."""
    now = time.monotonic()
    if now - _HW["at"] < 10:
        return _HW["nics"]
    nics = None
    try:
        iph = _HW["dll"]
        if iph is None:
            iph = ctypes.WinDLL("iphlpapi")
            iph.GetIfTable2.argtypes = [ctypes.POINTER(ctypes.c_void_p)]
            iph.GetIfTable2.restype = ctypes.c_ulong
            iph.FreeMibTable.argtypes = [ctypes.c_void_p]
            iph.FreeMibTable.restype = None
            _HW["dll"] = iph
        p = ctypes.c_void_p()
        if iph.GetIfTable2(ctypes.byref(p)) == 0 and p.value:
            try:
                n = ctypes.c_ulong.from_address(p.value).value              # MIB_IF_TABLE2: NumEntries e depois as linhas
                rows = (_IfRow2 * n).from_address(p.value + max(ctypes.sizeof(ctypes.c_ulong), ctypes.alignment(_IfRow2)))
                nics = {}
                for r in rows:
                    if r.Flags & 1 and not r.Flags & 2:
                        nics[r.Alias] = nics.get(r.Alias, False) or r.OperStatus == 1      # IfOperStatusUp
            finally:
                iph.FreeMibTable(p)
    except (OSError, ValueError, AttributeError, TypeError):
        nics = None
    _HW["at"], _HW["nics"] = now, nics
    return nics


def net_rate():
    """Bytes recebidos e enviados desde que o PC ligou, por placa de rede real, e a hora da leitura.

    Conta só as placas de hardware: o tráfego de uma VPN passa também pela placa de verdade e contaria duas vezes.
    Se nenhuma placa de hardware ligada aparecer (internet por Bluetooth ou modem discado, ou a leitura falhou),
    usa o filtro por nome. A tela guarda a leitura anterior e calcula a velocidade (diferença / tempo), só com as
    placas que aparecem nas duas leituras (uma placa que liga no meio não vira um pico falso)."""
    nics = {}
    try:
        per = psutil.net_io_counters(pernic=True) or {}
    except Exception:
        per = {}
    hw = _hw_nics() or {}
    only_hw = any(up and name in per for name, up in hw.items())
    for name, c in per.items():
        if not (c.bytes_recv or c.bytes_sent):
            continue
        if (name not in hw) if only_hw else _VIRTUAL_NIC.search(name):
            continue
        nics[name] = [c.bytes_recv, c.bytes_sent]
    return {"t": time.time(), "recv": sum(v[0] for v in nics.values()), "sent": sum(v[1] for v in nics.values()), "nics": nics}


class NetMon:
    """Liga o medidor de rede por app (netmon.py, processo à parte), guarda as últimas linhas dele e desliga quando
    a tela para de pedir.

    A tela chama sample() a cada segundo. O medidor desliga depois de IDLE segundos sem chamada, se travar ou se
    demorar para começar. Nada aqui pode travar ou derrubar o app: o medidor é outro processo, a leitura é numa
    thread e todo erro vira o estado "failed" com o motivo."""
    IDLE = 15.0          # sem a tela pedir por esse tempo: desliga
    BOOT = 25.0          # prazo para a primeira linha (o .exe de arquivo único precisa se descompactar antes)
    MUTE = 10.0          # sem linha nova por esse tempo: travou
    RETRY = 30.0         # depois de uma falha, espera isso antes de tentar de novo
    FRESH = 3.5          # linha mais velha que isso não vale como "agora"

    def __init__(self, cmd=None, cleanup=None):
        self._cmd = cmd
        self._cleanup = cleanup          # para a sessão ETW pelo nome se o medidor precisar ser morto
        self._lock = threading.Lock()
        self._proc = None
        self._lines = []                 # [(monotonic, linha)] mais novas no fim, até 5
        self._started = self._asked = 0.0
        self._err = ""
        self._fail_at = -1e9

    def command(self):
        if self._cmd:
            return list(self._cmd)
        if getattr(sys, "frozen", False):
            base = [sys.executable, "--netmon"]
        else:
            base = [sys.executable, os.path.join(os.path.dirname(os.path.abspath(__file__)), "webapp.py"), "--netmon"]
        return base + ["--parent", str(os.getpid())]

    def running(self):
        with self._lock:
            return self._proc is not None

    def sample(self):
        """("ok", [linhas recentes]) | ("starting", None) | ("failed", motivo). Liga o medidor se precisar."""
        try:
            with self._lock:
                now = time.monotonic()
                self._asked = now
                if self._proc is not None:
                    if self._lines and now - self._lines[-1][0] <= self.FRESH:
                        return "ok", [d for _, d in self._lines]
                    return "starting", None          # ligando (ou atrasou um pouco; o vigia decide se travou)
                if now - self._fail_at < self.RETRY:
                    return "failed", self._err or "o medidor não ligou"
                return self._start(now)
        except Exception as e:                       # noqa: BLE001
            return "failed", str(e)

    def _start(self, now):
        """Abre o medidor. Chamado com o lock pego (duas chamadas ao mesmo tempo não abrem dois)."""
        self._err, self._lines = "", []
        try:
            p = subprocess.Popen(self.command(), stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                                 creationflags=bk.CREATE_NO_WINDOW)
        except (OSError, ValueError) as e:
            self._fail_at, self._err = now, f"não consegui abrir o medidor: {e}"
            return "failed", self._err
        self._proc, self._started = p, now
        threading.Thread(target=self._read, args=(p,), name="netmon-read", daemon=True).start()
        threading.Thread(target=self._watch, args=(p,), name="netmon-watch", daemon=True).start()
        return "starting", None

    def _read(self, p):
        try:
            for raw in p.stdout:
                try:
                    d = json.loads(raw)
                except ValueError:
                    continue                         # qualquer coisa que não for JSON (aviso de biblioteca etc.)
                if not isinstance(d, dict):
                    continue
                with self._lock:
                    if p is not self._proc:
                        break
                    if "error" in d:
                        self._err = str(d.get("error") or "")[:160]
                    elif isinstance(d.get("pids"), dict):
                        self._lines.append((time.monotonic(), d))
                        del self._lines[:-5]
        except Exception:                            # noqa: BLE001
            pass
        self._fail(p, "o medidor fechou sozinho")    # só vale se ninguém pediu para parar

    def _watch(self, p):
        while True:
            time.sleep(1.0)
            with self._lock:
                if p is not self._proc:
                    return
                now = time.monotonic()
                idle = now - self._asked > self.IDLE
                if not self._lines and now - self._started > self.BOOT:
                    why = "o medidor demorou demais para começar"
                elif self._lines and now - self._lines[-1][0] > self.MUTE:
                    why = "o medidor parou de responder"
                else:
                    why = None
            if idle:
                self.stop()
                return
            if why:
                self._fail(p, why)
                return

    def _fail(self, p, why):
        with self._lock:
            if p is not self._proc:
                return
            self._proc, self._lines = None, []
            self._fail_at = time.monotonic()
            self._err = self._err or why
        self._end(p)

    def stop(self, wait=1.0):
        """Desliga: fecha a entrada do medidor (ele para a sessão e sai). Não levanta exceção."""
        with self._lock:
            p, self._proc, self._lines = self._proc, None, []
        if p is not None:
            self._end(p, wait)

    def _end(self, p, wait=1.0):
        try:
            p.stdin.close()
        except Exception:                            # noqa: BLE001
            pass
        try:
            p.wait(wait)
            return
        except Exception:                            # noqa: BLE001
            pass
        try:
            p.kill()
            p.wait(1.0)
        except Exception:                            # noqa: BLE001
            pass
        try:                                         # morto à força: a sessão ETW ficaria ligada sem ninguém lendo
            if self._cleanup is not None:
                self._cleanup()
            else:
                import netmon
                netmon.stop_session()
        except Exception:                            # noqa: BLE001
            pass


_MON = None
_MON_LOCK = threading.Lock()
_NAMES = {}                  # pid -> (nome do processo, quando leu)
_CONNS = {"at": -1e9, "by": {}}
_CONNS_LOCK = threading.Lock()
_FRIENDLY = {"system": "Sistema do Windows", "svchost.exe": "Serviços do Windows", "": "App que já fechou"}


def _monitor():
    global _MON
    with _MON_LOCK:
        if _MON is None:
            _MON = NetMon()
        return _MON


def netmon_stop():
    """Desliga o medidor por app (o app está fechando). Não levanta exceção."""
    try:
        if _MON is not None:
            _MON.stop()
    except Exception:                                # noqa: BLE001
        pass


def _pid_name(pid, now):
    v = _NAMES.get(pid)
    if v and now - v[1] < 30:
        return v[0]
    if pid in (0, 4):
        name = "System"
    else:
        try:
            name = psutil.Process(pid).name()
        except (psutil.Error, OSError, ValueError):
            name = ""                                # o processo já fechou
    if len(_NAMES) > 3000:
        _NAMES.clear()
    _NAMES[pid] = (name, now)
    return name


def _conn_counts():
    """Conexões TCP abertas com outro computador, por nome de processo ({nome em minúsculas: n}). Guarda por 2,5 s."""
    with _CONNS_LOCK:
        now = time.monotonic()
        if now - _CONNS["at"] < 2.5:
            return _CONNS["by"]
        try:
            conns = psutil.net_connections(kind="inet")
        except (psutil.Error, OSError):
            conns = []
        per = {}
        for c in conns:
            if c.pid is not None and c.raddr and c.status == psutil.CONN_ESTABLISHED and not c.raddr.ip.startswith(("127.", "::1", "::ffff:127.")):
                per[c.pid] = per.get(c.pid, 0) + 1
        by = {}
        for pid, n in per.items():
            name = _pid_name(pid, now)
            if name:
                by[name.lower()] = by.get(name.lower(), [name, 0])
                by[name.lower()][1] += n
        _CONNS["at"], _CONNS["by"] = now, by
        return by


def _row(name, down=None, up=None, conns=None):
    return {"name": name, "label": _FRIENDLY.get(name.lower(), name), "down": down, "up": up, "conns": conns}


def _conn_rows(limit):
    by = _conn_counts()
    rows = [_row(name, conns=n) for name, n in by.values()]
    rows.sort(key=lambda r: (-r["conns"], r["name"].lower()))
    return rows[:limit]


def _etw_rows(lines, limit):
    """Linhas do medidor -> apps somados por nome. Velocidade = último segundo; quem usou nos últimos 3 s continua na lista."""
    now = time.monotonic()
    conns = _conn_counts()
    rows, total = {}, [0.0, 0.0]
    recent = lines[-3:]
    for d in recent:
        last = d is recent[-1]
        try:
            dt = min(5.0, max(0.2, float(d.get("dt") or 1.0)))
        except (TypeError, ValueError):
            dt = 1.0
        for pid, v in d.get("pids", {}).items():
            try:
                down, up = max(0, int(v[0])), max(0, int(v[1]))
                name = _pid_name(int(pid), now)
            except (TypeError, ValueError, IndexError):
                continue
            r = rows.get(name.lower())
            if r is None:
                c = conns.get(name.lower())
                r = rows[name.lower()] = dict(_row(name, 0.0, 0.0, c[1] if c else 0), recent=0)
            r["recent"] += down + up
            if last:
                r["down"] += down / dt
                r["up"] += up / dt
                total[0] += down / dt
                total[1] += up / dt
    out = sorted((r for r in rows.values() if r["recent"] > 0), key=lambda r: (-(r["down"] + r["up"]), -r["recent"]))
    for r in out:
        r["down"], r["up"] = round(r["down"]), round(r["up"])
        del r["recent"]
    return out[:limit], [round(total[0]), round(total[1])]


NOTE_NO_ADMIN = ("Sem administrador o Windows não mostra quanto cada app baixa e envia: a lista mostra quantas conexões "
                 "cada app tem abertas. Para ver a velocidade de cada app, use Reabrir como administrador.")


def net_top(admin, limit=8):
    """Apps que mais usam a rede agora. Nunca levanta exceção.

    Com administrador: bytes por segundo de cada app, medidos pelo netmon.py (mode "etw").
    Sem administrador, ou se o medidor falhar: número de conexões abertas por app (mode "conn"), sem bytes.
    Devolve {"admin", "mode", "rows": [{"name", "label", "down", "up", "conns"}], "note", ("starting", "total")}."""
    try:
        if admin:
            state, data = _monitor().sample()
            if state == "ok":
                rows, total = _etw_rows(data, limit)
                return {"admin": True, "mode": "etw", "rows": rows, "total": total, "note": ""}
            if state == "starting":
                return {"admin": True, "mode": "etw", "rows": [], "starting": True, "note": "Ligando a medição por app…"}
            return {"admin": True, "mode": "conn", "rows": _conn_rows(limit),
                    "note": f"Não deu para medir quanto cada app baixa e envia: {data}. A lista mostra quantas conexões cada app tem abertas."}
        return {"admin": False, "mode": "conn", "rows": _conn_rows(limit), "note": NOTE_NO_ADMIN}
    except Exception as e:                           # noqa: BLE001
        return {"admin": bool(admin), "mode": "conn", "rows": [], "note": f"Não consegui ler a rede por app agora ({e})."}
