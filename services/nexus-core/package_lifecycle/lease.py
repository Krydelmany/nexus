"""Cooperative Linux lock: short repository calls share; runtime excludes them."""

from contextlib import contextmanager
from dataclasses import dataclass
import os
import stat

from .filesystem import directory
from .models import LifecycleError


@dataclass
class ExecutionLease:
    root: object
    exclusive: bool
    active: bool = True


@contextmanager
def execution_lease(root, *, exclusive=False):
    import fcntl

    with directory(root) as directory_fd:
        fd = os.open("execution.lock", os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW | os.O_NONBLOCK,
                     0o600, dir_fd=directory_fd)
        lease = ExecutionLease(root, exclusive)
        try:
            info = os.fstat(fd)
            if (not stat.S_ISREG(info.st_mode) or info.st_nlink != 1
                    or info.st_uid != os.getuid() or info.st_mode & 0o077):
                raise LifecycleError("unsafe-execution-lock", "Invalid host execution lock", unavailable=True)
            try:
                fcntl.flock(fd, (fcntl.LOCK_EX if exclusive else fcntl.LOCK_SH) | fcntl.LOCK_NB)
            except BlockingIOError as exc:
                raise LifecycleError("lifecycle-busy", "Another lifecycle operation owns the execution lease") from exc
            yield lease
        finally:
            lease.active = False
            os.close(fd)
