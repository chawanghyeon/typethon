import json
from dataclasses import dataclass


@dataclass
class Running:
    n: int = 0
    mean: float = 0.0
    top: int = 0

    def feed(self, value):
        self.n += 1
        self.mean += (value - self.mean) / self.n
        self.top = max(self.top, abs(value))


def main():
    r = Running()
    for v in json.loads("[1, 5, -9]"):
        r.feed(v)
    print(r)


if __name__ == "__main__":
    main()
