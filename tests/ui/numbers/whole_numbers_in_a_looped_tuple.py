import csv


def rows(text):
    out = []
    for r in csv.DictReader(text.splitlines()):
        out.append(r["b"])
    return out


for x in (1, 2.5):
    print(x)


def total(xs=(1, 2.5)):
    t = 0.0
    for x in xs:
        t += x
    return t


def show(rest):
    print(f"rest {rest}")


def main():
    for rest in (1.0, 40):
        show(rest)
    for a, b in ((1, 2.5), (2, 3)):
        print(a, b * 2)
    for n in (1, 2.5):
        print(n * 2.0)
    print(total(), rows("a,b\n1,2\n"))


if __name__ == "__main__":
    main()
