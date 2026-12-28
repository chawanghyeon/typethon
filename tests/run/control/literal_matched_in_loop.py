from typing import Literal

from typethon import inout


class Job:
    def __init__(self) -> None:
        self.state: Literal["new", "run", "done"] = "new"


def advance(job: inout[Job]) -> int:
    turns = 0
    if job.state == "new":
        while turns < 4:
            turns += 1
            match job.state:
                case "new":
                    job.state = "run"
                case "run":
                    job.state = "done"
                case "done":
                    break
    return turns


def main() -> None:
    job = Job()
    print(advance(job), job.state)


if __name__ == "__main__":
    main()
