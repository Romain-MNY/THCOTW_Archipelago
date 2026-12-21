"""Read/write another process's memory on Windows (ReadProcessMemory/WriteProcessMemory)."""
import ctypes
import subprocess
import sys
from typing import Iterable, Optional, Protocol, Tuple

EXE = "theHunterCotW_F.exe"


class MemoryBackend(Protocol):
    def regions(self) -> Iterable[Tuple[int, int]]: ...
    def read(self, addr: int, n: int) -> bytes: ...
    def write(self, addr: int, data: bytes) -> None: ...


def find_pid(exe: str = EXE) -> Optional[int]:
    if sys.platform != "win32":
        return None
    out = subprocess.run(["tasklist", "/FI", f"IMAGENAME eq {exe}", "/FO", "CSV", "/NH"],
                         capture_output=True, text=True,
                         creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0)).stdout
    line = out.strip().splitlines()[0] if out.strip() else ""
    if not line.startswith('"'):
        return None
    return int(line.split(",")[1].strip('"'))


class Win32Memory:
    PROCESS_ACCESS = 0x0010 | 0x0020 | 0x0008 | 0x0400  # VM_READ | VM_WRITE | VM_OPERATION | QUERY_INFORMATION
    MEM_COMMIT, PAGE_READWRITE = 0x1000, 0x04

    def __init__(self, pid: int, handle):
        self.pid, self._h = pid, handle

    @classmethod
    def attach(cls, exe: str = EXE) -> Optional["Win32Memory"]:
        pid = find_pid(exe)
        if pid is None:
            return None
        k32 = _kernel32()
        h = k32.OpenProcess(cls.PROCESS_ACCESS, False, pid)
        return cls(pid, h) if h else None

    def close(self):
        if self._h:
            _kernel32().CloseHandle(self._h)
            self._h = None

    def regions(self):
        k32, m, addr = _kernel32(), _MBI(), 0
        while k32.VirtualQueryEx(self._h, addr, ctypes.byref(m), ctypes.sizeof(m)):
            if m.State == self.MEM_COMMIT and m.Protect == self.PAGE_READWRITE:
                yield m.BaseAddress, m.RegionSize
            addr = (m.BaseAddress or 0) + m.RegionSize

    def read(self, addr: int, n: int) -> bytes:
        buf, got = ctypes.create_string_buffer(n), ctypes.c_size_t()
        _kernel32().ReadProcessMemory(self._h, addr, buf, n, ctypes.byref(got))
        return buf.raw[:got.value]

    def write(self, addr: int, data: bytes) -> None:
        buf = ctypes.create_string_buffer(data, len(data))
        if not _kernel32().WriteProcessMemory(self._h, addr, buf, len(data), None):
            raise OSError(ctypes.get_last_error(), "WriteProcessMemory failed")


class _MBI(ctypes.Structure):
    _fields_ = [("BaseAddress", ctypes.c_void_p), ("AllocationBase", ctypes.c_void_p),
                ("AllocationProtect", ctypes.c_ulong), ("PartitionId", ctypes.c_ushort),
                ("RegionSize", ctypes.c_size_t), ("State", ctypes.c_ulong),
                ("Protect", ctypes.c_ulong), ("Type", ctypes.c_ulong)]


_K32 = None


def _kernel32():
    global _K32
    if _K32 is None:
        import ctypes.wintypes as wt
        k = ctypes.WinDLL("kernel32", use_last_error=True)
        k.OpenProcess.restype = wt.HANDLE
        k.VirtualQueryEx.argtypes = [wt.HANDLE, ctypes.c_void_p, ctypes.POINTER(_MBI), ctypes.c_size_t]
        k.ReadProcessMemory.argtypes = [wt.HANDLE, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_size_t,
                                        ctypes.POINTER(ctypes.c_size_t)]
        k.WriteProcessMemory.argtypes = k.ReadProcessMemory.argtypes
        _K32 = k
    return _K32


def udp_bound(pid: int) -> bool:
    """True if the process owns any UDP socket (multiplayer; findings Step 4)."""
    if sys.platform != "win32":
        return False
    iphlp = ctypes.WinDLL("iphlpapi")
    for family in (2, 23):  # AF_INET, AF_INET6
        size = ctypes.c_ulong(0)
        iphlp.GetExtendedUdpTable(None, ctypes.byref(size), False, family, 1, 0)  # UDP_TABLE_OWNER_PID
        buf = ctypes.create_string_buffer(size.value)
        if iphlp.GetExtendedUdpTable(buf, ctypes.byref(size), False, family, 1, 0) != 0:
            continue
        n = ctypes.c_ulong.from_buffer_copy(buf.raw[:4]).value
        row = 12 if family == 2 else 28  # MIB_UDPROW_OWNER_PID / MIB_UDP6ROW_OWNER_PID
        for i in range(n):
            off = 4 + i * row + (row - 4)
            if ctypes.c_ulong.from_buffer_copy(buf.raw[off:off + 4]).value == pid:
                return True
    return False
