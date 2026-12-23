"""O que decidir antes de criar a janela: instalar, pedir administrador, mudar de pasta e qual WebDark fica aberto."""
import backend as bk
import bench
import betaswap
import installer
import settings
import single
import version


def prepare(argv, title):
    """True = este processo segue e abre o app. False = já tem outro cuidando disso: sair."""
    autostart, elevated, benchmark = (a in argv for a in (installer.AUTOSTART_ARG, "--elevated", bench.ARG))
    normal = not version.BETA and installer.is_frozen()
    if normal and not elevated and not installer.is_installed_copy() and not installer.is_old_copy():
        if installer.offer(settings.load()):   # .exe solto: oferece instalar (menu Iniciar) e abre a cópia instalada
            return False
    if autostart and bench.pending():
        return False                           # a tarefa do benchmark abre a cópia elevada
    if not autostart and not benchmark and single.admin_running():
        single.ask_show()                      # já está aberto como administrador: só aparece, sem aviso do Windows
        return False
    # sempre como administrador: sem isso não fecha nem pausa o que roda elevado. No login quem abre é a tarefa agendada,
    # que já vem com permissão; sem ela (conta comum, instalação antiga) fica sem, para não ter aviso toda vez que liga.
    # Se você recusar o aviso, abre normal.
    if not autostart and not elevated and not bk.is_admin() and bk.relaunch_as_admin():
        return False
    if version.BETA:
        if not betaswap.take_over():
            return False
    elif betaswap.beta_running():
        return False                           # a beta está no lugar; ela reabre este quando fechar
    admin = bk.is_admin()
    if normal and admin and installer.is_old_copy() and not bench.pending() and installer.migrate(autostart):
        return False
    # aberto pela pessoa como administrador: o que estiver escondido sem permissão fecha e este assume
    if not (single.take(20) if admin and not autostart else single.acquire(12 if elevated or benchmark else 0)):
        if not autostart and not single.ask_show():
            single.focus_existing(title)
        return False
    single.announce(admin)
    return True
