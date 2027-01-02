from typethon import inout

__all__ = ["added", "divided", "limbs_of", "order", "root", "shifted", "taken_from", "text_of", "times"]

BASE = 1000000000
TENS: list[int] = [1, 10, 100, 1000, 10000, 100000, 1000000, 10000000, 100000000]


def trim(limbs: inout[list[int]]) -> None:
    while limbs and limbs[-1] == 0:
        limbs.pop()


def limbs_of(digits: str) -> list[int]:
    made: list[int] = []
    stop = raw_text_bytes(digits)
    while stop > 0:
        start = max(stop - 9, 0)
        limb = 0
        for at in range(start, stop):
            limb = limb * 10 + raw_text_byte(digits, at) - 48
        made.append(limb)
        stop = start
    trim(made)
    return made


def text_of(limbs: list[int]) -> str:
    if not limbs:
        return "0"
    maker = TextMaker()
    maker.reserve(9 * len(limbs))
    is_first = True
    for at in range(len(limbs) - 1, -1, -1):
        limb = limbs[at]
        if is_first:
            maker.add_int(limb)
            is_first = False
            continue
        unit = 100000000
        while unit > 0:
            maker.add_byte(48 + limb // unit % 10)
            unit //= 10
    return maker.done()


def order(a: list[int], b: list[int]) -> int:
    if len(a) != len(b):
        return 1 if len(a) > len(b) else -1
    for at in range(len(a) - 1, -1, -1):
        if a[at] != b[at]:
            return 1 if a[at] > b[at] else -1
    return 0


def added(a: list[int], b: list[int]) -> list[int]:
    made: list[int] = []
    carry = 0
    for at in range(max(len(a), len(b))):
        sum = carry + (a[at] if at < len(a) else 0) + (b[at] if at < len(b) else 0)
        carry = 1 if sum >= BASE else 0
        made.append(sum - BASE if sum >= BASE else sum)
    if carry > 0:
        made.append(carry)
    return made


def taken_from(a: list[int], b: list[int]) -> list[int]:
    made: list[int] = []
    borrow = 0
    for at in range(len(a)):
        rest = a[at] - borrow - (b[at] if at < len(b) else 0)
        borrow = 1 if rest < 0 else 0
        made.append(rest + BASE if rest < 0 else rest)
    trim(made)
    return made


def times(a: list[int], b: list[int]) -> list[int]:
    if not a or not b:
        return []
    made = [0] * (len(a) + len(b))
    for at, one in enumerate(a):
        carry = 0
        for to, other in enumerate(b):
            whole = one * other + made[at + to] + carry
            carry = whole // BASE
            made[at + to] = whole - carry * BASE
        made[at + len(b)] = carry
    trim(made)
    return made


def times_small(a: list[int], by: int) -> list[int]:
    made: list[int] = []
    carry = 0
    for limb in a:
        whole = limb * by + carry
        carry = whole // BASE
        made.append(whole - carry * BASE)
    if carry > 0:
        made.append(carry)
    trim(made)
    return made


def shifted(a: list[int], tens: int) -> list[int]:
    if not a or tens <= 0:
        return [limb for limb in a]
    made = [0] * (tens // 9)
    made.extend(times_small(a, TENS[tens % 9]) if tens % 9 > 0 else a)
    return made


def divided_small(a: list[int], by: int) -> tuple[list[int], int]:
    made = [0] * len(a)
    rest = 0
    for at in range(len(a) - 1, -1, -1):
        whole = rest * BASE + a[at]
        made[at] = whole // by
        rest = whole % by
    trim(made)
    return made, rest


def halved(a: list[int]) -> list[int]:
    return divided_small(a, 2)[0]


def divided(a: list[int], b: list[int]) -> tuple[list[int], list[int]]:
    if order(a, b) < 0:
        return [], [limb for limb in a]
    if len(b) == 1:
        made, left = divided_small(a, b[0])
        return made, [left] if left > 0 else []
    grown = BASE // (b[-1] + 1)
    rest = times_small(a, grown)
    by = times_small(b, grown)
    size = len(by)
    while len(rest) <= len(a):
        rest.append(0)
    top = by[-1]
    second = by[-2]
    made = [0] * (len(a) - size + 1)
    for at in range(len(a) - size, -1, -1):
        whole = rest[at + size] * BASE + rest[at + size - 1]
        guess = whole // top
        left = whole - guess * top
        while guess >= BASE or guess * second > left * BASE + rest[at + size - 2]:
            guess -= 1
            left += top
            if left >= BASE:
                break
        borrow = 0
        for to in range(size):
            part = rest[at + to] - guess * by[to] - borrow
            borrow = -(part // BASE)
            rest[at + to] = part + borrow * BASE
        last = rest[at + size] - borrow
        if last < 0:
            guess -= 1
            carry = 0
            for to in range(size):
                part = rest[at + to] + by[to] + carry
                carry = 1 if part >= BASE else 0
                rest[at + to] = part - BASE if part >= BASE else part
            last += carry
        rest[at + size] = last
        made[at] = guess
    trim(made)
    trim(rest)
    return made, divided_small(rest, grown)[0]


def root(of: list[int], digits: int) -> tuple[list[int], bool]:
    guess = shifted([1], digits)
    while True:
        other = divided(of, guess)[0]
        if order(guess, other) <= 0:
            break
        guess = halved(added(guess, other))
    return guess, order(times(guess, guess), of) == 0
