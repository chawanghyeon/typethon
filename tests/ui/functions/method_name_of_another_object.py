def run(words: list[str]) -> list[str]:
    log = ["start"]
    push = log.append

    def note(log: str) -> None:
        push(log.upper())

    for w in words:
        note(w)
    push("end")
    return log


def grouped(lines: list[str]) -> list[str]:
    out: list[str] = []
    for i, line in enumerate(lines):
        if i == 0:
            print("first", line)
            matches = line.startswith
        if matches(line[0]):
            out.append(line)
    return out


def starts(lines: list[str], first: str) -> int:
    count = 0
    for line in lines:
        begins = line.startswith
        if begins(first):
            count += 1
    return count


def main() -> None:
    print(run(["a", "b"]), run([]))
    print(grouped(["apple", "bean", "avocado", "corn"]), grouped(["x"]))
    print(starts(["apple", "bean", "avocado"], "a"))


if __name__ == "__main__":
    main()
