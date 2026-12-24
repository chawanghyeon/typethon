def main() -> None:
    seed = 7
    total = 0
    for k in range(20000):
        parts: list[str] = []
        seed = (seed * 1103515245 + 12345) % 2147483648
        n = seed // 65536 % 90
        for _ in range(n):
            seed = (seed * 1103515245 + 12345) % 2147483648
            parts.append("abAé"[seed // 65536 % (3 if k % 3 else 4)])
        text = "".join(parts)
        seed = (seed * 1103515245 + 12345) % 2147483648
        a = seed // 65536 % 60
        seed = (seed * 1103515245 + 12345) % 2147483648
        m = seed // 65536 % 20
        sub = text[a : a + m]
        near = sub[:-1] + "b"
        for found in [text.find(sub), text.count(sub), text.rfind(sub), text.find(near), text.count(near)]:
            total = (total * 31 + found) % 1000000007
        for found in [text.find(sub, 5), len(text.replace(near, "xyz")), len(text.split("ab"))]:
            total = (total * 31 + found) % 1000000007
        if k % 500 == 0:
            raw, part = text.encode(), sub.encode()
            print(total, text.upper(), text.lower(), text.casefold() == text.lower())
            print(text.swapcase(), text.title(), text.capitalize())
            print(sub in text, near in text, raw.find(part), raw.upper(), raw.count(near.encode()))
            print(text.split(near) if near else [""], text < sub, text > near, text == sub)
            print(sorted([text, sub, near, text[3:], text[:9]], reverse=k % 1000 == 0))
    print(total)


if __name__ == "__main__":
    main()
