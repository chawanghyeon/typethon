class ApiError(Exception):
    def __init__(self, message: str) -> None:
        super().__init__(self, "api: " + message)


def main() -> None:
    try:
        raise ApiError("down")
    except ApiError as err:
        print(len(err.args))


if __name__ == "__main__":
    main()
