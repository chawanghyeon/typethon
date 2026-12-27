import counter


def show() -> None:
    from counter import STEP, bump, total

    print("before", total)
    bump(STEP)
    print("the name keeps its value", total, "the module moved on", counter.total)


def again() -> int:
    from counter import total as held

    counter.bump(100)
    return held


def either(first: bool) -> str:
    if first:
        from counter import label

        counter.bump(1)
        return label
    else:
        from counter import label

        counter.bump(2)
        return f"{label}!"


def main() -> None:
    show()
    print(again(), counter.total)
    print(either(True), either(False), counter.label)


if __name__ == "__main__":
    main()
