import sys
from enum import IntEnum

__all__ = ["Signals", "signal_shown"]

if sys.platform == "darwin":

    class Signals(IntEnum):
        SIGHUP = 1
        SIGINT = 2
        SIGQUIT = 3
        SIGILL = 4
        SIGTRAP = 5
        SIGABRT = 6
        SIGEMT = 7
        SIGFPE = 8
        SIGKILL = 9
        SIGBUS = 10
        SIGSEGV = 11
        SIGSYS = 12
        SIGPIPE = 13
        SIGALRM = 14
        SIGTERM = 15
        SIGURG = 16
        SIGSTOP = 17
        SIGTSTP = 18
        SIGCONT = 19
        SIGCHLD = 20
        SIGTTIN = 21
        SIGTTOU = 22
        SIGIO = 23
        SIGXCPU = 24
        SIGXFSZ = 25
        SIGVTALRM = 26
        SIGPROF = 27
        SIGWINCH = 28
        SIGINFO = 29
        SIGUSR1 = 30
        SIGUSR2 = 31
else:

    class Signals(IntEnum):
        SIGHUP = 1
        SIGINT = 2
        SIGQUIT = 3
        SIGILL = 4
        SIGTRAP = 5
        SIGABRT = 6
        SIGBUS = 7
        SIGFPE = 8
        SIGKILL = 9
        SIGUSR1 = 10
        SIGSEGV = 11
        SIGUSR2 = 12
        SIGPIPE = 13
        SIGALRM = 14
        SIGTERM = 15
        SIGSTKFLT = 16
        SIGCHLD = 17
        SIGCONT = 18
        SIGSTOP = 19
        SIGTSTP = 20
        SIGTTIN = 21
        SIGTTOU = 22
        SIGURG = 23
        SIGXCPU = 24
        SIGXFSZ = 25
        SIGVTALRM = 26
        SIGPROF = 27
        SIGWINCH = 28
        SIGIO = 29
        SIGPWR = 30
        SIGSYS = 31
        SIGRTMIN = 34
        SIGRTMAX = 64


def signal_shown(number: int) -> str | None:
    for one in Signals:
        if one.value == number:
            return repr(one)
    return None
