"""Assistente de IA: liga o acesso remoto (remoto/acesso.ps1) pela tela, sem digitar comando. Só na beta.

Quem vai ajudar gera um CÓDIGO (chave pública + IP e rede ZeroTier). Quem precisa de ajuda cola o código; abre uma
janela do PowerShell que explica o que será liberado e só segue se a pessoa digitar SIM.
"""
import base64
import ipaddress
import json
import os
import re
import subprocess

import psutil

import paths

PREFIX = "WDS1-"
_KEY = re.compile(r"ssh-ed25519 [A-Za-z0-9+/]{60,100}={0,2} webdark-suporte")    # a marca no fim é como o desligar acha a chave
_NET = re.compile(r"[0-9a-fA-F]{16}")
NO_WINDOW, NEW_CONSOLE = 0x08000000, 0x00000010


def _check(data):
    """Só entra no script o que tem o formato exato: nada de texto solto virando comando."""
    key, ip, net = str(data["k"]), str(data["i"]), str(data["n"])
    # IPv4Address, e não ip_address: o IPv6 aceita qualquer texto depois do "%", e isso viraria comando no script
    if not (_KEY.fullmatch(key) and _NET.fullmatch(net) and ipaddress.IPv4Address(ip).is_private):
        raise ValueError("código inválido")
    return key, ip, net


def encode(key, ip, net):
    key, ip, net = _check({"k": key.strip(), "i": ip.strip(), "n": net.strip()})
    return PREFIX + base64.urlsafe_b64encode(json.dumps({"k": key, "i": ip, "n": net}).encode()).decode()


def decode(code):
    """-> (chave, ip, rede) ou None."""
    try:
        code = "".join(str(code).split())
        if not code.startswith(PREFIX):
            return None
        return _check(json.loads(base64.urlsafe_b64decode(code[len(PREFIX):])))
    except (ValueError, KeyError, TypeError):
        return None


def zerotier():
    """O que dá para preencher sozinho: {"ip", "net"} deste PC na rede ZeroTier."""
    ip = net = ""
    for name, addrs in psutil.net_if_addrs().items():
        if "zerotier" not in name.lower():
            continue
        found = re.search(r"\[([0-9a-f]{16})\]", name)
        for a in addrs:
            if a.family.name == "AF_INET" and ipaddress.ip_address(a.address).is_private and not a.address.startswith("169.254"):
                ip, net = a.address, found.group(1) if found else ""
    return {"ip": ip, "net": net}


def key_path():
    return os.path.join(os.path.expanduser("~"), ".ssh", "webdark_suporte")


def my_code(ip, net):
    """Cria a chave (uma vez) e devolve o código para mandar a quem precisa de ajuda."""
    path = key_path()
    if not os.path.exists(path):
        os.makedirs(os.path.dirname(path), exist_ok=True)
        subprocess.run(["ssh-keygen", "-q", "-t", "ed25519", "-N", "", "-C", "webdark-suporte", "-f", path],
                       check=True, timeout=30, stdin=subprocess.DEVNULL, capture_output=True, creationflags=NO_WINDOW)
    with open(path + ".pub", encoding="utf-8") as f:
        return encode(f.read(), ip, net)


def fill(template, key, ip, net):
    return template.replace("__CHAVE__", key).replace("__MEUIP__", ip).replace("__REDE__", net)


def run(template_path, action, parts=("", "", "0" * 16)):
    """Abre o acesso.ps1 numa janela visível. O app já é administrador, então a janela também é."""
    with open(template_path, encoding="utf-8-sig") as f:
        script = fill(f.read(), *parts)
    target = os.path.join(paths.data_dir(), "acesso.ps1")
    with open(target, "w", encoding="utf-8-sig") as f:
        f.write(script)
    subprocess.Popen(["powershell", "-NoProfile", "-NoExit", "-ExecutionPolicy", "Bypass", "-File", target, action],
                     creationflags=NEW_CONSOLE)
