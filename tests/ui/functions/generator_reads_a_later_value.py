def scaled(limit: int) -> str:
    step = 2
    parts = (step * i for i in range(limit))
    shown = str(step)
    step = shown + "x"
    print("label", step)
    return ", ".join(str(part) for part in parts)


def main() -> None:
    print(scaled(3))
    print(scaled(1))


if __name__ == "__main__":
    main()
