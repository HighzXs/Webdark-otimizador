"""Medidor de rede por app: processo à parte, só funciona como administrador.

Abre uma sessão ETW em tempo real (SESSION) só com o provedor Microsoft-Windows-Kernel-Network (envio e recebimento
TCP e UDP, IPv4 e IPv6), soma os bytes de cada PID e escreve uma linha JSON por segundo na saída padrão:
    {"t": 1733400000.0, "dt": 1.0, "pids": {"1234": [recebidos, enviados]}}
Se o Windows não deixar ligar a sessão, escreve {"error": "...", "code": N} e sai.

Quem abre: netopt.NetMon (app principal), com "--netmon" (webapp.py chama main()). Tráfego do PC com ele mesmo
(127.0.0.1 e ::1) fica de fora. Este processo sai sozinho quando a entrada padrão fecha (o app pediu para parar ou
fechou), quando o processo pai ("--parent PID") some, ou com Ctrl+C / Ctrl+Break. A sessão é parada na saída e,
se sobrou uma de uma execução que foi morta, é parada no começo. stop_session() serve de reserva para o app principal.
"""
import atexit
import ctypes
import json
import signal
import struct
import sys
import threading
import time
import uuid
from ctypes import wintypes

SESSION = "WebDarkNetMon"
PROVIDER = "{7DD42A49-5329-4832-8DFD-43D979153A88}"      # Microsoft-Windows-Kernel-Network
KEYWORDS = 0x10 | 0x20                                   # KERNEL_NETWORK_KEYWORD_IPV4 | _IPV6
# id do evento -> (sentido, bytes de cada endereço). Sentido 0 = recebido, 1 = enviado.
# 10/11 TCPv4, 26/27 TCPv6, 42/43 UDPv4, 58/59 UDPv6 (envio/recebimento). Conexão, retransmissão e "copy" ficam de fora.
EVENTS = {10: (1, 4), 11: (0, 4), 26: (1, 16), 27: (0, 16), 42: (1, 4), 43: (0, 4), 58: (1, 16), 59: (0, 16)}

WNODE_FLAG_TRACED_GUID = 0x00020000
EVENT_TRACE_REAL_TIME_MODE = 0x00000100
EVENT_TRACE_CONTROL_QUERY = 0
EVENT_TRACE_CONTROL_STOP = 1
EVENT_CONTROL_CODE_ENABLE_PROVIDER = 1
TRACE_LEVEL_VERBOSE = 5
PROCESS_TRACE_MODE_REAL_TIME = 0x00000100
PROCESS_TRACE_MODE_EVENT_RECORD = 0x10000000
ERROR_ALREADY_EXISTS = 183
ERROR_ACCESS_DENIED = 5
INVALID_HANDLES = (0xFFFFFFFFFFFFFFFF, 0x00000000FFFFFFFF)

TRACEHANDLE = ctypes.c_uint64


# ------------------------------------------------------------------ estruturas do Windows (evntrace.h / evntcons.h)
class GUID(ctypes.Structure):
    _fields_ = [("Data1", ctypes.c_uint32), ("Data2", ctypes.c_uint16), ("Data3", ctypes.c_uint16), ("Data4", ctypes.c_ubyte * 8)]

    @classmethod
    def parse(cls, text):
        return cls.from_buffer_copy(uuid.UUID(text).bytes_le)


class WNODE_HEADER(ctypes.Structure):
    _fields_ = [("BufferSize", ctypes.c_ulong), ("ProviderId", ctypes.c_ulong), ("HistoricalContext", ctypes.c_uint64),
                ("TimeStamp", ctypes.c_int64), ("Guid", GUID), ("ClientContext", ctypes.c_ulong), ("Flags", ctypes.c_ulong)]


