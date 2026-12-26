from datetime import date


def read(text: str) -> str:
    try:
        return repr(date.fromisoformat(text))
    except ValueError as e:
        return str(e)


def main() -> None:
    for text in (
        "2000120229",
        "20001202x9",
        "2000-12022",
        "200012",
        "2000122",
        "2000-1202",
        "2000W01229",
        "2000-W0112",
        "2000W011",
        "2000W01",
        "2000-W01",
        "2000-W01-1",
        "2000W01-12",
        "2000W01-1x",
        "20001-02-2",
        "2000x01x02",
        "2000-01x02",
        "20001x0230",
        "2000130230",
        "20001302$9",
        "2000W99112",
        "2000W991",
        "2000-W99-1",
        "2000-13-01",
    ):
        print(text, read(text))


if __name__ == "__main__":
    main()
