# Liga ou desliga o acesso de suporte por SSH, só pela rede ZeroTier e só com a chave de quem gerou este arquivo.
# Precisa de administrador. Desliga sozinho depois de 8 horas.
param([Parameter(Mandatory = $true)][ValidateSet('ligar', 'desligar')][string]$Acao)
$ErrorActionPreference = 'Stop'
$CHAVE = '__CHAVE__'
$MEUIP = '__MEUIP__'
$REDE = '__REDE__'
$HORAS = 8
$pasta = Join-Path $env:ProgramData 'WebDarkSuporte'
$estado = Join-Path $pasta 'estado.json'
$ssh = Join-Path $env:ProgramData 'ssh'
$chaves = Join-Path $ssh 'administrators_authorized_keys'
$config = Join-Path $ssh 'sshd_config'
$regra = 'WebDark-Suporte-SSH'
$tarefa = 'WebDarkSuporteDesligar'
$cli = "${env:ProgramFiles(x86)}\ZeroTier\One\zerotier-cli.bat"

function Desligar-Acesso {
    if (-not (Test-Path $estado)) { Write-Host 'O acesso já está desligado.'; return }
    $e = Get-Content $estado -Raw | ConvertFrom-Json
    Stop-Service sshd -Force -ErrorAction SilentlyContinue
    Get-Process sshd, sshd-session -ErrorAction SilentlyContinue | Stop-Process -Force   # derruba quem ainda está conectado
    if (Test-Path $chaves) {
        $resto = @(Get-Content $chaves | Where-Object { $_ -notlike '*webdark-suporte*' })
        if ($resto.Count) { $resto | Set-Content $chaves -Encoding Ascii } else { Remove-Item $chaves -Force }
    }
    Remove-NetFirewallRule -Name $regra -ErrorAction SilentlyContinue
    if (Test-Path "$pasta\sshd_config.antes") { Copy-Item "$pasta\sshd_config.antes" $config -Force }
    if ($e.regraPadrao) { Enable-NetFirewallRule -Name 'OpenSSH-Server-In-TCP' -ErrorAction SilentlyContinue }
    Set-Service sshd -StartupType $e.inicio -ErrorAction SilentlyContinue
    if ($e.rodava) { Start-Service sshd -ErrorAction SilentlyContinue }
    $sair = if ($e.rede) { $e.rede } else { $REDE }   # o app abre o desligar sem código: vale a rede anotada no ligar
    if ($e.entrouNaRede -and (Test-Path $cli)) { & $cli leave $sair | Out-Null }
    if ($e.instalouSsh) { Remove-WindowsCapability -Online -Name $e.instalouSsh | Out-Null }
    Unregister-ScheduledTask -TaskName $tarefa -Confirm:$false -ErrorAction SilentlyContinue
    Remove-Item $estado, "$pasta\sshd_config.antes" -Force -ErrorAction SilentlyContinue
    Write-Host 'Acesso desligado. O ZeroTier continua instalado; desinstale em Aplicativos se quiser.'
}

if ($Acao -eq 'desligar') { Desligar-Acesso; return }

Write-Host 'Isto deixa a pessoa que te mandou este arquivo ADMINISTRAR este computador e ver seus arquivos,'
Write-Host "pela rede ZeroTier, por até $HORAS horas. Só continue se você conhece e confia nela."
if ((Read-Host 'Digite SIM para continuar') -ne 'SIM') { Write-Host 'Nada foi mudado.'; return }
if (Test-Path $estado) { Write-Host 'O acesso já está ligado. Rode o DESLIGAR primeiro.'; return }
New-Item -ItemType Directory -Force $pasta | Out-Null
# a pasta pode já existir, criada por outro programa: dono e permissões recomeçam do zero
icacls $pasta /setowner '*S-1-5-32-544' /T | Out-Null
icacls $pasta /reset /T | Out-Null
icacls $pasta /inheritance:r /grant '*S-1-5-32-544:(OI)(CI)F' '*S-1-5-18:(OI)(CI)F' | Out-Null

