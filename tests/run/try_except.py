class ParseError(ValueError):
    pass


class EmptyError(ParseError):
    pass


def parse(s: str) -> int:
    if s == "":
        raise EmptyError("empty")
    if s[0] == "-":
        raise ParseError("negative")
    return len(s)


def lookup(table: dict[str, int], key: str, words: list[str]) -> int:
    try:
        label = key.upper() + words[len(key)]
        return table[label]
    except KeyError:
        return -1
    except IndexError:
        return -2


def divide(a: int, b: int) -> str:
    try:
        q = a // b
    except ArithmeticError:
        return "no quotient"
    else:
        return f"{a} // {b} = {q}"


def classify(s: str) -> str:
    try:
        n = parse(s)
    except EmptyError:
        return "empty"
    except (ParseError, TypeError):
        return "bad"
    return f"ok {n}"


def deep(n: int) -> int:
    if n == 0:
        raise LookupError("bottom")
    return deep(n - 1) + 1


def nested(xs: list[int], i: int) -> str:
    try:
        try:
            return str(xs[i] // xs[0])
        except ZeroDivisionError:
            return "inner zero"
    except IndexError:
        return "outer index"


def rethrown(s: str) -> str:
    try:
        try:
            parse(s)
        except ParseError:
            raise RuntimeError("wrapped")  # noqa: B904
    except RuntimeError:
        return "caught wrapped"
    return "fine"


def loop(words: list[str]) -> list[str]:
    out: list[str] = []
    for w in words:
        try:
            if w == "stop":
                break
            n = parse(w)
            if n > 3:
                continue
            out.append(w * n)
        except ValueError:
            out.append("?")
            continue
        out.append("!")
    return out


def assigned(s: str) -> int:
    try:
        n = parse(s)
    except Exception:
        n = 0
    return n


def main() -> None:
    table = {"AB": 1, "ABz": 2}
    words = ["x", "y", "z"]
    print(lookup(table, "ab", words), lookup(table, "q", words), lookup(table, "abcd", words))
    print(divide(7, 2), divide(7, 0))
    print(classify(""), classify("-1"), classify("abc"))
    try:
        deep(5)
    except Exception:
        print("deep caught")
    print(nested([2, 4], 1), nested([0, 4], 1), nested([2], 5))
    print(rethrown("-"), rethrown("a"))
    print(loop(["ab", "", "abcd", "-", "a", "stop", "zz"]))
    print(assigned("abc"), assigned(""))
    total = 0
    for i in range(6):
        try:
            total += 10 // (i - 3)
        except ZeroDivisionError:
            total += 1000
    print(total)


if __name__ == "__main__":
    main()
