def main() -> None:
    big = 1 << 61
    edges = {-1, -2, -big, big}
    print(len(edges), -big in edges, sorted(edges))
    for n in (1 - big, -big, -big - 1, 2 - big, big - 1, big, -4 * (big - 1)):
        print(n, hash(n))


if __name__ == "__main__":
    main()
