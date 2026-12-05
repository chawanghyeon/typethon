def main() -> None:
    rows = [[1], [2]]
    other = [[7], [8]]
    for r in rows:
        for r in other:
            r.append(0)
        print(r)


if __name__ == "__main__":
    main()