class EVENT_TRACE_PROPERTIES(ctypes.Structure):
    _fields_ = [("Wnode", WNODE_HEADER), ("BufferSize", ctypes.c_ulong), ("MinimumBuffers", ctypes.c_ulong),
                ("MaximumBuffers", ctypes.c_ulong), ("MaximumFileSize", ctypes.c_ulong), ("LogFileMode", ctypes.c_ulong),
                ("FlushTimer", ctypes.c_ulong), ("EnableFlags", ctypes.c_ulong), ("AgeLimit", ctypes.c_long),
                ("NumberOfBuffers", ctypes.c_ulong), ("FreeBuffers", ctypes.c_ulong), ("EventsLost", ctypes.c_ulong),
                ("BuffersWritten", ctypes.c_ulong), ("LogBuffersLost", ctypes.c_ulong), ("RealTimeBuffersLost", ctypes.c_ulong),
                ("LoggerThreadId", ctypes.c_void_p), ("LogFileNameOffset", ctypes.c_ulong), ("LoggerNameOffset", ctypes.c_ulong)]


class _PropsBuf(ctypes.Structure):
    """EVENT_TRACE_PROPERTIES seguido do espaço para o nome da sessão e do arquivo (o Windows escreve neles)."""
    _fields_ = [("p", EVENT_TRACE_PROPERTIES), ("logger", ctypes.c_wchar * 1024), ("logfile", ctypes.c_wchar * 1024)]


class EVENT_TRACE_HEADER(ctypes.Structure):
    _fields_ = [("Size", ctypes.c_ushort), ("FieldTypeFlags", ctypes.c_ushort), ("Version", ctypes.c_ulong),
                ("ThreadId", ctypes.c_ulong), ("ProcessId", ctypes.c_ulong), ("TimeStamp", ctypes.c_int64),
                ("Guid", GUID), ("ProcessorTime", ctypes.c_uint64)]


class EVENT_TRACE(ctypes.Structure):
    _fields_ = [("Header", EVENT_TRACE_HEADER), ("InstanceId", ctypes.c_ulong), ("ParentInstanceId", ctypes.c_ulong),
                ("ParentGuid", GUID), ("MofData", ctypes.c_void_p), ("MofLength", ctypes.c_ulong), ("ClientContext", ctypes.c_ulong)]


class SYSTEMTIME(ctypes.Structure):
    _fields_ = [(n, ctypes.c_ushort) for n in ("wYear", "wMonth", "wDayOfWeek", "wDay", "wHour", "wMinute", "wSecond", "wMilliseconds")]


class TIME_ZONE_INFORMATION(ctypes.Structure):
    _fields_ = [("Bias", ctypes.c_long), ("StandardName", ctypes.c_wchar * 32), ("StandardDate", SYSTEMTIME),
                ("StandardBias", ctypes.c_long), ("DaylightName", ctypes.c_wchar * 32), ("DaylightDate", SYSTEMTIME),
                ("DaylightBias", ctypes.c_long)]


class TRACE_LOGFILE_HEADER(ctypes.Structure):
    _fields_ = [("BufferSize", ctypes.c_ulong), ("Version", ctypes.c_ulong), ("ProviderVersion", ctypes.c_ulong),
                ("NumberOfProcessors", ctypes.c_ulong), ("EndTime", ctypes.c_int64), ("TimerResolution", ctypes.c_ulong),
                ("MaximumFileSize", ctypes.c_ulong), ("LogFileMode", ctypes.c_ulong), ("BuffersWritten", ctypes.c_ulong),
                ("LogInstanceGuid", GUID), ("LoggerName", ctypes.c_void_p), ("LogFileName", ctypes.c_void_p),
                ("TimeZone", TIME_ZONE_INFORMATION), ("BootTime", ctypes.c_int64), ("PerfFreq", ctypes.c_int64),
                ("StartTime", ctypes.c_int64), ("ReservedFlags", ctypes.c_ulong), ("BuffersLost", ctypes.c_ulong)]


EVENT_RECORD_CALLBACK = ctypes.WINFUNCTYPE(None, ctypes.c_void_p)
BUFFER_CALLBACK = ctypes.WINFUNCTYPE(ctypes.c_ulong, ctypes.c_void_p)


class EVENT_TRACE_LOGFILEW(ctypes.Structure):
    _fields_ = [("LogFileName", ctypes.c_wchar_p), ("LoggerName", ctypes.c_wchar_p), ("CurrentTime", ctypes.c_int64),
                ("BuffersRead", ctypes.c_ulong), ("ProcessTraceMode", ctypes.c_ulong), ("CurrentEvent", EVENT_TRACE),
                ("LogfileHeader", TRACE_LOGFILE_HEADER), ("BufferCallback", BUFFER_CALLBACK), ("BufferSize", ctypes.c_ulong),
                ("Filled", ctypes.c_ulong), ("EventsLost", ctypes.c_ulong), ("EventRecordCallback", EVENT_RECORD_CALLBACK),
                ("IsKernelTrace", ctypes.c_ulong), ("Context", ctypes.c_void_p)]


