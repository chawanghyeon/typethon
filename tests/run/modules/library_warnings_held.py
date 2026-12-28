import warnings


class ToolWarning(DeprecationWarning):
    pass


def problem(name: str) -> ToolWarning:
    return ToolWarning(f"{name} is old")


def text(name: str) -> str:
    return f"{name} is a text"


def main() -> None:
    with warnings.catch_warnings(record=True) as seen:
        warnings.simplefilter("always")
        held = DeprecationWarning("held")
        warnings.warn(held)  # noqa: B028
        warnings.warn(problem("tool"))  # noqa: B028
        warnings.warn(text("this"))  # noqa: B028
        warnings.warn(text("that"), ToolWarning)  # noqa: B028
        warnings.warn(ToolWarning("written here"), UserWarning)  # noqa: B028
    for w in seen:
        print(w.category.__name__, w.message, issubclass(w.category, UserWarning))


if __name__ == "__main__":
    main()
