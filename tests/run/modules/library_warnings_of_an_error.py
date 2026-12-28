import warnings


def problem(name: str) -> ValueError:
    return ValueError(f"{name} is wrong")


def main() -> None:
    with warnings.catch_warnings(record=True) as seen:
        warnings.simplefilter("always")
        warnings.warn(ValueError("written here"))  # type: ignore  # noqa: B028
        held = KeyError("held")
        warnings.warn(held)  # type: ignore  # noqa: B028
        warnings.warn(problem("tool"))  # type: ignore  # noqa: B028
    for w in seen:
        print(w.category.__name__, w.message)
    with warnings.catch_warnings(record=True) as hidden:
        warnings.simplefilter("ignore", UserWarning)
        warnings.warn(problem("nothing"))  # type: ignore  # noqa: B028
    print(len(hidden))
    with warnings.catch_warnings():
        warnings.simplefilter("error")
        try:
            warnings.warn(problem("raised"))  # type: ignore  # noqa: B028
        except UserWarning as e:
            print(type(e).__name__, e)


if __name__ == "__main__":
    main()
