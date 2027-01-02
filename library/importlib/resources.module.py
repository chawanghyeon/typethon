from pathlib import Path

__all__ = ["files"]
__lacks__ = {
    "as_file": "`files` gives a `Path`, which is the file itself",
    "open_text": "write `files(package).joinpath(name).open()`",
    "open_binary": "write `files(package).joinpath(name).open(\"rb\")`",
    "read_text": "write `files(package).joinpath(name).read_text()`",
    "read_binary": "write `files(package).joinpath(name).read_bytes()`",
}


def files(anchor: str) -> Path:
    home = package_import("importlib.resources", "importlib.resources")
    found = package_call(package_read(home, "files"), [package_of_str(anchor)], "")
    return Path(str_of_package(package_call(package_read(found, "__fspath__"), [], ""), "str"))
