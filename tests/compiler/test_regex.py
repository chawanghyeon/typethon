import random
from dataclasses import replace
from pathlib import Path

from support.native import GUARD, SANITIZED_BUSY, clean_output, run_built, run_cpython, run_native

from typethon import driver
from typethon.codegen.headers import CProgram

ATOMS = ("a", "b", "[ab]", ".", "", "^", "$", r"\b")
TIED = (*ATOMS, "(?=a)", "(?!b)", "(?<=a)", "[^a]", "(?>a|ab)", "(?:a|b)*+")
REPEATS = ("", "*", "+", "?", "*?", "+?", "??", "{2}", "{0,2}", "{2,}?", "{1,3}")
TEXTS = ["", "a", "b", "aab", "abab", "aaaaab", "bbaabaa"]
DEPTH = 4
PATTERNS = 80
STEPS = "#define TT_RX_FREE_STEPS 4096"
GIVEN_STEPS = """static int64_t given_steps;
__attribute__((constructor)) static void read_steps(int argc, char **argv) {
    given_steps = argc > 1 ? strtoll(argv[1], NULL, 10) : 4096;
}
#define TT_RX_FREE_STEPS given_steps"""
LONG = 20_000
HARD = f"""import re


def main() -> None:
    text = "a" * {LONG} + "b"
    print(re.search(r"(a+)+$", text) is None)
    print(re.fullmatch(r"(?:a|aa)+c", text) is None)
    print(re.match(r"(?:(\\w+)\\s?)*;", text) is None)
    print(re.search(r"(?:a{{1,3}}){{2,9}}c", text) is None)
    print(len(re.findall(r"(?:a*)*c|b", text)), re.sub(r"(a+?)+?c|b", "-", text) == "a" * {LONG} + "-")
    m = re.search(r"(a+)+$", text + "aaa")
    if m is not None:
        print(m.span(), m.group(1))
    try:
        print(re.search(r"(?:a|aa){{1,100000}}c", text) is None)
    except MemoryError as e:
        print(e)
{GUARD}"""


def made(rng: random.Random, depth: int, atoms: tuple[str, ...] = ATOMS) -> str:
    if depth == 0:
        return rng.choice(atoms)
    first = made(rng, depth - 1, atoms)
    kind = rng.randrange(4)
    if kind == 0:
        return first + made(rng, depth - 1, atoms)
    if kind == 1:
        return f"(?:{first}|{made(rng, depth - 1, atoms)})"
    return f"{rng.choice(('(', '(?:'))}{first}){rng.choice(REPEATS)}"


def scanning(patterns: list[str]) -> str:
    lines = ["import re"]
    for k, pattern in enumerate(patterns):
        lines += ["", "", f"def scan_{k}(text: str) -> None:", f'    for m in re.finditer(r"{pattern}", text):']
        lines.append(f"        print({k}, m.span(), m.groups(), m.lastindex)")
    lines += ["", "", "def main() -> None:", f"    for text in {TEXTS!r}:"]
    lines += [f"        scan_{k}(text)" for k in range(len(patterns))]
    return "\n".join(lines) + "\n" + GUARD


def scanning_at_run_time(patterns: list[str]) -> str:
    return f"""import re

PATTERNS = {patterns!r}


def main() -> None:
    for pattern in PATTERNS:
        compiled = re.compile(pattern)
        for text in {TEXTS!r}:
            for m in compiled.finditer(text):
                print(pattern, [m.span(k) for k in range(compiled.groups + 1)], m.lastindex)
            print(compiled.fullmatch(text) is None, compiled.match(text, 1) is None)
{GUARD}"""


def printed(code: CProgram, exe: Path) -> list[str]:
    assert STEPS in code.text
    built = replace(code, text=code.text.replace(STEPS, GIVEN_STEPS))
    return [clean_output(done) for done in run_built(built, SANITIZED_BUSY, exe, [[str(-(1 << 40))], [str(1 << 40)]])]


def matches_as_cpython(source: str, tmp_path: Path) -> None:
    want = run_cpython(source)
    assert want.returncode == 0, want.stderr
    code = driver.to_c(source)
    always, never = printed(code, tmp_path / "scan")
    assert always.splitlines() == never.splitlines()
    assert always.splitlines() == want.stdout.splitlines()


def test_remembering_failed_states_changes_no_match_and_no_group(tmp_path: Path) -> None:
    rng = random.Random(7)
    matches_as_cpython(scanning([made(rng, DEPTH) for _ in range(PATTERNS)]), tmp_path)


def test_patterns_built_at_run_time_give_the_spans_of_cpython(tmp_path: Path) -> None:
    rng = random.Random(5)
    patterns = [made(rng, DEPTH, TIED if k % 2 else ATOMS) for k in range(2 * PATTERNS)]
    matches_as_cpython(scanning_at_run_time(patterns), tmp_path)


def test_a_pattern_with_many_ways_to_fail_takes_linear_time(tmp_path: Path) -> None:
    done = run_native(HARD, tmp_path)
    assert (done.returncode, done.stderr) == (0, "")
    assert done.stdout.splitlines() == [
        *["True"] * 4,
        "1 True",
        f"({LONG + 1}, {LONG + 4}) aaa",
        "the regular expression needs too much memory",
    ]