class EVENT_DESCRIPTOR(ctypes.Structure):
    _fields_ = [("Id", ctypes.c_ushort), ("Version", ctypes.c_ubyte), ("Channel", ctypes.c_ubyte), ("Level", ctypes.c_ubyte),
                ("Opcode", ctypes.c_ubyte), ("Task", ctypes.c_ushort), ("Keyword", ctypes.c_uint64)]


class EVENT_HEADER(ctypes.Structure):
    _fields_ = [("Size", ctypes.c_ushort), ("HeaderType", ctypes.c_ushort), ("Flags", ctypes.c_ushort),
                ("EventProperty", ctypes.c_ushort), ("ThreadId", ctypes.c_ulong), ("ProcessId", ctypes.c_ulong),
                ("TimeStamp", ctypes.c_int64), ("ProviderId", GUID), ("EventDescriptor", EVENT_DESCRIPTOR),
                ("ProcessorTime", ctypes.c_uint64), ("ActivityId", GUID)]


class EVENT_RECORD(ctypes.Structure):
    _fields_ = [("EventHeader", EVENT_HEADER), ("BufferContext", ctypes.c_uint32), ("ExtendedDataCount", ctypes.c_ushort),
                ("UserDataLength", ctypes.c_ushort), ("ExtendedData", ctypes.c_void_p), ("UserData", ctypes.c_void_p),
                ("UserContext", ctypes.c_void_p)]


# posições dentro do EVENT_RECORD, para ler cada evento sem montar a estrutura inteira (o callback roda milhares de vezes)
_OFF_ID = EVENT_RECORD.EventHeader.offset + EVENT_HEADER.EventDescriptor.offset + EVENT_DESCRIPTOR.Id.offset
_OFF_LEN = EVENT_RECORD.UserDataLength.offset
_OFF_DATA = EVENT_RECORD.UserData.offset
_HEAD_LEN = _OFF_DATA + ctypes.sizeof(ctypes.c_void_p)
_PTR = "<Q" if ctypes.sizeof(ctypes.c_void_p) == 8 else "<I"

_LOOP6 = b"\0" * 15 + b"\1"
_MAPPED = b"\0" * 10 + b"\xff\xff"


def _loopback(addr):
    if len(addr) == 4:
        return addr[0] == 127
    return addr == _LOOP6 or (addr[:12] == _MAPPED and addr[12] == 127)


def parse(event_id, data):
    """Um evento do Kernel-Network vira (pid, recebidos, enviados), ou None se não conta.

    data = UserData do evento: PID (UINT32), tamanho (UINT32), endereço de destino, endereço de origem, portas.
    """
    kind = EVENTS.get(event_id)
    if kind is None or len(data) < 8:
        return None
    pid, size = struct.unpack_from("<II", data, 0)
    alen = kind[1]
    if len(data) >= 8 + 2 * alen and (_loopback(data[8:8 + alen]) or _loopback(data[8 + alen:8 + 2 * alen])):
        return None                                  # conversa do PC com ele mesmo: não passa pela placa de rede
    return (pid, size, 0) if kind[0] == 0 else (pid, 0, size)


class Counter:
    """Soma bytes por PID entre uma leitura e outra. on_event roda na thread do ProcessTrace; take na principal."""

    def __init__(self):
        self._lock = threading.Lock()
        self._acc = {}

    def add(self, pid, down, up):
        with self._lock:
            v = self._acc.get(pid)
            if v is None:
                self._acc[pid] = [down, up]
            else:
                v[0] += down
                v[1] += up

    def on_event(self, addr):
        """Recebe o endereço de um EVENT_RECORD. Nunca levanta exceção (ela iria parar dentro do Windows)."""
        try:
            head = ctypes.string_at(addr, _HEAD_LEN)
            eid = struct.unpack_from("<H", head, _OFF_ID)[0]
            if eid not in EVENTS:
                return
            n = struct.unpack_from("<H", head, _OFF_LEN)[0]
            ptr = struct.unpack_from(_PTR, head, _OFF_DATA)[0]
            if not ptr or n < 8:
                return
            r = parse(eid, ctypes.string_at(ptr, min(n, 40)))
            if r is not None:
                self.add(*r)
        except Exception:
            pass

    def take(self):
        with self._lock:
            acc, self._acc = self._acc, {}
        return {str(pid): v for pid, v in acc.items()}


