"""Report how many bytes of the given files are resident in the page cache (mmap+mincore via libc; read-only)."""
import ctypes, os, sys
libc = ctypes.CDLL("libc.so.6", use_errno=True)
libc.mmap.restype = ctypes.c_void_p
libc.mmap.argtypes = [ctypes.c_void_p, ctypes.c_size_t, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_long]
libc.munmap.argtypes = [ctypes.c_void_p, ctypes.c_size_t]
libc.mincore.argtypes = [ctypes.c_void_p, ctypes.c_size_t, ctypes.c_void_p]
PAGE = os.sysconf("SC_PAGE_SIZE")
def resident(path):
    size = os.path.getsize(path)
    if size == 0:
        return 0, 0
    fd = os.open(path, os.O_RDONLY)
    try:
        a = libc.mmap(None, size, 1, 1, fd, 0)  # PROT_READ, MAP_SHARED
        if a in (None, ctypes.c_void_p(-1).value):
            raise OSError(ctypes.get_errno(), "mmap")
        n = (size + PAGE - 1) // PAGE
        vec = (ctypes.c_ubyte * n)()
        rc = libc.mincore(a, size, vec)
        libc.munmap(a, size)
        if rc != 0:
            raise OSError(ctypes.get_errno(), "mincore")
        return sum(bytes(vec)) and sum(b & 1 for b in bytes(vec)) * PAGE, size
    finally:
        os.close(fd)
tot_r = tot_s = 0
for p in sys.argv[1:]:
    r, s = resident(p); tot_r += r; tot_s += s
print(f"files={len(sys.argv)-1} resident_GB={tot_r/1e9:.2f} size_GB={tot_s/1e9:.2f}")
