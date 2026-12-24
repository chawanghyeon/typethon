from dataclasses import dataclass
from typing import Any


@dataclass
class CliError(Exception):
    code: int
    message: str
    remediation: str = ""

    def __post_init__(self) -> None:
        super().__init__(self.message)

    def to_dict(self) -> dict[str, Any]:
        return {"code": self.code, "message": self.message, "remediation": self.remediation}


@dataclass
class Plain(Exception):
    name: str
    n: int = 1


def fail(n: int) -> None:
    if n == 0:
        raise CliError(code=2, message="bad", remediation="x")
    if n == 1:
        raise CliError(1, "worse")
    raise Plain("p")


def main() -> None:
    for n in range(3):
        try:
            fail(n)
        except CliError as e:
            print(e, e.code, e.to_dict())
        except Plain as e:
            print(e.name, e.n)


if __name__ == "__main__":
    main()
