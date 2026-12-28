def told(words: list[str], loud: bool) -> list[str]:
    out: list[str] = []
    if loud:
        push = out.append
    for w in words:
        if loud:
            push(w.upper())
        else:
            out.append(w)
    return out


def main() -> None:
    print(told(["a", "b"], True))
    print(told(["a", "b"], False))


if __name__ == "__main__":
    main()
