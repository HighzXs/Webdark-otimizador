# Rode no SEU computador. Cria a sua chave (se não existir) e a pasta que você manda para o amigo.
# Uso: powershell -ExecutionPolicy Bypass -File remoto\gerar.ps1
$ErrorActionPreference = 'Stop'
$aqui = Split-Path -Parent $MyInvocation.MyCommand.Path
$chave = Join-Path $env:USERPROFILE '.ssh\webdark_suporte'
if (-not (Test-Path $chave)) {
    New-Item -ItemType Directory -Force (Split-Path $chave) | Out-Null
    cmd /c "ssh-keygen -q -t ed25519 -N `"`" -C webdark-suporte -f `"$chave`""
}
$cli = "${env:ProgramFiles(x86)}\ZeroTier\One\zerotier-cli.bat"
$rede = Read-Host 'ID da sua rede ZeroTier (16 letras e números)'
if ($rede -notmatch '^[0-9a-fA-F]{16}$') { throw 'ID de rede inválido.' }
$meuIp = Read-Host 'IP deste computador na rede ZeroTier (veja em my.zerotier.com)'
[ipaddress]$meuIp | Out-Null
$saida = Join-Path $aqui 'saida'
New-Item -ItemType Directory -Force $saida | Out-Null
$publica = (Get-Content "$chave.pub" -Raw).Trim()
$texto = (Get-Content (Join-Path $aqui 'acesso.ps1') -Raw -Encoding UTF8).Replace('__CHAVE__', $publica).Replace('__MEUIP__', $meuIp).Replace('__REDE__', $rede)
$texto | Set-Content (Join-Path $saida 'acesso.ps1') -Encoding UTF8
foreach ($par in @(@('LIGAR ACESSO', 'ligar'), @('DESLIGAR ACESSO', 'desligar'))) {
    "@echo off`r`npowershell -NoProfile -Command `"Start-Process powershell -Verb RunAs -ArgumentList '-NoProfile -NoExit -ExecutionPolicy Bypass -File \`"%~dp0acesso.ps1\`" $($par[1])'`"" |
        Set-Content (Join-Path $saida "$($par[0]).bat") -Encoding Ascii
}
Write-Host "`nMande a pasta $saida para o seu amigo. Depois que ele rodar o LIGAR, conecte com:"
Write-Host "  ssh -i `"$chave`" USUARIO@IP-DELE     (a tela dele mostra os dois)"
