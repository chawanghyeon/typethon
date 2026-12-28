from pathlib import Path

from support.native import both

SIGNALS = """import signal


def ignoring() -> str:
    try:
        signal.signal(signal.SIGUSR1, signal.SIG_IGN)
    except ValueError as e:
        return str(e)
    return "ignored"


def restoring() -> None:
    signal.signal(signal.SIGUSR1, signal.SIG_DFL)


def raising() -> None:
    signal.raise_signal(signal.SIGUSR1)
"""

HANDLERS = """import signal
import threading

import mod


def heard(number, frame):
    print("heard", number == signal.SIGUSR1)


signal.signal(signal.SIGUSR1, heard)
mod.raising()
print(mod.ignoring(), signal.getsignal(signal.SIGUSR1) == signal.SIG_IGN)
mod.raising()
print(signal.signal(signal.SIGUSR1, heard) == signal.SIG_IGN)
got = []
t = threading.Thread(target=lambda: got.append(mod.ignoring()))
t.start()
t.join()
print(got, signal.getsignal(signal.SIGUSR1) is heard)
mod.raising()
mod.restoring()
print(signal.getsignal(signal.SIGUSR1) == signal.SIG_DFL)
"""


def test_a_signal_a_module_ignores_is_ignored_for_python_too(tmp_path: Path) -> None:
    got, want = both(tmp_path, SIGNALS, HANDLERS)
    assert got == want
