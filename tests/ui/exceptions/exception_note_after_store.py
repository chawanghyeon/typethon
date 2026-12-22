def main() -> None:
    kept: list[Exception] = []
    try:
        raise ValueError("x")
    except ValueError as e:
        kept.append(e)
        e.add_note("late")
    print(len(kept))


if __name__ == "__main__":
    main()
