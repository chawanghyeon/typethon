try:
    import pytest
except ImportError:
    TESTED = False
else:
    TESTED = True

try:
    import a_module_no_one_has
    import pytest as other
except ImportError:
    other = 3


def named() -> str:
    try:
        from pytest import approx
    except ImportError:
        # without the package
        return "plain"
    return approx.__name__


def main() -> None:
    print(TESTED, other, named())


if __name__ == "__main__":
    main()
