from dataclasses import dataclass


@dataclass
class Config:
    retries: int


CONFIG = Config(3)


def retry() -> None:
    CONFIG.retries += 1


def main() -> None:
    retry()
    print(CONFIG)


if __name__ == "__main__":
    main()
