"""Arquivo JSON do WebDark que não se perde: grava num temporário e troca de uma vez, um por vez.

Serve para o que não dá para ler de novo do Windows: os valores antigos do desfazer (tweakstore, svcopt) e as escolhas
da pessoa (settings). Para mudar algo que já está no arquivo use edit(): ler, mudar e gravar fica numa vez só, então
duas telas ao mesmo tempo não apagam o que a outra guardou.
"""
import contextlib
import json
import os
import threading
import time

_TRIES, _WAIT = 6, 0.05        # antivírus e backup seguram o arquivo por um instante


def _patient(fn):
    """Repete enquanto outro programa segura o arquivo."""
    for left in range(_TRIES - 1, -1, -1):
        try:
            return fn()
        except PermissionError:
            if not left:
                raise
            time.sleep(_WAIT)


class JsonFile:
    def __init__(self, path):
        self._path = path                 # função: a pasta só é conhecida na hora de usar
        self._lock = threading.RLock()

    def _read(self):
        """Levanta OSError se o arquivo existe mas não dá para ler (é diferente de estar vazio)."""
        path = self._path()

        def go():
            with open(path, encoding="utf-8") as f:
                return f.read()
        try:
            data = json.loads(_patient(go))
            if isinstance(data, dict):
                return data
        except FileNotFoundError:
            return {}
        except ValueError:
            pass
        # estragado (o PC desligou no meio, por exemplo): fica ao lado, para ainda dar para recuperar à mão
        _patient(lambda: os.replace(path, f"{path}.estragado-{int(time.time())}"))
        return {}

    def load(self):
        with self._lock:
            try:
                return self._read()
            except OSError:
                return {}

    def save(self, data):
        """Troca o arquivo inteiro. Se falhar levanta OSError e o arquivo antigo continua valendo."""
        with self._lock:
            text = self._text(data)       # antes de abrir: um erro aqui não pode deixar o arquivo pela metade
            path = self._path()
            tmp = f"{path}.{os.getpid()}.tmp"
            try:
                with open(tmp, "w", encoding="utf-8") as f:
                    f.write(text)
                    f.flush()
                    os.fsync(f.fileno())
                _patient(lambda: os.replace(tmp, path))
            except OSError:
                with contextlib.suppress(OSError):
                    os.remove(tmp)
                raise

    @staticmethod
    def _text(data):
        for _ in range(20):
            try:
                return json.dumps(data, ensure_ascii=False)
            except RuntimeError:          # outra thread mexeu no dicionário bem na hora
                time.sleep(0.005)
        return json.dumps(data, ensure_ascii=False)

    @contextlib.contextmanager
    def edit(self):
        """with arquivo.edit() as d: ... muda `d` e grava no fim (só se mudou). Um erro no meio não grava nada."""
        with self._lock:
            data = self._read()
            before = self._text(data)
            yield data
            if self._text(data) != before:
                self.save(data)
