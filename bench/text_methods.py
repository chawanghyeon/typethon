def make_lines(n: int, seed: int) -> list[str]:
    vocab = "error warning request user server timeout connection closed opened from the log file".split()
    lines: list[str] = []
    for _ in range(n):
        words: list[str] = []
        for _ in range(8):
            seed = (seed * 1103515245 + 12345) % 2147483648
            words.append(vocab[seed // 65536 % len(vocab)])
        lines.append("  " + " ".join(words) + " \t")
    return lines


def clean(lines: list[str]) -> list[str]:
    return [line.strip() for line in lines]


def main() -> None:
    n_lines = 10000
    lines = clean(make_lines(n_lines, 42))
    errors = 0
    positions = 0
    pairs = 0
    clients = 0
    letters = 0
    longest = ""
    for line in lines:
        if line.startswith("error"):
            errors += 1
        positions += line.find("timeout")
        pairs += line.count("on")
        renamed = line.replace("server", "client machine")
        shout = renamed.upper()
        clients += shout.count("CLIENT")
        quiet = shout.lower()
        letters += quiet.count("c")
        if len(quiet) > len(longest):
            longest = quiet
    print(errors, positions, pairs, clients, letters)
    print(longest)


if __name__ == "__main__":
    main()
