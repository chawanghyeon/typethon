import sizes
import totals
from limits import *  # noqa: F403

print("level", LEVEL)  # noqa: F405
for size in range(2):
    print("run", size, sizes.size)


def main() -> None:
    print(sizes.doubled(), sizes.word, sizes.problem, totals.value())


if __name__ == "__main__":
    main()
