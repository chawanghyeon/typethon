__all__ = ["drop_variable", "put_variable"]


def held() -> PackageObject:
    return package_read(package_import("os", "os"), "environ")


def put_variable(name: str, value: str) -> None:
    package_put(held(), package_of_str(name), package_of_str(value))


def drop_variable(name: str) -> None:
    package_delete(held(), package_of_str(name))
