__all__ = ["PackageNotFoundError", "version"]
__lacks__ = {
    "metadata": "read it in Python, and give the function what it needs",
    "entry_points": "read them in Python, and give the function what it needs",
    "distribution": "read it in Python, and give the function what it needs",
    "distributions": "read them in Python, and give the function what it needs",
    "files": "read them in Python, and give the function what it needs",
    "requires": "read it in Python, and give the function what it needs",
}


class PackageNotFoundError(ModuleNotFoundError):
    name: str

    def __init__(self, name: str) -> None:
        super().__init__(name)
        self.name = name

    def __str__(self) -> str:
        return f"No package metadata was found for {self.name}"


def version(distribution_name: str) -> str:
    if distribution_name == "":
        raise ValueError("A distribution name is required.")
    home = package_import("importlib.metadata", "importlib.metadata")
    try:
        return str_of_package(package_call(package_read(home, "version"), [package_of_str(distribution_name)], ""), "str")
    except ModuleNotFoundError:
        raise PackageNotFoundError(distribution_name) from None
