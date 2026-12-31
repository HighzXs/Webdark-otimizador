"""Janela "o que mudou", mostrada uma vez depois de atualizar. A cada versão com novidade, troque VERSAO e as listas."""
import os

import paths

VERSAO = "1.5.0"

NOVO = {
    "version": VERSAO,
    "groups": [
        ["Chegou", [
            "Início com a fila do que fazer e a nota do PC.",
            "Limitações: mostra se processador, placa de vídeo, memória ou disco estão segurando o PC.",
            "Travadas: avisa quando o PC engasgou e o que aconteceu na hora.",
            "Benchmark com Cinebench e FurMark.",
            "Drivers antigos: acha e apaga o que ocupa espaço.",
            "Processos: o que dá para fechar agora.",
            "Gerar logs para perguntar a uma IA.",
            "Botão para procurar atualização da Dock.",
        ]],
        ["Melhorou", [
            "Menu mais curto, com as telas agrupadas.",
            "Abre como administrador e fica instalado em Arquivos de Programas.",
            "Desfazer dos ajustes mais seguro.",
            "Aviso quando o disco passa de 80% de uso.",
            "Apps sem uso agora fica na tela Limpeza.",
        ]],
        ["Saiu", [
            "A cor verde-limão. A nova é roxa, e dá para trocar em Configurações.",
        ]],
    ],
}

# arquivos que só existem em quem já usava o app (preferences.json não serve: a instalação nova já o grava)
_USO = ("cache.json", "history.json", "usage.json", "settings.json", "travadas.json", "tweak_prev.json")


def pendente(prefs):
    """NOVO se esta pessoa atualizou e ainda não viu; None caso contrário. Instalação nova é marcada como vista."""
    if prefs.get("news_seen") == VERSAO:
        return None
    if any(os.path.exists(os.path.join(paths.data_dir(), f)) for f in _USO):
        return NOVO
    prefs["news_seen"] = VERSAO
    return None
