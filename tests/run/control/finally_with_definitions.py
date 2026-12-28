def total(rows: list[int], limit: int) -> int:
    kept = 0
    for n in rows:
        try:
            if n > limit:
                return kept
            if n == 0:
                continue
            kept += 12 // (n - 3)
        finally:

            def label(k: int) -> str:
                return f"<{k} of {limit}>"

            def down(k: int) -> str:
                return "." if k <= 0 else label(k) + down(k - 1)

            print(label(n), down(2))
    return kept


def nested(text: str) -> int:
    try:
        return int(text)
    finally:
        try:
            print("outer", text)
        finally:

            def shown(part: str) -> str:
                return part.upper()

            doubled = (c * 2 for c in text)
            print(shown(text), "".join(doubled))


def main() -> None:
    print(total([1, 0, 2], 5))
    print(total([4, 9, 1], 5))
    print(nested("7"))
    try:
        print(total([2, 3], 5))
    except ZeroDivisionError as e:
        print("divided", e)
    try:
        print(nested("seven"))
    except ValueError as e:
        print("value", e)


if __name__ == "__main__":
    main()
