def labels(base: dict[str, str], owner: str | None) -> dict[str, str | None]:
    made = {**base, "owner": owner}
    made["kind"] = None
    return made


def main() -> None:
    base = {"app": "web"}
    print(labels(base, None))
    print(labels(base, "kim"), base)


if __name__ == "__main__":
    main()
