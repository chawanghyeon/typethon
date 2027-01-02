import signal
from fractions import Fraction


def known(number: int) -> str:
    try:
        return signal.Signals(number).name
    except ValueError as error:
        return str(error)


def main() -> None:
    print(known(2), known(15), known(999))
    signal.signal(signal.SIGUSR1, signal.SIG_IGN)
    signal.raise_signal(signal.SIGUSR1)
    print(signal.signal(signal.SIGUSR1, signal.SIG_DFL) == signal.SIG_IGN)
    print("still here")
    half = Fraction(1, 2)
    print(half + 0.25, 2 * half, half / 3, half == 0.5, round(Fraction(7, 2)), sum([half, half], Fraction(0)))
    print(Fraction("3/4"), Fraction("1.25"), Fraction(0.5), Fraction(10, 4).limit_denominator(3))


if __name__ == "__main__":
    main()
