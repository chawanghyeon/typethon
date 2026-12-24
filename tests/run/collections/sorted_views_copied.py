import copy


def main() -> None:
    d = {"b": [1], "a": [2]}
    y = sorted(copy.deepcopy(d).items())
    print(y)
    z = sorted(copy.deepcopy(d).values())
    print(z)
    w = sorted(copy.deepcopy(d).items(), key=lambda p: p[1][0])
    print(w)
    for k, v in sorted(copy.deepcopy(d).items()):
        print(k, v)
    for k, v in sorted(copy.deepcopy(d).items(), key=lambda p: -len(p[1])):
        print(k, v)


if __name__ == "__main__":
    main()
