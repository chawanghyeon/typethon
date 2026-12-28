from uuid import UUID


def read(text: str) -> None:
    try:
        print(text, UUID(text))
    except ValueError as e:
        print(text, "ValueError", e)


def main() -> None:
    plain = "12345678-1234-5678-1234-567812345678"
    read("{" + plain + "}")
    read("-{" + plain + "}-")
    read("uurn:uid:" + plain)
    read("{urn:uuid:" + plain + "}")
    read("urn:{uuid:" + plain + "}")
    read("{{" + plain.replace("-", "") + "}")
    read("uuuid:uid:" + plain)
    read("{-" + plain + "-}")
    read("")
    read("{}")


if __name__ == "__main__":
    main()
