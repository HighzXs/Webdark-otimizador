"""Windows de mentira para os testes: registro e agendador de tarefas na memória."""
import contextlib


class Reg:
    """O pedaço do winreg que o instalador usa. As chaves são (raiz, caminho) num dicionário."""
    HKEY_CURRENT_USER, HKEY_LOCAL_MACHINE = "HKCU", "HKLM"
    KEY_READ, KEY_SET_VALUE = 1, 2
    REG_SZ, REG_DWORD = 1, 4

    def __init__(self):
        self.keys = {}

    @contextlib.contextmanager
    def _ctx(self, key):
        yield key

    def OpenKey(self, root, path, _r=0, _access=1):
        if (root, path) not in self.keys:
            raise FileNotFoundError(path)
        return self._ctx((root, path))

    def CreateKey(self, root, path):
        self.keys.setdefault((root, path), {})
        return self._ctx((root, path))

    def QueryValueEx(self, key, name):
        if name not in self.keys[key]:
            raise FileNotFoundError(name)
        return self.keys[key][name], 1

    def SetValueEx(self, key, name, _r, _typ, value):
        self.keys[key][name] = value

    def DeleteValue(self, key, name):
        if self.keys[key].pop(name, None) is None:
            raise FileNotFoundError(name)

    def DeleteKey(self, root, path):
        if self.keys.pop((root, path), None) is None:
            raise FileNotFoundError(path)

    def get(self, root, path, name):
        return self.keys.get((root, path), {}).get(name)


class Tasks:
    """schtasks: guarda o XML que foi criado."""

    def __init__(self):
        self.xml, self.ran, self.fail = {}, [], False

    def __call__(self, *args):
        name = args[args.index("/tn") + 1]
        if self.fail:
            return 1, "ERRO"
        if args[0] == "/create":
            with open(args[args.index("/xml") + 1], encoding="utf-16") as f:
                self.xml[name] = f.read()
            return 0, ""
        if name not in self.xml:
            return 1, "ERRO"
        if args[0] == "/delete":
            del self.xml[name]
        elif args[0] == "/run":
            self.ran.append(name)
        return 0, self.xml.get(name, "")
