class Held:
    def __init__(self, n: int) -> None:
        self.n: int = n

    def __del__(self) -> None:
        print("gone", self.n)
