total = 0
label = "zero"
STEP = 5


def bump(by: int) -> int:
    global total, label
    total += by
    label = f"now {total}"
    return total
