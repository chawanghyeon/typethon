class StoreError(Exception):
    def __init__(self, code: int, detail: str) -> None:
        super().__init__(f"{code}: {detail}")
        self.code: int = code
        self.detail: str = detail


class Missing(StoreError):
    def __init__(self, key: int) -> None:
        super().__init__(404, f"{key} not found")
        self.key: int = key
