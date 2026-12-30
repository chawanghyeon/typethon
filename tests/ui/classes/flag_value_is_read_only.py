from enum import Flag


class Need(Flag):
    HEAT = 1
    COLD = 2


def main() -> None:
    need = Need.HEAT | Need.COLD
    need.value = 1
    print(need)


if __name__ == "__main__":
    main()
