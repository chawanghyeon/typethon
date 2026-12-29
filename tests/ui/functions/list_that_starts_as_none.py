def blocks(text: str) -> list[list[str]]:
    out = []
    body = None
    for line in text.splitlines():
        if line == "[":
            body = []
        elif line == "]":
            if body is not None:
                out.append(body)
            body = None
        elif body is not None:
            body.append(line)
    return out


def tables(text: str) -> dict[str, dict[str, int]]:
    out = {}
    now = None
    for line in text.splitlines():
        if line.startswith("#"):
            now = {}
            out[line[1:]] = now
        elif now is not None:
            now[line] = len(line)
    return out


def main() -> None:
    print(blocks("[\na\nb\n]\nx\n[\n]"))


if __name__ == "__main__":
    main()