$cap = Get-WindowsCapability -Online -Name 'OpenSSH.Server*' | Select-Object -First 1
$instalou = $null
if ($cap.State -ne 'Installed') { Add-WindowsCapability -Online -Name $cap.Name | Out-Null; $instalou = $cap.Name }
$svc = Get-Service sshd
$padrao = Get-NetFirewallRule -Name 'OpenSSH-Server-In-TCP' -ErrorAction SilentlyContinue
$e = @{ instalouSsh = $instalou; inicio = "$($svc.StartType)"; rodava = (-not $instalou -and $svc.Status -eq 'Running')
        regraPadrao = [bool](-not $instalou -and $padrao -and "$($padrao.Enabled)" -eq 'True'); entrouNaRede = $false; rede = $REDE }
$e | ConvertTo-Json | Set-Content $estado -Encoding UTF8
Copy-Item $MyInvocation.MyCommand.Path "$pasta\acesso.ps1" -Force
# o desligar automático é agendado antes de abrir qualquer coisa
$acaoTarefa = New-ScheduledTaskAction -Execute 'powershell.exe' -Argument "-NoProfile -ExecutionPolicy Bypass -File `"$pasta\acesso.ps1`" desligar"
$quando = New-ScheduledTaskTrigger -Once -At (Get-Date).AddHours($HORAS)
$ajustes = New-ScheduledTaskSettingsSet -StartWhenAvailable -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries
Register-ScheduledTask -TaskName $tarefa -Action $acaoTarefa -Trigger $quando -Settings $ajustes -User 'SYSTEM' -RunLevel Highest -Force | Out-Null

if (-not (Test-Path $cli)) {
    winget install --id ZeroTier.ZeroTierOne -e --accept-package-agreements --accept-source-agreements
    Start-Sleep -Seconds 8
}
if (-not (Test-Path $cli)) { Desligar-Acesso; throw 'Não consegui instalar o ZeroTier.' }
if (-not ((& $cli listnetworks) -match $REDE)) { & $cli join $REDE | Out-Null; $e.entrouNaRede = $true; $e | ConvertTo-Json | Set-Content $estado -Encoding UTF8 }

# a regra padrão (aberta para qualquer rede) sai ANTES da primeira partida, que ainda aceita senha
Disable-NetFirewallRule -Name 'OpenSSH-Server-In-TCP' -ErrorAction SilentlyContinue
Start-Service sshd          # a primeira partida cria o sshd_config
Stop-Service sshd -Force
Copy-Item $config "$pasta\sshd_config.antes" -Force
# só chave, nunca senha (as primeiras linhas valem mais que as de baixo)
@('PasswordAuthentication no', 'KbdInteractiveAuthentication no', 'PubkeyAuthentication yes') + (Get-Content $config) |
    Set-Content $config -Encoding Ascii
Add-Content $chaves "from=`"$MEUIP`" $CHAVE" -Encoding Ascii
icacls $chaves /inheritance:r /grant '*S-1-5-32-544:F' '*S-1-5-18:F' | Out-Null
New-NetFirewallRule -Name $regra -DisplayName 'WebDark suporte (SSH)' -Direction Inbound -Protocol TCP -LocalPort 22 -RemoteAddress $MEUIP -Action Allow | Out-Null
Set-Service sshd -StartupType Manual
Start-Service sshd

Write-Host "`nLIGADO por $HORAS horas. Passe para quem vai ajudar:"
Write-Host "  usuário: $env:USERNAME"
Write-Host "  IP ZeroTier (aparece depois que ele aprovar você em my.zerotier.com):"
& $cli listnetworks | Select-String $REDE | ForEach-Object { Write-Host "  $_" }
Write-Host 'Para desligar antes: abra o "DESLIGAR ACESSO".'
