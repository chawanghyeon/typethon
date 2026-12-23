import random

from support.native import GUARD

from typethon.middle.format_spec import parse

FORMATS_PER_FUNCTION = 50
FORMAT_VALUES = {
    "int": ["0", "7", "-42", "1234567", "-9223372036854775807", "-9223372036854775808", "255", "65", "100000"],
    "float": ["0.0", "-0.0", "3.14159", "-2.5", "1e22", "1.5e-7", "123456.789", "0.5", "1e300 * 1e10", "9.995"],
    "str": ["'héllo'", "''", "'ab'", "'日本'"],
}


def format_spec(rng: random.Random) -> str:
    spec = ""
    if rng.random() < 0.3:
        spec += rng.choice(["*", "é", "0", " ", "日"]) + rng.choice("<>^=")
    elif rng.random() < 0.3:
        spec += rng.choice("<>^=")
    if rng.random() < 0.3:
        spec += rng.choice("+- ")
    if rng.random() < 0.2:
        spec += "#"
    if rng.random() < 0.2:
        spec += "0"
    if rng.random() < 0.5:
        spec += str(rng.choice([rng.randint(0, 20), rng.randint(0, 400)])) if rng.random() < 0.97 else "9" * 20
    if rng.random() < 0.2:
        spec += rng.choice(",_")
    if rng.random() < 0.5:
        spec += "." + (str(rng.choice([rng.randint(0, 17), rng.randint(0, 400)])) if rng.random() < 0.97 else "9" * 20)
    if rng.random() < 0.5:
        spec += rng.choice("bcdeEfFgGosxX%s")
    return spec


def format_program(seed: int, count: int = 300) -> str:
    rng = random.Random(seed)
    lines: list[str] = []
    while len(lines) < count:
        kind = rng.choice(["int", "float", "float", "str"])
        value = rng.choice(FORMAT_VALUES[kind])
        spec = format_spec(rng)
        try:
            format(eval(value), spec)
            parse(spec, kind)
        except (ValueError, OverflowError):
            continue
        if spec.endswith("c") and kind == "int" and not 0 <= int(value) <= 0x10FFFF:
            continue
        lines.append(f'    print({len(lines)}, f"[{{{value}:{spec}}}]")')
    parts = [lines[i : i + FORMATS_PER_FUNCTION] for i in range(0, len(lines), FORMATS_PER_FUNCTION)]
    funcs = "".join(f"def part{k}() -> None:\n" + "\n".join(part) + "\n\n\n" for k, part in enumerate(parts))
    calls = "".join(f"    part{k}()\n" for k in range(len(parts)))
    return funcs + "def main() -> None:\n" + calls + GUARD
