class Collector:
    def collect(self, out: list[int], start: int) -> int:
        out.append(start)
        return len(out)


class Doubling(Collector):
    def collect(self, out: list[int], start: int) -> int:
        out.append(start * 2)
        return len(out) + 10


def run(collector: Collector, out: list[int]) -> int:
    return collector.collect(out, 3) + collector.collect(out, 4)


def main() -> None:
    seen = [1]
    print(run(Collector(), seen))
    print(run(Doubling(), seen))
    print(seen)


if __name__ == "__main__":
    main()
