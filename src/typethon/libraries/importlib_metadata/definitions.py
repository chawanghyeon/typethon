from __future__ import annotations


class PackageNotFoundError(ModuleNotFoundError):
    def __init__(self, name: str) -> None:
        self.name: str = name

    def __str__(self) -> str:
        return f"No package metadata was found for {self.name}"


def version(distribution_name: str) -> str:
    return ttw__native_package_version(distribution_name)


__all__ = ["PackageNotFoundError", "version"]
