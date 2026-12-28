from dataclasses import dataclass


@dataclass
class ApiError(Exception):
    code: int = 500


@dataclass
class NotFound(ApiError):
    path: str


def main() -> None:
    try:
        raise NotFound(404, "/a")
    except NotFound as e:
        print(e.path)


if __name__ == "__main__":
    main()
