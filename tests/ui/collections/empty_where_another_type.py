class Options:
    def __init__(self, names: str) -> None:
        self.names = names


class Page:
    def __init__(self, title: str) -> None:
        self.title = title


def split_names(options: Options) -> None:
    options.names = options.names.split(",") if options.names else []


def fields_of(lines: list[str]) -> dict[str, str]:
    fields: dict[str, str] = {}
    for line in lines:
        key, _, inner = line.partition(":")
        fields[key] = [part.strip() for part in inner.split(",")] if inner else []
    return fields


def styled(names: list[str]) -> dict[str, str]:
    found = {"type": "text"}
    for name in names:
        found.setdefault("style", {})
        found[name] = "on"
    return found


def titled(page: Page, known: bool) -> str:
    shown = page if known else {}
    return shown.title


def main() -> None:
    options = Options("a,b")
    split_names(options)
    skipped: str = []
    print(options.names, fields_of(["a: b, c"]), styled(["b"]), titled(Page("t"), True), skipped)


if __name__ == "__main__":
    main()
