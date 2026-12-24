def main() -> None:
    group = ExceptionGroup("m", [ValueError("v")])
    print(group.subgroup(lambda e: str(e) == "v") is None)


if __name__ == "__main__":
    main()
