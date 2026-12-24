import errno
import os
from errno import EACCES, errorcode

RETRIED = (errno.EAGAIN, errno.EINTR)


def named(number: int | None) -> str:
    if number is None:
        return "no number"
    return errno.errorcode.get(number, "unknown")


def kind_of(number: int) -> str:
    match number:
        case errno.ENOENT:
            return "missing"
        case errno.EEXIST | errno.ENOTEMPTY:
            return "in the way"
        case _:
            return "other"


def show_constants() -> None:
    print(errno.EPERM, errno.ENOENT, errno.EINTR, errno.EIO, errno.EBADF, errno.ECHILD, errno.EAGAIN, errno.ENOMEM)
    print(EACCES, errno.EEXIST, errno.ENOTDIR, errno.EISDIR, errno.EINVAL, errno.EMFILE, errno.ENOSPC, errno.EPIPE)
    print(errno.EDOM, errno.ERANGE, errno.EDEADLK, errno.ENAMETOOLONG, errno.ENOSYS, errno.ENOTEMPTY, errno.ELOOP)
    print(errno.EADDRINUSE, errno.ECONNREFUSED, errno.ECONNRESET, errno.ETIMEDOUT, errno.EINPROGRESS)
    print(errno.EWOULDBLOCK == errno.EAGAIN, RETRIED, errno.EINTR in RETRIED)


def show_errorcode() -> None:
    print(len(errorcode), errorcode[errno.ENOENT], errno.errorcode[EACCES], named(errno.EPIPE), named(-1), named(None))
    print(errno.EINVAL in errno.errorcode, 0 in errorcode)
    for number, name in errno.errorcode.items():
        print(number, name)
    try:
        print(errorcode[-5])
    except KeyError as e:
        print("KeyError", e)


def show_raised() -> None:
    try:
        os.listdir("/no/such/folder")
    except OSError as e:
        print(e.errno == errno.ENOENT, named(e.errno), kind_of(e.errno or 0))
    try:
        os.mkdir("/")
    except OSError as e:
        print(e.errno in (errno.EEXIST, errno.EISDIR, errno.EROFS), kind_of(errno.ENOTEMPTY), kind_of(errno.EIO))


def main() -> None:
    show_constants()
    show_errorcode()
    show_raised()


if __name__ == "__main__":
    main()
