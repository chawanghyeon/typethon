from enum import Flag


class Perm(Flag):
    READ = 4
    WRITE = 2
    RUN = 1


class Mixed(Flag):
    B = 2
    AB = 3
    A = 1
    C = 4


class Rising(Flag):
    A = 1
    B = 2
    C = 4


def main() -> None:
    both = Perm.RUN | Perm.READ
    print(both, repr(both), both.name, ~Perm.WRITE, Perm(3))
    print([m.name for m in Perm.READ | Perm.WRITE | Perm.RUN], [m.value for m in Perm])
    print(Mixed.A | Mixed.C, Mixed(7), Mixed.AB, [m.name for m in Mixed.AB])
    print(Rising.C | Rising.A, [m.name for m in Rising(7)])


if __name__ == "__main__":
    main()
