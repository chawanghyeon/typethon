def raw_floor(x: float) -> float: ...


def raw_rint(x: float) -> float: ...


def raw_trunc(x: float) -> float: ...


def raw_pow(x: float, y: float) -> float: ...


def raw_abs(x: float) -> float: ...


def raw_copysign(x: float, sign: float) -> float: ...


def raw_remainder(x: float, y: float) -> float: ...


def raw_whole(x: float) -> int: ...


def round_digits(x: float, digits: int) -> float: ...


def raw_shift_left(n: int, by: int) -> int: ...


def raw_shift_right(n: int, by: int) -> int: ...


@inner
def int_div(a: int, b: int) -> float:
    if b == 0:
        raise ZeroDivisionError("division by zero")
    if -9007199254740992 <= a <= 9007199254740992 and -9007199254740992 <= b <= 9007199254740992:
        return float(a) / float(b)
    if a == -9223372036854775808:
        return int_div(a // 2, b) * 2.0
    if b == -9223372036854775808:
        return int_div(a, b // 2) / 2.0
    x = -a if a < 0 else a
    y = -b if b < 0 else b
    whole = x // y
    rest = x % y
    scale = 1.0
    while whole < 18014398509481984 and rest != 0:
        scale *= 0.5
        whole += whole
        if rest >= y - rest:
            rest -= y - rest
            whole += 1
        else:
            rest += rest
    if rest != 0:
        whole |= 1
    result = float(whole) * scale
    return -result if (a < 0) != (b < 0) else result


@inner
def int_pow(base: int, power: int) -> int:
    if power < 0:
        raise ValueError("an int to a negative power is a float; convert the base with float()")
    result = 1
    if base == 1 or power == 0:
        return 1
    if base == 0 or base == -1:
        return base if power % 2 == 1 else base * base
    while True:
        if power & 1 == 1:
            result *= base
        power_left = power >> 1
        if power_left == 0:
            return result
        base = base * base
        power = power_left


@inner
def int_pow_mod(base: int, power: int, modulus: int) -> int:
    if modulus == 0:
        raise ValueError("pow() 3rd argument cannot be 0")
    if power < 0:
        if power == -power:
            raise OverflowError("integer result does not fit in 64 bits")
        return int_pow_mod(inverse(base, modulus), -power, modulus)
    size = modulus if modulus > 0 else -modulus
    result = 1 % size
    factor = base % size
    left = power
    while left > 0:
        if left & 1 == 1:
            result = times_mod(result, factor, size)
        factor = times_mod(factor, factor, size)
        left >>= 1
    return result + modulus if modulus < 0 and result != 0 else result


def inverse(base: int, modulus: int) -> int:
    size = modulus if modulus > 0 else -modulus
    high, low = size, base % size
    before, made = 0, 1
    while low != 0:
        count = high // low
        high, low = low, high - count * low
        before, made = made, before - count * made
    if high != 1:
        raise ValueError("base is not invertible for the given modulus")
    return before % size


def times_mod(a: int, b: int, size: int) -> int:
    if a < 3037000499 and b < 3037000499:
        return a * b % size
    total = 0
    part = a
    left = b
    while left > 0:
        if left & 1 == 1:
            total = total - (size - part) if total >= size - part else total + part
        part = part - (size - part) if part >= size - part else part + part
        left >>= 1
    return total


@inner
def int_left(n: int, by: int) -> int:
    if by < 0:
        raise ValueError("negative shift count")
    if n == 0:
        return 0
    if by > 63:
        raise OverflowError("integer result does not fit in 64 bits")
    moved = raw_shift_left(n, by)
    if raw_shift_right(moved, by) != n:
        raise OverflowError("integer result does not fit in 64 bits")
    return moved


@inner
def int_right(n: int, by: int) -> int:
    if by < 0:
        raise ValueError("negative shift count")
    return raw_shift_right(n, 63 if by > 63 else by)


@inner
def float_mod(a: float, b: float) -> float:
    if b == 0.0:
        raise ZeroDivisionError("float modulo")
    rest = raw_remainder(a, b)
    if rest == 0.0:
        return raw_copysign(0.0, b)
    return rest + b if (rest < 0.0) != (b < 0.0) else rest


@inner
def float_floordiv(a: float, b: float) -> float:
    if b == 0.0:
        raise ZeroDivisionError("float floor division by zero")
    rest = raw_remainder(a, b)
    whole = (a - rest) / b
    if rest != 0.0 and (rest < 0.0) != (b < 0.0):
        whole -= 1.0
    if whole == 0.0:
        return raw_copysign(0.0, a / b)
    low = raw_floor(whole)
    return low + 1.0 if whole - low > 0.5 else low


def is_finite(x: float) -> bool:
    return x - x == 0.0


@inner
def float_pow(a: float, b: float) -> float:
    if a == 0.0 and b < 0.0 and is_finite(b):
        raise ZeroDivisionError("0.0 cannot be raised to a negative power")
    if a < 0.0 and is_finite(a) and is_finite(b) and raw_floor(b) != b:
        raise ValueError("a negative number raised to a fractional power is a complex number")
    result = raw_pow(a, b)
    if is_finite(a) and is_finite(b) and not is_finite(result):
        raise OverflowError("(34, 'Result too large')")
    return result


@inner
def float_to_int(x: float) -> int:
    if x != x:
        raise ValueError("cannot convert float NaN to integer")
    if not is_finite(x):
        raise OverflowError("cannot convert float infinity to integer")
    if x < -9223372036854775808.0 or x >= 9223372036854775808.0:
        raise OverflowError("integer result does not fit in 64 bits")
    return raw_whole(x)


@inner
def int_abs(n: int) -> int:
    return -n if n < 0 else n


@inner
def float_abs(x: float) -> float:
    return raw_abs(x)


@inner
def int_min(a: int, b: int) -> int:
    return b if b < a else a


@inner
def int_max(a: int, b: int) -> int:
    return b if b > a else a


@inner
def float_min(a: float, b: float) -> float:
    return b if b < a else a


@inner
def float_max(a: float, b: float) -> float:
    return b if b > a else a


@inner
def int_round(n: int) -> int:
    return n


@inner
def float_round(x: float) -> int:
    return float_to_int(raw_rint(x))


@inner
def int_round_to(n: int, digits: int) -> int:
    if digits >= 0:
        return n
    if digits < -18:
        if digits == -19 and (n > 5000000000000000000 or n < -5000000000000000000):
            raise OverflowError("integer result does not fit in 64 bits")
        return 0
    unit = int_pow(10, -digits)
    rest = n % unit
    half = unit // 2
    if rest > half or (rest == half and n // unit % 2 == 1):
        return n + (unit - rest)
    return n - rest


@inner
def float_round_to(x: float, digits: int) -> float:
    if not is_finite(x) or x == 0.0:
        return x
    result = round_digits(x, digits)
    if not is_finite(result):
        raise OverflowError("rounded value too large to represent")
    return result


@inner
def int_float(n: int, x: float) -> int:
    if x != x:
        return 2
    near = float(n)
    if near < x:
        return -1
    if near > x:
        return 1
    if x >= 9223372036854775808.0:
        return -1
    whole = raw_whole(x)
    return -1 if n < whole else 1 if n > whole else 0


@inner
def int_float_turned(n: int, x: float) -> int:
    order = int_float(n, x)
    return 2 if order == 2 else -order


@inner
def float_int(x: float, n: int) -> int:
    return int_float_turned(n, x)


@inner
def float_int_turned(x: float, n: int) -> int:
    return int_float(n, x)


def range_holds(item: int, start: int, stop: int, step: int) -> bool:
    if step == 0:
        raise ValueError("range() arg 3 must not be zero")
    if step > 0:
        return start <= item < stop and raw_unsigned_mod(raw_wrap_add(item, raw_wrap_mul(start, -1)), step) == 0
    size = raw_wrap_mul(step, -1)
    return stop < item <= start and raw_unsigned_mod(raw_wrap_add(start, raw_wrap_mul(item, -1)), size) == 0


def range_length(start: int, stop: int, step: int) -> int:
    if step == 0:
        raise ValueError("range() arg 3 must not be zero")
    if start >= stop if step > 0 else start <= stop:
        return 0
    low = start if step > 0 else stop
    high = stop if step > 0 else start
    size = step if step > 0 else raw_wrap_mul(step, -1)
    wide = raw_wrap_add(high, raw_wrap_add(raw_wrap_mul(low, -1), -1))
    count = raw_wrap_add(raw_unsigned_div(wide, size), 1)
    return count if count > 0 else 9223372036854775807


def checked_length(long: int) -> int:
    if long < 0:
        raise ValueError("__len__() should return >= 0")
    return long


def raw_wrap_add(a: int, b: int) -> int: ...


def raw_wrap_mul(a: int, b: int) -> int: ...


def raw_unsigned_div(a: int, b: int) -> int: ...


def raw_unsigned_mod(a: int, b: int) -> int: ...


def range_at(start: int, at: int, step: int) -> int:
    return raw_wrap_add(start, raw_wrap_mul(at, step))


def int_to_bytes(value: int, length: int = 1, byteorder: str = "big", signed: bool = False) -> bytes:
    is_big = byteorder == "big"
    if not is_big and byteorder != "little":
        raise ValueError("byteorder must be either 'little' or 'big'")
    if length < 0:
        raise ValueError("length argument must be non-negative")
    if value < 0 and not signed:
        raise OverflowError("can't convert negative int to unsigned")
    bits = length * 8 - (1 if signed else 0)
    if value == -1 and length == 0:
        return bytes()
    if bits < 63 and (value >> max(bits, 0) != (-1 if value < 0 else 0) or (bits < 0 and value != 0)):
        raise OverflowError("int too big to convert")
    if length == 0:
        return bytes()
    made = raw_text_new(length)
    for at in range(length):
        place = length - 1 - at if is_big else at
        raw_text_put(made, place, value >> min(at * 8, 63) & 255)
    return bytes(raw_text_end(made, length, length))


def int_bit_length(n: int) -> int:
    if n == -9223372036854775808:
        return 64
    left = abs(n)
    count = 0
    while left > 0:
        left >>= 1
        count += 1
    return count


def int_bit_count(n: int) -> int:
    if n == -9223372036854775808:
        return 1
    left = abs(n)
    count = 0
    while left > 0:
        left &= left - 1
        count += 1
    return count


def int_conjugate(n: int) -> int:
    return n


def int_as_integer_ratio(n: int) -> tuple[int, int]:
    return n, 1


def int_is_integer(n: int) -> bool:
    return True


def float_conjugate(x: float) -> float:
    return x


def float_is_integer(x: float) -> bool:
    return raw_floor(x) == x and x - x == 0.0
