"""Código de suporte (suporte.py) e o script que ele abre (remoto/acesso.ps1)."""
import base64
import json
import os
import subprocess
import tempfile
import unittest

import suporte

KEY = "ssh-ed25519 " + "A" * 68 + " webdark-suporte"
NET = "0123456789abcdef"
SCRIPT = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "remoto", "acesso.ps1")


def code(key=KEY, ip="10.147.20.5", net=NET):
    """Um código montado à mão, como faria quem quer enganar o programa."""
    return suporte.PREFIX + base64.urlsafe_b64encode(json.dumps({"k": key, "i": ip, "n": net}).encode()).decode()


class Codigo(unittest.TestCase):
    def test_codigo_normal_vai_e_volta(self):
        self.assertEqual(suporte.decode(suporte.encode(KEY + "\n", " 10.147.20.5 ", NET)), (KEY, "10.147.20.5", NET))

    def test_ip_com_comando_escondido_e_recusado(self):
        self.assertIsNone(suporte.decode(code(ip="fe80::1%'; Write-Host INJETADO; $x='")))

    def test_ip_v6_e_recusado(self):
        self.assertIsNone(suporte.decode(code(ip="fd00::1")))

    def test_ip_publico_e_recusado(self):
        self.assertIsNone(suporte.decode(code(ip="8.8.8.8")))

    def test_chave_sem_a_marca_do_webdark_e_recusada(self):
        """O desligar acha a chave pela marca: sem ela, a chave ficaria no PC para sempre."""
        for key in ("ssh-ed25519 " + "A" * 68, "ssh-ed25519 " + "A" * 68 + " outro@pc"):
            self.assertIsNone(suporte.decode(code(key=key)), key)


# roda só o pedaço pedido do script, com todo comando do Windows trocado por um falso e as pastas numa temporária
_HARNESS = r"""
param($Script, $Dir)
$ErrorActionPreference = 'Stop'
$ast = [Management.Automation.Language.Parser]::ParseFile($Script, [ref]$null, [ref]$null)
foreach ($n in 'Stop-Service', 'Start-Service', 'Set-Service', 'Get-Process', 'Stop-Process', 'Remove-NetFirewallRule', 'Enable-NetFirewallRule',
               'Remove-WindowsCapability', 'Unregister-ScheduledTask') { Set-Item "function:$n" { } }
$pasta = $Dir; $estado = "$Dir\estado.json"; $chaves = "$Dir\chaves"; $config = "$Dir\sshd_config"; $cli = "$Dir\cli.bat"
$regra = 'x'; $tarefa = 'x'
Set-Content $cli "@echo %*>>`"$Dir\cli.log`"" -Encoding Ascii
"""


class Script(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(tmp.cleanup)
        self.dir = tmp.name

    def ps(self, body):
        path = os.path.join(self.dir, "teste.ps1")
        with open(path, "w", encoding="utf-8-sig") as f:
            f.write(_HARNESS + body)
        r = subprocess.run(["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", path, SCRIPT, self.dir],
                           capture_output=True, text=True, timeout=60, stdin=subprocess.DEVNULL, creationflags=0x08000000)
        self.assertEqual(r.returncode, 0, r.stderr)
        return r.stdout

    def desligar(self, estado):
        with open(os.path.join(self.dir, "estado.json"), "w", encoding="utf-8") as f:
            json.dump(estado, f)
        with open(os.path.join(self.dir, "chaves"), "w") as f:
            f.write("ssh-ed25519 BBBB dono\n" + KEY + "\n")
        # o app abre o desligar sem código: a rede escrita no script é só zeros
        self.ps(r"""
$REDE = '0000000000000000'
$f = $ast.Find({ param($a) $a -is [Management.Automation.Language.FunctionDefinitionAst] -and $a.Name -eq 'Desligar-Acesso' }, $true)
. ([scriptblock]::Create($f.Extent.Text))
Desligar-Acesso
""")
        log = os.path.join(self.dir, "cli.log")
        with open(os.path.join(self.dir, "chaves")) as f:
            chaves = f.read().split("\n")
        saiu = []
        if os.path.exists(log):
            with open(log) as f:
                saiu = f.read().split()
        return saiu, [c for c in chaves if c]

    def test_ligar_anota_a_rede(self):
        out = self.ps(r"""
$REDE = '%s'; $instalou = $null; $padrao = $null; $svc = [pscustomobject]@{ StartType = 'Manual'; Status = 'Stopped' }
$a = $ast.Find({ param($a) $a -is [Management.Automation.Language.AssignmentStatementAst] -and $a.Extent.Text -like '$e = @{*' }, $true)
. ([scriptblock]::Create($a.Extent.Text))
"rede=$($e.rede)"
""" % NET)
        self.assertIn("rede=" + NET, out)

    def test_pasta_que_ja_existia_nao_fica_com_o_dono_antigo(self):
        """O desligar automático roda como SYSTEM a partir dela."""
        out = self.ps(r"""
function icacls { "icacls $args" }
$ast.FindAll({ param($a) $a -is [Management.Automation.Language.CommandAst] -and $a.GetCommandName() -eq 'icacls' -and
               $a.Extent.Text -like '*$pasta*' }, $true) | ForEach-Object { . ([scriptblock]::Create($_.Extent.Text)) }
""")
        steps = [line.split(self.dir)[-1].strip() for line in out.splitlines() if line.strip()]
        self.assertEqual([s.split()[0] for s in steps], ["/setowner", "/reset", "/inheritance:r"])

    def test_desligar_sai_da_rede_em_que_entrou(self):
        saiu, chaves = self.desligar({"rede": NET, "entrouNaRede": True, "inicio": "Manual"})
        self.assertEqual(saiu, ["leave", NET])
        self.assertEqual(chaves, ["ssh-ed25519 BBBB dono"])

    def test_desligar_nao_sai_de_rede_que_ja_era_do_dono(self):
        saiu, _ = self.desligar({"rede": NET, "entrouNaRede": False, "inicio": "Manual"})
        self.assertEqual(saiu, [])


if __name__ == "__main__":
    unittest.main()
