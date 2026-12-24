def main() -> None:
    template = "{} {}"
    xs = [1, 2]
    print(template.format(0, *xs))
    print(template.format(*{1, 2}))
    print(template.format_map(xs))
    print(template.format_map())


if __name__ == "__main__":
    main()
