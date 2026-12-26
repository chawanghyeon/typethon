from pathlib import Path


def main() -> None:
    d = {Path("a"): 1}
    try:
        print(d[Path("b")])
    except KeyError as e:
        print(e, repr(e))
    s = {Path("a")}
    try:
        s.remove(Path("c"))
    except KeyError as e:
        print(e)
    try:
        del d[Path("d")]
    except KeyError as e:
        print(e)
    try:
        d.pop(Path("e"))
    except KeyError as e:
        print(e)


if __name__ == "__main__":
    main()
