from decimal import Decimal, DecimalException, DivisionByZero, InvalidOperation, Overflow


def divide(a: Decimal, b: Decimal) -> str:
    try:
        return str(a / b)
    except DivisionByZero:
        return "division by zero"
    except InvalidOperation:
        return "invalid operation"


def main() -> None:
    print(divide(Decimal(1), Decimal(0)), divide(Decimal(0), Decimal(0)), divide(Decimal(1), Decimal(4)))
    try:
        Decimal("abc")
    except InvalidOperation:
        print("not a number")
    try:
        print(Decimal(1) // Decimal(0))
    except ZeroDivisionError:
        print("floor division by zero")
    try:
        print(Decimal(1) % Decimal(0))
    except DecimalException:
        print("modulo by zero")
    try:
        print(Decimal("1E+999999") * Decimal(10))
    except Overflow:
        print("overflow")
    try:
        print(int(Decimal("NaN")))
    except ValueError:
        print("nan to int")
    try:
        print(int(Decimal("Infinity")))
    except OverflowError:
        print("infinity to int")
    try:
        print(Decimal("1.5").quantize(Decimal("1E-30")))
    except InvalidOperation:
        print("quantize too wide")
    try:
        print(Decimal(0) ** 0)
    except ArithmeticError:
        print("zero to the power zero")


if __name__ == "__main__":
    main()
