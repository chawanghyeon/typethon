class Reply:
    def __init__(self, text: str) -> None:
        self.text = text

    def number(self) -> int:
        return int(self.text)


def ask(url: str) -> Reply:
    if not url:
        raise KeyError(url)
    return Reply(url)


def in_a_handler(url: str) -> int:
    try:
        if url.startswith("a"):
            reply = ask(url)
        else:
            reply = ask(url.strip())
        return reply.number()
    except ValueError:
        print("not a number:", reply.text)
        return 0


def after_a_loop(urls: list[str]) -> str:
    for url in urls:
        reply = ask(url)
        if reply.number() > 1:
            return "found"
    return reply.text


def without_an_else(kind: str) -> list[int]:
    if kind == "one":
        data = [1]
    elif kind == "two":
        data = [1, 2]
    data.append(9)
    return data


def left_from_the_round_before(xs: list[int]) -> None:
    for x in xs:
        if x % 2:
            odd = x * 10
        print(x, odd)


def main() -> None:
    print(in_a_handler("12"), in_a_handler("abc"))
    print(after_a_loop(["1", "2"]), after_a_loop(["1", "0"]))
    print(without_an_else("one"), without_an_else("two"))
    left_from_the_round_before([1, 2, 3, 4])


if __name__ == "__main__":
    main()
