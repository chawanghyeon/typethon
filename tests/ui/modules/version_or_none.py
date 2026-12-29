try:
    from importlib.metadata import version

    __version__ = version("nosuch-pkg")
except Exception:
    __version__ = "0.0.0"


def found():
    try:
        from importlib.metadata import version, PackageNotFoundError

        try:
            return version("nosuch-pkg")
        except PackageNotFoundError:
            return None
    except Exception:
        return None


def main():
    now = found()
    print(__version__, now or "none")


if __name__ == "__main__":
    main()
