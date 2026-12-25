class ApiError(Exception):
    def __init__(self, message: str, status: int | None = None) -> None:
        super().__init__(message)
        self.status: int | None = status

    def __str__(self) -> str:
        parts = [super().__str__()]
        if self.status is not None:
            parts.append(f"status={self.status}")
        return " ".join(parts)


class CodedError(ValueError):
    def __init__(self, code: int, text: str) -> None:
        super().__init__(code, text)
        self.code: int = code

    def __str__(self) -> str:
        return f"<{super().__str__()}>"


def main() -> None:
    try:
        raise ApiError("failed", 503)
    except ApiError as e:
        print(e)
    try:
        raise ApiError("no status")
    except ApiError as e:
        print(e)
    try:
        raise CodedError(7, "seven")
    except CodedError as e:
        print(e)


if __name__ == "__main__":
    main()