# ------------------------------------------------------------------ chamadas da API do Windows
_adv = ctypes.WinDLL("advapi32", use_last_error=True)
_k32 = ctypes.WinDLL("kernel32", use_last_error=True)
_StartTrace = _adv.StartTraceW
_StartTrace.argtypes = [ctypes.POINTER(TRACEHANDLE), ctypes.c_wchar_p, ctypes.c_void_p]
_StartTrace.restype = ctypes.c_ulong
_ControlTrace = _adv.ControlTraceW
_ControlTrace.argtypes = [TRACEHANDLE, ctypes.c_wchar_p, ctypes.c_void_p, ctypes.c_ulong]
_ControlTrace.restype = ctypes.c_ulong
_EnableTraceEx2 = _adv.EnableTraceEx2
_EnableTraceEx2.argtypes = [TRACEHANDLE, ctypes.POINTER(GUID), ctypes.c_ulong, ctypes.c_ubyte, ctypes.c_uint64,
                            ctypes.c_uint64, ctypes.c_ulong, ctypes.c_void_p]
_EnableTraceEx2.restype = ctypes.c_ulong
_OpenTrace = _adv.OpenTraceW
_OpenTrace.argtypes = [ctypes.POINTER(EVENT_TRACE_LOGFILEW)]
_OpenTrace.restype = TRACEHANDLE
_ProcessTrace = _adv.ProcessTrace
_ProcessTrace.argtypes = [ctypes.POINTER(TRACEHANDLE), ctypes.c_ulong, ctypes.c_void_p, ctypes.c_void_p]
_ProcessTrace.restype = ctypes.c_ulong
_CloseTrace = _adv.CloseTrace
_CloseTrace.argtypes = [TRACEHANDLE]
_CloseTrace.restype = ctypes.c_ulong
_k32.GetStdHandle.argtypes = [wintypes.DWORD]
_k32.GetStdHandle.restype = wintypes.HANDLE
_k32.WriteFile.argtypes = [wintypes.HANDLE, ctypes.c_void_p, wintypes.DWORD, ctypes.POINTER(wintypes.DWORD), ctypes.c_void_p]
_k32.WriteFile.restype = wintypes.BOOL
_k32.ReadFile.argtypes = [wintypes.HANDLE, ctypes.c_void_p, wintypes.DWORD, ctypes.POINTER(wintypes.DWORD), ctypes.c_void_p]
_k32.ReadFile.restype = wintypes.BOOL
_k32.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
_k32.OpenProcess.restype = wintypes.HANDLE
_k32.WaitForSingleObject.argtypes = [wintypes.HANDLE, wintypes.DWORD]
_k32.WaitForSingleObject.restype = wintypes.DWORD
_k32.CloseHandle.argtypes = [wintypes.HANDLE]
_k32.CloseHandle.restype = wintypes.BOOL
_BAD_HANDLE = wintypes.HANDLE(-1).value


def _props(for_start):
    b = _PropsBuf()
    p = b.p
    p.Wnode.BufferSize = ctypes.sizeof(b)
    p.Wnode.Flags = WNODE_FLAG_TRACED_GUID
    p.Wnode.ClientContext = 1                        # relógio QPC
    p.LoggerNameOffset = _PropsBuf.logger.offset
    p.LogFileNameOffset = 0 if for_start else _PropsBuf.logfile.offset
    if for_start:
        p.LogFileMode = EVENT_TRACE_REAL_TIME_MODE
        p.BufferSize = 64                            # KB por buffer
        p.MinimumBuffers = 4
        p.MaximumBuffers = 32                        # no máximo 2 MB de memória do sistema
        p.FlushTimer = 1                             # entrega os eventos pelo menos a cada 1 s
    return b


