try:
    from importlib.metadata import version

    __version__ = version("no-such-package-anywhere")
except Exception:
    __version__ = "0.0.0+dev"
