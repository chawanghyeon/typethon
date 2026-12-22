import re


def main() -> None:
    print(re.sub("x*", "-", "abxd"))
    print(re.subn("x*", "-", "abxd"))
    print(re.sub("", "-", "abc"))
    print(re.sub(r"\b", "|", "hi there"))
    print(re.sub(r"(?=a)", "|", "banana"))
    print(re.sub(r"a*", "<\\g<0>>", "baac"))
    print(re.sub(r"a*?", "-", "baac"))
    print(re.sub(r"x*", "-", "abxd", count=1))
    print(re.split(r"x*", "axbc"))
    print(re.split(r"\b", "ab cd"))
    print(re.split(r"(x*)", "axbc"))
    print(re.split(r"(,)|(;)", "a,b;c"))
    print(re.split(r",", "a,b,,c", maxsplit=2))
    print(re.split(r"\s*", "a  b c", maxsplit=1))
    print(re.findall(r"\d*", "a12b"))
    print(re.findall(r"(\d)*", "a12b"))
    print(re.findall(r"(?=(aa))", "aaaa"))
    print(re.findall(r"(a)(b)?", "ab a"))
    print(re.findall(r"x*", ""))
    print(re.findall(r"$", "ab\n"))
    for m in re.finditer(r"a*", "baac"):
        print(m.span(), m.group())
    for m in re.finditer(r"(?<=a)", "aXa"):
        print(m.span())
    print([m.span() for m in re.finditer(r"\d*", "1a22")])


if __name__ == "__main__":
    main()
