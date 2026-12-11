"""Energia de jogo: plano de desempenho só enquanto o jogo está aberto (usado pelo Modo game, gamemode.py).

PC de mesa: ativa o plano "Desempenho máximo" (se existir) ou "Alto desempenho" e volta ao anterior quando o jogo fecha.
Notebook (ou PC sem esses planos): no plano Equilibrado, usa o modo de energia do Windows 10/11 ("Melhor desempenho",
o mesmo do controle da bateria), que não esquenta o notebook parado porque só vale durante o jogo.

Tudo por powrprof.dll (ctypes): sem PowerShell e sem powercfg, não precisa de administrador. `apply()` devolve um
registro pequeno que o Modo game grava em disco antes de mudar; `undo(rec)` desfaz, também depois de um fechamento à força.
`undo` só volta se o plano ainda for o que o WebDark colocou: se você trocou no meio do jogo, a sua escolha fica.
"""
import ctypes
import uuid

BALANCED = "381b4222-f694-41f0-9685-ff5bb260df2e"
HIGH = "8c5e7fda-e8bf-4a96-9a85-a6e23a8c635c"
ULTIMATE = "e9a42b02-d5df-448d-aa00-03f14749eb61"
OVERLAY_BEST = "ded574b5-45a0-4f42-8737-46345c09c238"      # modo de energia "Melhor desempenho"
FAST = (ULTIMATE, HIGH)
NAMES = {HIGH: "Alto desempenho", ULTIMATE: "Desempenho máximo", OVERLAY_BEST: "Melhor desempenho"}


class GUID(ctypes.Structure):
    _fields_ = [("Data1", ctypes.c_uint32), ("Data2", ctypes.c_uint16), ("Data3", ctypes.c_uint16), ("Data4", ctypes.c_ubyte * 8)]

    @classmethod
    def of(cls, s):
        g = cls()
        ctypes.memmove(ctypes.byref(g), uuid.UUID(s).bytes_le, 16)
        return g

    def text(self):
        return str(uuid.UUID(bytes_le=bytes(ctypes.string_at(ctypes.byref(self), 16))))


try:
    _pp = ctypes.WinDLL("powrprof")
    _k32 = ctypes.WinDLL("kernel32")
    _pp.PowerGetActiveScheme.argtypes = [ctypes.c_void_p, ctypes.POINTER(ctypes.POINTER(GUID))]
    _pp.PowerSetActiveScheme.argtypes = [ctypes.c_void_p, ctypes.POINTER(GUID)]
    _k32.LocalFree.argtypes = [ctypes.c_void_p]
except (OSError, AttributeError):
    _pp = None
# modo de energia (overlay): Windows 10 1709 em diante; funções sem documentação oficial, mas estáveis desde então
_ov_get = getattr(_pp, "PowerGetEffectiveOverlayScheme", None) if _pp else None
_ov_set = getattr(_pp, "PowerSetActiveOverlayScheme", None) if _pp else None


def active():
    """GUID (texto) do plano ativo, ou None."""
    if _pp is None:
        return None
    p = ctypes.POINTER(GUID)()
    if _pp.PowerGetActiveScheme(None, ctypes.byref(p)) != 0 or not p:
        return None
    try:
        return p.contents.text()
    finally:
        _k32.LocalFree(p)


def _set(guid):
    return _pp is not None and _pp.PowerSetActiveScheme(None, ctypes.byref(GUID.of(guid))) == 0


def overlay():
    """GUID do modo de energia em uso (o "zero" é o equilibrado), ou None se o Windows não tem."""
    if _ov_get is None:
        return None
    g = GUID()
    try:
        return g.text() if _ov_get(ctypes.byref(g)) == 0 else None
    except OSError:
        return None


def _set_overlay(guid):
    if _ov_set is None:
        return False
    try:
        return _ov_set(GUID.of(guid)) == 0
    except OSError:
        return False


def apply(laptop):
    """Liga a energia de jogo. -> registro {"kind", "old", "new"} para o `undo`, ou None se nada mudou."""
    cur = active()
    if not cur or cur in FAST:
        return None                                        # já está em desempenho: nada a fazer
    if not laptop:
        for g in FAST:
            if _set(g):
                return {"kind": "plan", "old": cur, "new": g}
    if cur == BALANCED:
        old = overlay()
        if old is not None and old != OVERLAY_BEST and _set_overlay(OVERLAY_BEST):
            return {"kind": "overlay", "old": old, "new": OVERLAY_BEST}
    return None


def undo(rec):
    """Volta ao que estava. Só se ainda estiver o que o WebDark pôs (você pode ter trocado no meio do jogo).
    -> True se não sobrou nada para desfazer (voltou, ou você já tinha trocado); False se a volta falhou
    e o registro deve ficar guardado para tentar de novo."""
    if not isinstance(rec, dict):
        return True
    try:
        if rec.get("kind") == "plan":
            cur = active()
            if cur is None:
                return False                                # não deu para ler: guarda e tenta depois
            return cur != rec.get("new") or _set(rec["old"])
        if rec.get("kind") == "overlay":
            cur = overlay()
            if cur is None:
                return False
            return cur != rec.get("new") or _set_overlay(rec["old"])
    except (OSError, ValueError, KeyError, TypeError):
        return False
    return True


def name(rec):
    return NAMES.get((rec or {}).get("new"), "Desempenho")
