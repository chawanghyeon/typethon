class Storage:
    def load(self) -> dict[int, str]:
        return {1: "a"}


class Server:
    def __init__(self, storage: Storage) -> None:
        self.jobs = storage.load()
        self.last = max(self.jobs)


def main() -> None:
    print(Server(Storage()).jobs)


if __name__ == "__main__":
    main()
