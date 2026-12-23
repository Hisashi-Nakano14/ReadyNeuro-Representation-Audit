"""posix_fadvise(DONTNEED) on each given file: drops its clean page-cache pages. File contents are not touched."""
import os, sys
for p in sys.argv[1:]:
    fd = os.open(p, os.O_RDONLY)
    try:
        os.posix_fadvise(fd, 0, 0, os.POSIX_FADV_DONTNEED)
    finally:
        os.close(fd)
print("released", len(sys.argv) - 1)
