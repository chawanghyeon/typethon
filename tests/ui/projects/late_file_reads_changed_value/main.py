import counter
from counter import names


def add(name: str) -> None:
    global names
    names.append(name)
    counter.bump()


def report() -> int:
    from snapshot import START

    return START


def known() -> int:
    from listed import KNOWN

    return KNOWN


def limits() -> int:
    from fixed import TWICE, now

    return TWICE + now()


def main() -> None:
    add("a")
    print(report(), known(), limits())


if __name__ == "__main__":
    main()