def control(name=SESSION, code=EVENT_TRACE_CONTROL_QUERY):
    """ControlTraceW pelo nome da sessão. Devolve o código do Windows (0 = deu certo, 4201 = não existe)."""
    b = _props(False)
    return _ControlTrace(0, name, ctypes.byref(b), code)


def stop_session(name=SESSION):
    """Para a sessão pelo nome (sobra de uma execução morta). Não levanta exceção."""
    try:
        return control(name, EVENT_TRACE_CONTROL_STOP)
    except Exception:
        return -1


class EtwError(Exception):
    def __init__(self, msg, code):
        super().__init__(msg)
        self.code = code


class Session:
    """Sessão ETW em tempo real com o provedor de rede do kernel."""

    def __init__(self, name=SESSION):
        self.name = name
        self.handle = TRACEHANDLE(0)
        self.trace = None
        self._props = None
        self._cb = None                              # o callback precisa continuar referenciado enquanto a sessão existir
        self._logfile = None
        self._stopped = False
        self._lock = threading.Lock()

    def start(self):
        stop_session(self.name)                      # sobra de uma execução anterior que foi morta
        for attempt in (1, 2):
            self._props = _props(True)
            err = _StartTrace(ctypes.byref(self.handle), self.name, ctypes.byref(self._props))
            if err != ERROR_ALREADY_EXISTS or attempt == 2:
                break
            stop_session(self.name)
            time.sleep(0.2)
        if err == ERROR_ACCESS_DENIED:
            raise EtwError("o Windows só deixa medir a rede por app como administrador", err)
        if err:
            raise EtwError(f"o Windows recusou abrir a medição (erro {err})", err)
        guid = GUID.parse(PROVIDER)
        err = _EnableTraceEx2(self.handle, ctypes.byref(guid), EVENT_CONTROL_CODE_ENABLE_PROVIDER, TRACE_LEVEL_VERBOSE,
                              KEYWORDS, 0, 0, None)
        if err:
            self.stop()
            raise EtwError(f"o Windows recusou ligar o provedor de rede (erro {err})", err)

    def consume(self, on_event):
        """Bloqueia entregando cada evento a on_event(endereço do EVENT_RECORD) até a sessão parar."""
        self._cb = EVENT_RECORD_CALLBACK(on_event)
        lf = EVENT_TRACE_LOGFILEW()
        lf.LoggerName = self.name
        lf.ProcessTraceMode = PROCESS_TRACE_MODE_REAL_TIME | PROCESS_TRACE_MODE_EVENT_RECORD
        lf.EventRecordCallback = self._cb
        self._logfile = lf
        h = _OpenTrace(ctypes.byref(lf))
        if h in INVALID_HANDLES:
            return ctypes.get_last_error() or -1
        with self._lock:
            if self._stopped:
                _CloseTrace(h)
                return 0
            self.trace = TRACEHANDLE(h)
        return _ProcessTrace(ctypes.byref(self.trace), 1, None, None)

    def stop(self):
        """Para a sessão e solta o leitor. Pode ser chamado várias vezes, de qualquer thread."""
        with self._lock:
            if self._stopped:
                return
            self._stopped = True
            trace, self.trace = self.trace, None
        try:
            if self.handle.value:
                _ControlTrace(self.handle, None, ctypes.byref(_props(False)), EVENT_TRACE_CONTROL_STOP)
            else:
                stop_session(self.name)
        except Exception:
            pass
        try:
            if trace is not None:
                _CloseTrace(trace)
        except Exception:
            pass


# ------------------------------------------------------------------ entrada e saída com o app principal
def _writer(out=None):
    """Função que escreve uma linha na saída padrão e devolve False se o outro lado fechou."""
    out = out if out is not None else sys.stdout
    if out is not None:
        def write(line):
            try:
                out.write(line + "\n")
                out.flush()
                return True
            except (OSError, ValueError):
                return False
        return write
    h = _k32.GetStdHandle(0xFFFFFFF5)               # STD_OUTPUT_HANDLE; app sem console (.exe com janela): escreve no handle
    if not h or h == _BAD_HANDLE:
        return None

    def write_handle(line):
        data = (line + "\n").encode("utf-8")
        done = wintypes.DWORD(0)
        return bool(_k32.WriteFile(h, data, len(data), ctypes.byref(done), None))
    return write_handle


