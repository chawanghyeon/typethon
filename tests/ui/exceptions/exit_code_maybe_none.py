def code_of(failed: int) -> int | None:
    return failed if failed else None


def main() -> None:
    raise SystemExit(code_of(0))


if __name__ == "__main__":
    main()
