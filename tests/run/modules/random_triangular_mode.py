import math
import random


def main() -> None:
    random.seed(1)
    print(random.triangular(0.0, 1.0, math.nan), random.random())
    print(random.triangular(), random.triangular(2.0), random.triangular(1.0, 5.0), random.triangular(1.0, 5.0, 4.0))
    print(random.triangular(3.0, 3.0), random.triangular(3.0, 3.0, 3.0), random.triangular(3.0, 3.0, math.nan))
    print(random.triangular(0.0, math.inf, 1.0), random.triangular(5.0, 1.0, 2.0), random.random())


if __name__ == "__main__":
    main()
