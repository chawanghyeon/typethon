import warnings


def old(name: str) -> str:
    warnings.warn(f"{name} is old", DeprecationWarning, stacklevel=3)
    return name


def main() -> None:
    with warnings.catch_warnings(record=True) as caught:
        warnings.warn(ValueError("not a warning"))
        warnings.warn("not a warning", ValueError)
        old("a")
    kind = caught[0].category
    print(kind, caught[0].category.args)
    warnings.showwarning("text", UserWarning, "file.py", 1)


if __name__ == "__main__":
    main()
