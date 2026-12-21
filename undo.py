"""Voltar tudo o que o WebDark mudou nos ajustes e serviços.

Só entra o que o app tem registro de ter feito: o valor anterior guardado (tweakstore), o tipo de início guardado dos
serviços (svcopt) ou a marca "applied:" (ajustes com comando próprio). O que já estava assim antes fica como está.
"""
import regtweaks
import svcopt
import system
import tweakstore
import tweaks


def mark(key, on, ok=True):
    """Chamado depois de cada ajuste ligado ou desligado pela pessoa."""
    if not ok:
        return
    if on:
        tweakstore.set_value("applied:" + key, True)
    else:
        tweakstore.drop("applied:" + key)


def _records(key):
    return ("applied:" + key, "reg:" + key, "user:" + key, key)


def pending():
    """-> [{"key", "name", "kind"}] do que dá para voltar."""
    out, orig = [], svcopt._load_orig()
    for kind, group in (("user", tweaks.make_tweaks()), ("reg", regtweaks.REG_TWEAKS), ("sys", system.SYS_TWEAKS)):
        for t in group:
            ours = any(tweakstore.get(k) is not None for k in _records(t.key))
            if kind == "sys":
                ours = ours or any(n in orig for n in t.on_modes)
            if ours:
                out.append({"key": t.key, "name": t.name, "kind": kind})
    return out


def run(admin, progress=None):
    """-> {"done": [...], "failed": [...]} (nomes). Sem administrador, só os do usuário."""
    done, failed = [], []
    find = {"user": {t.key: t for t in tweaks.make_tweaks()}, "reg": {t.key: t for t in regtweaks.REG_TWEAKS},
            "sys": {t.key: t for t in system.SYS_TWEAKS}}
    todo = pending()
    for i, item in enumerate(todo, 1):
        if progress:
            progress({"i": i, "n": len(todo), "name": item["name"]})
        t = find[item["kind"]][item["key"]]
        try:
            if item["kind"] == "user":
                t.apply(False)
                ok = True
            elif not admin:
                ok = False
            elif item["kind"] == "reg":
                ok = regtweaks.apply(t, False)[0]
            else:
                ok = system.apply_tweak(t, False)[0]
        except Exception:
            ok = False
        (done if ok else failed).append(item["name"])
        mark(item["key"], False, ok)
    if admin and svcopt.disabled_by_app():          # serviços desligados fora dos ajustes (tela Processos)
        back, total = svcopt.restore_all()
        if back:
            done.append(f"{back} serviços")
        if back < total:
            failed.append(f"{total - back} serviços")
    return {"done": done, "failed": failed}
