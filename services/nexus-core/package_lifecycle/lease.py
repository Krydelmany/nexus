"""Cooperative POSIX leases issued only while their descriptor owns flock."""

from contextlib import contextmanager
from dataclasses import dataclass
import os
from pathlib import Path
import stat

from .filesystem import check_platform, directory
from .models import LifecycleError


@dataclass(frozen=True, eq=False)
class ExecutionLease:
    root: Path
    exclusive: bool

    @property
    def active(self):
        issued = _issued.get(self)
        return issued is not None and issued[1] == os.getpid()


# Descriptor, issuing PID and inode identity. Constructing/copying a dataclass
# cannot issue a lease. Not a boundary against arbitrary code with the host UID.
_issued: dict[ExecutionLease, tuple[int, int, tuple[int, int]]] = {}


def validate_lease(lease, root, *, exclusive=True):
    if (type(lease) is not ExecutionLease or not lease.active
            or lease.root != Path(root).absolute() or (exclusive and not lease.exclusive)):
        raise LifecycleError("execution-lease-invalid", "Invalid host execution lease", unavailable=True)
    fd, _, identity = _issued[lease]
    try:
        info = os.fstat(fd)
        with directory(lease.root) as parent:
            named = os.stat("execution.lock", dir_fd=parent, follow_symlinks=False)
        if ((info.st_dev, info.st_ino) != identity or (named.st_dev, named.st_ino) != identity
                or not stat.S_ISREG(info.st_mode) or info.st_nlink != 1
                or info.st_uid != os.getuid() or info.st_mode & 0o077):
            raise ValueError("lock identity changed")
    except (OSError, ValueError) as exc:
        raise LifecycleError("execution-lease-invalid", "Execution lease descriptor is invalid", unavailable=True) from exc


@contextmanager
def execution_lease(root, *, exclusive=False):
    # Publication capabilities (e.g. rename) are checked when opening the
    # repository, not on every lease. Faults there remain storage failures.
    if (os.name != "posix" or not all(hasattr(os, name) for name in
            ("O_NOFOLLOW", "O_DIRECTORY", "O_NONBLOCK"))
            or not {os.open, os.stat} <= os.supports_dir_fd):
        raise LifecycleError("unsupported-platform", "Secure execution lock primitives unavailable", unavailable=True)
    import fcntl

    root = Path(root).absolute()
    with directory(root) as parent:
        fd = os.open("execution.lock", os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW | os.O_NONBLOCK,
                     0o600, dir_fd=parent)
        lease = ExecutionLease(root, exclusive)
        try:
            os.set_inheritable(fd, False)
            info = os.fstat(fd)
            if (not stat.S_ISREG(info.st_mode) or info.st_nlink != 1
                    or info.st_uid != os.getuid() or info.st_mode & 0o077):
                raise LifecycleError("unsafe-execution-lock", "Invalid host execution lock", unavailable=True)
            try:
                fcntl.flock(fd, (fcntl.LOCK_EX if exclusive else fcntl.LOCK_SH) | fcntl.LOCK_NB)
            except BlockingIOError as exc:
                raise LifecycleError("lifecycle-busy", "Another lifecycle operation owns the execution lease") from exc
            _issued[lease] = (fd, os.getpid(), (info.st_dev, info.st_ino))
            validate_lease(lease, root, exclusive=exclusive)
            yield lease
        finally:
            _issued.pop(lease, None)
            os.close(fd)


@contextmanager
def runtime_owner(root):
    """Only bootstrap the private root before acquiring; no database recovery."""
    check_platform()
    with directory(Path(root).absolute(), create=True) as fd:
        info = os.fstat(fd)
        if info.st_uid != os.getuid() or info.st_mode & 0o077:
            raise LifecycleError("unsafe-repository", "Repository must be private to the host user", unavailable=True)
    with execution_lease(root, exclusive=True) as lease:
        yield lease
