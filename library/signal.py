import sys
from enum import IntEnum

from _handlers import handler_chosen, signal_raised
from _signals import Signals

__all__ = [
    "Handlers",
    "SIGABRT",
    "SIGALRM",
    "SIGBUS",
    "SIGCHLD",
    "SIGCONT",
    "SIGEMT",
    "SIGFPE",
    "SIGHUP",
    "SIGILL",
    "SIGINFO",
    "SIGINT",
    "SIGIO",
    "SIGIOT",
    "SIGKILL",
    "SIGPIPE",
    "SIGPROF",
    "SIGPWR",
    "SIGQUIT",
    "SIGRTMAX",
    "SIGRTMIN",
    "SIGSEGV",
    "SIGSTKFLT",
    "SIGSTOP",
    "SIGSYS",
    "SIGTERM",
    "SIGTRAP",
    "SIGTSTP",
    "SIGTTIN",
    "SIGTTOU",
    "SIGURG",
    "SIGUSR1",
    "SIGUSR2",
    "SIGVTALRM",
    "SIGWINCH",
    "SIGXCPU",
    "SIGXFSZ",
    "SIG_DFL",
    "SIG_IGN",
    "Signals",
    "raise_signal",
    "signal",
    "valid_signals",
]
__lacks__ = {
    "alarm": "a handler runs between any two statements, where the borrow checker cannot see it: start a task that waits with `asyncio.sleep`",
    "default_int_handler": "`signal.SIG_DFL` gives a signal its default action back",
    "getsignal": "`signal.signal(...)` gives the handler that was there before",
    "pause": "wait in the event loop, as `await asyncio.Event().wait()`",
    "setitimer": "a handler runs between any two statements, where the borrow checker cannot see it: start a task that waits with `asyncio.sleep`",
    "sigwait": "call `asyncio.get_running_loop().add_signal_handler(...)`, whose function runs between two steps of the event loop",
}

SIGHUP = Signals.SIGHUP
SIGINT = Signals.SIGINT
SIGQUIT = Signals.SIGQUIT
SIGILL = Signals.SIGILL
SIGTRAP = Signals.SIGTRAP
SIGABRT = Signals.SIGABRT
SIGFPE = Signals.SIGFPE
SIGKILL = Signals.SIGKILL
SIGBUS = Signals.SIGBUS
SIGSEGV = Signals.SIGSEGV
SIGSYS = Signals.SIGSYS
SIGPIPE = Signals.SIGPIPE
SIGALRM = Signals.SIGALRM
SIGTERM = Signals.SIGTERM
SIGURG = Signals.SIGURG
SIGSTOP = Signals.SIGSTOP
SIGTSTP = Signals.SIGTSTP
SIGCONT = Signals.SIGCONT
SIGCHLD = Signals.SIGCHLD
SIGTTIN = Signals.SIGTTIN
SIGTTOU = Signals.SIGTTOU
SIGIO = Signals.SIGIO
SIGXCPU = Signals.SIGXCPU
SIGXFSZ = Signals.SIGXFSZ
SIGVTALRM = Signals.SIGVTALRM
SIGPROF = Signals.SIGPROF
SIGWINCH = Signals.SIGWINCH
SIGUSR1 = Signals.SIGUSR1
SIGUSR2 = Signals.SIGUSR2
SIGIOT = Signals.SIGABRT

if sys.platform == "darwin":
    SIGEMT = Signals.SIGEMT
    SIGINFO = Signals.SIGINFO
else:
    SIGSTKFLT = Signals.SIGSTKFLT
    SIGPWR = Signals.SIGPWR
    SIGRTMIN = Signals.SIGRTMIN
    SIGRTMAX = Signals.SIGRTMAX

MOST = 31 if sys.platform == "darwin" else 64


class Handlers(IntEnum):
    SIG_DFL = 0
    SIG_IGN = 1


SIG_DFL = Handlers.SIG_DFL
SIG_IGN = Handlers.SIG_IGN


def signal(signalnum: int, handler: Handlers) -> Handlers:
    if signalnum < 1 or signalnum > MOST:
        raise ValueError("signal number out of range")
    return SIG_IGN if handler_chosen(signalnum, handler == SIG_IGN) == 1 else SIG_DFL


def raise_signal(signalnum: int) -> None:
    signal_raised(signalnum)
    heed_interrupt()


def valid_signals() -> set[Signals]:
    return set(Signals)
