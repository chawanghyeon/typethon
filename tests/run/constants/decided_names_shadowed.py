import sys

verbose = False
quiet = True


class Host:
    def __init__(self, name: str, platform: str) -> None:
        self.name: str = name
        self.platform: str = platform


def report(text: str, verbose: bool) -> str:
    if verbose:
        return f"[{len(text)} letters] {text}"
    return text


def tone(quiet: bool) -> str:
    return "low" if quiet else "loud"


def described(os: Host) -> str:
    if os.name == "linux":
        return "penguin"
    return f"other {os.name}"


def family(sys: Host) -> str:
    return "desktop" if sys.platform == "plan9" else f"unknown {sys.platform}"


def local() -> bool:
    os = Host("beos", "haiku")
    return os.name in ("beos", "linux")


def counted(hosts: list[Host]) -> int:
    return sum(1 if sys.platform == "plan9" else 2 for sys in hosts)


def picked(hosts: list[Host]) -> list[str]:
    return [os.name for os in hosts if os.name != "bsd"]


class Printer:
    def lines(self, verbose: bool, times: int) -> list[str]:
        out: list[str] = []
        for k in range(times):
            if not verbose:
                continue
            out.append(f"line {k}")
        return out


def main() -> None:
    print(report("hello", True), report("hello", False))
    print(tone(False), tone(True), verbose, quiet)
    print(Printer().lines(True, 2), Printer().lines(False, 2))
    hosts = [Host("linux", "plan9"), Host("bsd", "amiga")]
    print([described(host) for host in hosts], [family(host) for host in hosts], local())
    print(counted(hosts), "yes" if quiet else "no", picked(hosts), sys.version_info >= (3, 8))


if __name__ == "__main__":
    main()
