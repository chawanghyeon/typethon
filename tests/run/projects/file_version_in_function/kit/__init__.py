try:
    from importlib import metadata

    __version__ = metadata.version("pytest")
except ImportError:
    __version__ = "unknown"
