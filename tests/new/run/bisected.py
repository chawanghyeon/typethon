import bisect
from bisect import bisect_left, insort
from dataclasses import dataclass


@dataclass
class Step:
    at: int
    name: str


def main() -> None:
    marks = [60, 70, 70, 90]
    print(bisect_left(marks, 70), bisect.bisect_right(marks, 70), bisect.bisect(marks, 100), bisect.bisect(marks, 75.5))
    print(bisect.bisect_left(marks, 70, 2), bisect.bisect_left(marks, 95, 0, 2))
    for score in (59, 60, 89, 90):
        print("FDCBA"[bisect.bisect(marks, score)], end=" ")
    print()
    insort(marks, 65)
    bisect.insort_left(marks, 70)
    print(marks)
    words = ["a", "c"]
    insort(words, "b")
    print(words, bisect.bisect(("a", "b"), "a"))
    steps = [Step(1, "one"), Step(5, "five")]
    bisect.insort(steps, Step(3, "three"), key=lambda step: step.at)
    bisect.insort_left(steps, Step(3, "other"), key=lambda step: step.at)
    print([step.name for step in steps], bisect.bisect_left(steps, 3, key=lambda step: step.at))
    try:
        bisect.bisect(marks, 1, -1)
    except ValueError as error:
        print(error)


if __name__ == "__main__":
    main()
