"""Segurar apps pesados em segundo plano durante o jogo (Modo game > "Segurar apps pesados"; começa desligado).

Ideia do ProBalance (Process Lasso): um programa fora do jogo que fica comendo CPU por várias leituras seguidas
desce para prioridade "abaixo do normal". Ele continua rodando; só passa a esperar quando o jogo precisa do
processador. No fim do jogo, cada um volta à prioridade que tinha.

Nunca mexe em: o jogo e tudo da pasta dele (e os filhos do processo), o Windows (pasta do Windows e nomes do
sistema), antivírus, anti-cheat, drivers de vídeo/áudio, o próprio WebDark, processos tocando som ou no microfone,
apps que o Modo game já cuida (Discord, navegadores… em gamemode.GROUPS) e processos com prioridade fora do normal
(alguém escolheu aquela prioridade de propósito).

O registro do que foi mexido vai no gamemode.json (chave "calm") antes de mexer, para desfazer se o WebDark fechar
à força. `pick` é pura (testável sem Windows).
"""
import os
import time

import psutil

HOG_PCT = 15.0          # % de UM núcleo, medido entre duas leituras
HITS = 2                # leituras seguidas acima do limite antes de mexer
MAX_HELD = 8            # no máximo tantos processos segurados de uma vez
NORMAL = getattr(psutil, "NORMAL_PRIORITY_CLASS", 0x20)
BELOW = getattr(psutil, "BELOW_NORMAL_PRIORITY_CLASS", 0x4000)


def pick(rows, hits, game_dir, skip_pids, protected, held):
    """rows: [{"key": (pid, ct), "pid", "name", "exe", "pct", "nice"}]. hits: {(pid, ct): n} da leitura anterior.
    game_dir: pasta do jogo (minúsculas, sem barra no fim) ou "". skip_pids: PIDs que não podem ser tocados.
    protected(name, exe) -> bool. held: {(pid, ct)} já segurados.
    -> (novos hits, [rows a segurar]) do mais pesado ao mais leve."""
    new_hits, out = {}, []
    for r in rows:
        name, exe = (r.get("name") or "").lower(), (r.get("exe") or "").lower()
        if r["pid"] in skip_pids or r["key"] in held or not name:
            continue
        if r.get("nice") != NORMAL:
            continue                                   # abaixo, acima ou tempo real: escolha de alguém, não mexe
        if game_dir and (exe.startswith(game_dir + "\\") or exe.startswith(game_dir + "/")):
            continue
        if protected(name, exe):
            continue
        if (r.get("pct") or 0) < HOG_PCT:
            continue
        n = hits.get(r["key"], 0) + 1
        new_hits[r["key"]] = n
        if n >= HITS:
            out.append(r)
    out.sort(key=lambda r: -(r.get("pct") or 0))
    return new_hits, out


RECORDERS = ("obs64", "obs32", "obs.exe", "streamlabs", "medal", "outplayed", "xsplit", "nvcontainer", "shadowplay",
             "amdow", "radeonsoftware", "gamebar", "bdcam", "action_x64", "twitchstudio")   # gravar/transmitir


def _default_protected(name, exe):
    if any(r in name for r in RECORDERS):
        return True                                    # gravando o jogo: abaixo do normal derruba quadros
    try:
        import usage
        if name in usage.PROTECTED or any(p in name or p in exe for p in usage.PROTECTED_PARTS):
            return True
    except Exception:
        return True                                    # sem a lista de proteção: não mexe em nada
    win = (os.environ.get("SystemRoot") or r"C:\Windows").lower()
    return exe.startswith(win + "\\") or not exe


class BgCalm:
    """Criado e usado só na thread do Modo game. save(held) grava o registro (gamemode._write)."""

    def __init__(self, save=None, protected=None):
        self._save = save or (lambda held: None)
        self._protected = protected or _default_protected
        self._prev = {}                     # (pid, ct) -> (segundos de CPU, hora)
        self._hits = {}
        self.held = {}                      # "pid" -> {"ct", "name", "prio"}

    def _sample(self):
        now, rows, seen = time.monotonic(), [], {}
        # só o barato para todos (nome, hora de criação, tempo de CPU); caminho e prioridade só de quem passou do limite
        for p in psutil.process_iter(["name", "create_time", "cpu_times"]):
            info = p.info
            ct, cpu = info.get("create_time"), info.get("cpu_times")
            if ct is None or cpu is None:
                continue
            key = (p.pid, ct)
            used = cpu.user + cpu.system
            seen[key] = (used, now)
            last = self._prev.get(key)
            if last is None or now - last[1] <= 0:
                continue
            pct = (used - last[0]) / (now - last[1]) * 100.0
            if pct < HOG_PCT:
                continue
            try:
                exe, nice = p.exe() or "", p.nice()
            except (psutil.Error, OSError):
                continue
            rows.append({"key": key, "pid": p.pid, "name": info.get("name") or "", "exe": exe, "nice": nice, "pct": pct})
        self._prev = seen
        return rows

    def tick(self, game_pid, game_exe, skip_pids):
        """Uma leitura durante o jogo. -> nomes que foram segurados agora (para o registro do Modo game)."""
        skip = set(skip_pids) | {os.getpid(), game_pid}
        try:
            me = psutil.Process(os.getpid())
            skip |= {c.pid for c in me.children(recursive=True)}
            skip |= {c.pid for c in psutil.Process(game_pid).children(recursive=True)}
        except psutil.Error:
            pass
        rows = self._sample()
        game_dir = os.path.dirname((game_exe or "").lower())
        held_keys = {(int(k), v["ct"]) for k, v in self.held.items()}
        self._hits, picks = pick(rows, self._hits, game_dir, skip, self._protected, held_keys)
        done = []
        for r in picks[:max(0, MAX_HELD - len(self.held))]:
            self.held[str(r["pid"])] = {"ct": r["key"][1], "name": r["name"], "prio": NORMAL}
            self._save(self.held)                            # grava antes de mexer
            try:
                psutil.Process(r["pid"]).nice(BELOW)
                done.append(r["name"])
            except (psutil.Error, OSError):
                self.held.pop(str(r["pid"]), None)
                self._save(self.held)
        return done

    @staticmethod
    def undo_one(pid, rec):
        """Volta a prioridade se ainda é o mesmo processo e ainda está como o WebDark deixou."""
        try:
            p = psutil.Process(int(pid))
            if abs(p.create_time() - float(rec.get("ct", 0))) > 0.01:
                return
            if p.nice() == BELOW:
                p.nice(int(rec.get("prio", NORMAL)))
        except (psutil.Error, OSError, ValueError, TypeError):
            pass

    def restore(self):
        held, self.held = self.held, {}
        for pid, rec in held.items():
            self.undo_one(pid, rec)
        self._hits, self._prev = {}, {}
        self._save(self.held)
        return len(held)
