def parse(xs: list[int], step: int) -> str:
    try:
        return str(xs[::step])
    except ValueError as e:
        return f"ValueError: {e}"


def main() -> None:
    s = "héllo wörld 世界"
    print(s[::-1], s[::2], s[1::3], s[-1:2:-2], s[8:1:-1], s[:3:-4], s[100::-1], s[-100::2], s[::100])
    print(s[3:3:-1], s[2:8:-1], s[::-100], "ab"[::-1], ""[::-1], "abc"[-2::-1], "abcdef"[1:-1:2])
    xs = [1, 2, 3, 4, 5, 6, 7]
    big = 9223372036854775807
    print(xs[::-1], xs[::2], xs[1::2], xs[5:1:-2], xs[-2::-3], xs[:-8:-1], xs[big::-big], xs[-big:big:big])
    words = ["ab", "cde", "f", "gh"]
    print(words[::-1], words[::2], [w[::-1] for w in words[1:]], parse(xs, 0), parse(xs, -1))


if __name__ == "__main__":
    main()
