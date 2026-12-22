def main() -> None:
    names = {"first": "Ada"}
    template = "{first}"
    print(template.format_map(names))
    print("{0}".format_map(names))
    print("{first}".format_map({"first": "Ada"}))
    print("{first}".format_map(names, names))
    spec = ">5"
    print(format("ab", spec))
    print(format())
    print(ascii())


if __name__ == "__main__":
    main()
