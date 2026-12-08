def main() -> None:
    xs = [1, 2]
    try:
        print(xs[5])
    except IndexError as len:
        print(len(xs))


if __name__ == "__main__":
    main()
