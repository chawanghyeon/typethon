__all__ = ["handler_chosen", "signal_raised"]


def handler_chosen(number: int, is_ignored: bool) -> int:
    home = package_import("signal", "signal")
    wanted = package_read(home, "SIG_IGN" if is_ignored else "SIG_DFL")
    before = package_call(package_read(home, "signal"), [package_of_int(number), wanted], "")
    return 1 if package_is(before, package_read(home, "SIG_IGN")) else 0


def signal_raised(number: int) -> None:
    home = package_import("signal", "signal")
    package_call(package_read(home, "raise_signal"), [package_of_int(number)], "")
