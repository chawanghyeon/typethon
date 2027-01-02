__all__ = ["PackageNotFoundError"]
__lacks__ = {
    "version": "a program runs without the packages of Python; write the version as a constant, as `VERSION = \"1.2.0\"`, or build this file with `--module`",
    "metadata": "a program runs without the packages of Python; write what it needs as constants",
    "entry_points": "a program runs without the packages of Python, so no entry points are installed for it",
    "distribution": "a program runs without the packages of Python; write what it needs as constants",
    "distributions": "a program runs without the packages of Python, so none is installed for it",
    "files": "a program runs without the packages of Python; read a file beside this one through `Path(__file__).parent`",
    "requires": "a program runs without the packages of Python; write what it needs as constants",
}


class PackageNotFoundError(ModuleNotFoundError):
    name: str

    def __init__(self, name: str) -> None:
        super().__init__(name)
        self.name = name

    def __str__(self) -> str:
        return f"No package metadata was found for {self.name}"
