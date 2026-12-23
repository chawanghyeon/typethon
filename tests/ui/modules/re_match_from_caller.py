import re

SETTING = re.compile(r"(\w+)=(\w+)")


def swapped(m: re.Match[str]) -> str:
    return m.group(2).title() + "=" + m.group(1)


def number(m: re.Match[str]) -> int:
    return int(m[2])


def main() -> None:
    print(SETTING.sub(swapped, "a=bc d=ef"))
    found = SETTING.search("a=1")
    if found is not None:
        print(found.group(1).title(), int(found[2]), number(found))


if __name__ == "__main__":
    main()