def _watch_stdin(stop, inp=None):
    """Quando a entrada padrão fecha (o app pediu para parar ou fechou), avisa para sair."""
    try:
        inp = inp if inp is not None else (sys.stdin.buffer if sys.stdin is not None else None)
        if inp is not None:
            while inp.read(1):
                pass
        else:
            h = _k32.GetStdHandle(0xFFFFFFF6)       # STD_INPUT_HANDLE
            if not h or h == _BAD_HANDLE:
                return                               # sem entrada: só o vigia do processo pai vale
            buf = ctypes.create_string_buffer(64)
            got = wintypes.DWORD(0)
            while _k32.ReadFile(h, buf, 64, ctypes.byref(got), None) and got.value:
                pass
    except Exception:
        pass
    stop.set()


def _watch_parent(pid, stop):
    """Quando o app principal some (até se for fechado à força), avisa para sair."""
    SYNCHRONIZE, WAIT_OBJECT_0 = 0x00100000, 0
    h = _k32.OpenProcess(SYNCHRONIZE, False, pid)
    if not h:
        stop.set()                                   # o pai já não existe
        return
    try:
        while not stop.is_set():
            r = _k32.WaitForSingleObject(h, 1000)
            if r == WAIT_OBJECT_0 or r == 0xFFFFFFFF:
                break
    finally:
        _k32.CloseHandle(h)
    stop.set()


def _dump(obj):
    return json.dumps(obj, separators=(",", ":"))


def run(session, write, stop, interval=1.0):
    """Liga a sessão e escreve uma linha por intervalo até `stop`. Devolve o código de saída."""
    try:
        session.start()
    except EtwError as e:
        write(_dump({"error": str(e), "code": e.code}))
        return 1
    except Exception as e:                           # noqa: BLE001  qualquer falha vira uma linha de erro
        write(_dump({"error": f"falha ao ligar a medição: {e}", "code": -1}))
        return 1
    counter = Counter()
    status = []

    def consume():
        try:
            status.append(session.consume(counter.on_event))
        except Exception as e:                       # noqa: BLE001
            status.append(str(e))
        stop.set()

    reader = threading.Thread(target=consume, name="netmon-etw", daemon=True)
    reader.start()
    code = 0
    try:
        last = nxt = time.monotonic()
        while True:
            nxt += interval
            if stop.wait(max(0.0, nxt - time.monotonic())):
                break
            now = time.monotonic()
            dt, last = now - last, now
            if not write(_dump({"t": round(time.time(), 3), "dt": round(dt, 3), "pids": counter.take()})):
                break                                # o app principal fechou a leitura
            if nxt < now - 5 * interval:
                nxt = now                            # o PC dormiu: não tenta compensar os segundos perdidos
        if status:                                   # o leitor terminou antes de pedirmos: a sessão caiu ou foi parada por fora
            write(_dump({"error": f"a medição do Windows parou (código {status[0]})", "code": status[0]}))
            code = 1
    finally:
        session.stop()
        reader.join(2.0)
    return code


def _arg(argv, name):
    try:
        return int(argv[argv.index(name) + 1])
    except (ValueError, IndexError):
        return None


def main(argv=None):
    argv = sys.argv if argv is None else argv
    stop = threading.Event()
    write = _writer()
    if write is None:
        return 2                                     # sem saída não tem para quem entregar os números
    session = Session()
    atexit.register(session.stop)

    def bye(*_):
        stop.set()

    for name in ("SIGINT", "SIGTERM", "SIGBREAK"):
        try:
            signal.signal(getattr(signal, name), bye)
        except (AttributeError, ValueError, OSError):
            pass
    threading.Thread(target=_watch_stdin, args=(stop,), name="netmon-stdin", daemon=True).start()
    parent = _arg(argv, "--parent")
    if parent:
        threading.Thread(target=_watch_parent, args=(parent, stop), name="netmon-parent", daemon=True).start()
    return run(session, write, stop)


if __name__ == "__main__":
    sys.exit(main())
