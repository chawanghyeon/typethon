class Failure(Exception):
    def __init__(self, text: str, code: int) -> None:
        super().__init__(text)
        self.code: int = code


class Job:
    def __init__(self, name: str) -> None:
        self.name: str = name

    def run(self) -> str:
        return self.name


def looped(job: Job) -> bool:
    return job.loop if hasattr(job, "loop") else False


def main() -> None:
    job = Job("a")
    print(getattr(job, "name", None))
    print(getattr(job, "other", 3))
    if hasattr(job, "run"):
        print(job.run())
    print(looped(job))
    for code in (4, 0):
        try:
            if code:
                raise Failure("x", code)
            raise ValueError("y")
        except Exception as e:
            print(getattr(e, "code", None))
            print(hasattr(e, "code"))


if __name__ == "__main__":
    main()
