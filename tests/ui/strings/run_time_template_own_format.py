class Echo:
    def __init__(self, name: str) -> None:
        self.name: str = name

    def __format__(self, spec: str) -> str:
        return f"{self.name}<{spec}>"


def shown(template: str, echo: Echo) -> str:
    return template.format(echo)


def printed(template: str, echo: Echo) -> str:
    return template % echo


def main() -> None:
    print(f"{Echo('e'):a}")
    print(shown("{0:a}", Echo("e")))
    print(printed("%s", Echo("e")))


if __name__ == "__main__":
    main()
