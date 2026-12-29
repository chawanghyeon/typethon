def shown() -> str:
    from tool import __version__

    return f"tool {__version__}"


def kit() -> str:
    from kit import __version__ as found

    return f"kit {found != 'unknown'}"


if __name__ == "__main__":
    print(shown())
    print(kit())
