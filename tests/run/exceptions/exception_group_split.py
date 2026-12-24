def show(name: str, part: Exception | None) -> None:
    if part is None:
        print(name, None)
    else:
        print(name, repr(part))


def main() -> None:
    inner = ExceptionGroup("inner", [TypeError("b"), ValueError("c")])
    group = ExceptionGroup("outer", [ValueError("a"), inner])
    matched, rest = group.split(ValueError)
    show("matched", matched)
    show("rest", rest)
    whole, nothing = group.split((ValueError, TypeError))
    show("whole", whole)
    show("nothing", nothing)
    absent, left = group.split(KeyError)
    show("absent", absent)
    show("left", left)
    show("types", group.subgroup(TypeError))
    show("keys", group.subgroup(KeyError))
    show("every", group.subgroup(Exception))
    print(repr(group.derive([RuntimeError("d")])))
    print(group)
    try:
        raise group
    except ExceptionGroup as eg:
        found, others = eg.split(TypeError)
        show("found", found)
        show("others", others)


if __name__ == "__main__":
    main()
