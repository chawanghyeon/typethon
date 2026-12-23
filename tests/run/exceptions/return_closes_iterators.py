from collections.abc import Iterator


def gen(name: str) -> Iterator[int]:
    try:
        yield 1
        yield 2
    finally:
        print("closed", name)


def nested() -> int:
    try:
        for a in gen("outer"):
            for b in gen("inner"):
                return a + b
    finally:
        print("finally")
    return 0


def scoped() -> str:
    for a in gen("around"):
        try:
            for b in gen("within"):
                if b == 2:
                    return f"{a} {b}"
        finally:
            print("between")
    return ""


def broken() -> None:
    for a in gen("loop"):
        for b in gen("once"):
            print(a, b)
            break
        if a == 2:
            break
    print("end")


def main() -> None:
    print(nested())
    print(scoped())
    broken()


if __name__ == "__main__":
    main()
