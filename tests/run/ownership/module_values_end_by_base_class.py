from abc import ABC, abstractmethod

from typethon import own


class Sink(ABC):
    @abstractmethod
    def close(self) -> None: ...


class Counting(Sink):
    def close(self) -> None:
        print("counted", len(JOBS))


class Quiet(Sink):
    def close(self) -> None:
        print("quiet")


class Job:
    def __init__(self, name: str, sink: own[Sink]) -> None:
        self.name: str = name
        self.sink: Sink = sink

    def __del__(self) -> None:
        self.sink.close()


JOBS: list[Job] = []


def counted(name: str) -> None:
    job = Job(name, Counting())
    print("job", job.name)


def main() -> None:
    global JOBS
    counted("local")
    JOBS = [Job("kept", Quiet())]
    counted("local")
    print("end", len(JOBS))


if __name__ == "__main__":
    main()
