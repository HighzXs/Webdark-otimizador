"""Junta os valores antigos que a beta guardou na pasta dela com os do WebDark normal.

As duas edições mexem no mesmo Windows, então o "desfazer" (tweakstore, svcopt) agora usa um arquivo só. Antes a beta tinha
o dela, e o normal não sabia voltar o que a beta mudou.
"""
import json
import os

import paths
import svcopt
import tweakstore


def _pieces(value):
    """Valores do registro guardados um a um ({"HKCU|caminho|nome": antigo}): esses podem se somar."""
    return isinstance(value, dict) and all("|" in k for k in value)


def _merge(into, extra):
    """O que o normal já tinha vale mais: foi guardado antes."""
    for key, value in extra.items():
        have = into.setdefault(key, value)
        if have is value:
            continue
        if isinstance(have, list) and isinstance(value, list):
            have.extend(x for x in value if x not in have)
        elif _pieces(have) and _pieces(value):
            for k, v in value.items():
                have.setdefault(k, v)


def juntar():
    """Na abertura, com uma edição só aberta. O arquivo da beta só sai depois que o conteúdo está gravado no outro."""
    for name, edit in (("tweak_prev.json", tweakstore.edit), ("services.json", svcopt.edit_orig)):
        path = os.path.join(paths.appdata(), paths.BETA, name)
        try:
            with open(path, encoding="utf-8") as f:
                extra = json.load(f)
            if isinstance(extra, dict):
                with edit() as d:
                    _merge(d, extra)
                os.remove(path)
        except (OSError, ValueError):
            pass                                  # não tem, ou não deu agora: tenta na próxima abertura
