import ast
import random
import re
import warnings
from dataclasses import replace
from pathlib import Path

import pytest
from support.native import GUARD, run_c, run_native

from typethon import driver
from typethon.codegen.intrinsics import c_string
from typethon.diagnostics.errors import CompileError
from typethon.libraries.re.regex_compile import compile_regex

USES_COMPILER = f"""import re


def main() -> None:
    print(re.search("".join(["a", "+"]), "caat") is not None)
{GUARD}"""
SHOW = """
static void show(const char *text, int64_t size, int64_t flags) {
    tt_str pattern = tt_str_view(text, size);
    tt_bytes made = tt_rx_compile(&pattern, flags, 0);
    if (tt_unwinding) {
        printf("raised %.*s\\036", (int)tt_raised.text.len, tt_raised.text.ptr);
        tt_unwinding = false;
        return;
    }
    const int32_t *words = (const int32_t *)(const void *)made.ptr;
    if (!words[0]) {
        printf("no %d %.*s\\036", words[1], (int)(made.len - 8), made.ptr + 8);
        tt_free(made.ptr);
        return;
    }
    printf("ok %d %d", words[3], words[4]);
    for (int k = 0; k <= words[4]; k++) {
        tt_str name = tt_rx_made_text(&made, k, 0);
        printf(" <%.*s>", (int)name.len, name.ptr);
        tt_drop_str(&name);
    }
    for (int k = 0; k < words[1] + words[2]; k++) printf(" %d", words[5 + k]);
    printf("\\036");
    tt_free(made.ptr);
}
"""
VALID = [
    *["", "a", "abc|abd|ab", "a|b|[c-e]|\\d", "(a)(?P<name>b)?(?:c)"],
    *["(?:a|bc)*?d", "[^a]", "[^\\W\\d_]", "[]a-]", "[a\\]b]"],
    *["a{2}b{,3}c{4,}d{1,2}?", "a{", "a{,", "a{x}", "{}", "x{}"],
    *["(?:ab)++(?>c|d)e*+", "(?i:a)b(?-i:c)", "(?ims)a.$"],
    *["(?x) a b # c\n [ ]", "(?x:a b)c d", "(?=a)(?!b)(?<=c)(?<!de)", "(?P<n>a)(?P=n)\\1"],
    *["(<)?a(?(1)>|b)", "(?P<q>')?a(?(q)')", "\\A\\Z\\b\\B^$", "\\x41\\u00e9\\U0001F600\\012\\0\\101"],
    *["[\\b\\101-\\x5a]"],
    *["\\.\\-\\é", "(?a:\\w\\b)\\s", "((a*)*)*", "(?:(?:a|b){2,3}c?){1,4}"],
    *["(?#note)a", "(|a)", "a||b", "[aab-db-d]", "\\d+"],
    *["\u00df", "k", "[k-l]", "[^s]", "\u01c5", "[\u03b1-\u03c9]", "\u00b5", "\u0130", "\ufb05", "\\w[\\d-]"],
    *["[\\x00-\\U0010ffff]", "[\U0001f000-\U0001f0ff]", "[^\u212a]", "[a-z\u0430-\u044f]", "\u1e9e"],
]
INVALID = [
    *["(", ")", "a)", "(a", "(?", "(?P", "(?P<", "(?P<>a)", "(?P<n"],
    *["(?P<1>a)", "(?P<a b>c)", "(?P=n)", "(?Px)", "(?<x)"],
    *["(?y)", "(?~a)", "[", "[a", "[^", "[]", "[a-", "[b-a]", "[\\d-a]"],
    *["[a-\\w]", "*", "+a", "a**", "a+*", "^*", "(?:)*{2}"],
    *["a{3,2}", "a{99999999999}", "a{1,4294967295}", "\\", "a\\", "\\q"],
    *["[\\q]", "\\x4", "\\u12", "\\U00110000", "\\1", "(\\1)"],
    *["(a)\\2", "\\400", "[\\400]", "[\\8]", "(?i", "(?i-", "(?i-)"],
    *["(?i-i:a)", "(?-a:b)", "(?au:b)", "(?L)", "(?i%)", "(?iz)"],
    *["a(?i)b", "(?#abc", "(?(1)a|b|c)", "(?(0)a)", "(?(2)a)(b)"],
    *["(?(n)a)", "(?(1)a", "(?P<n>a)(?P<n>b)", "(?<=a+)b"],
    *["(?<=(a)\\1)b", "(?<=a|bc)d", "é(", "\n(a", "(?P<é>a)(?P<é>b)", "(?<", "(?<=", "x|*"],
]
FLAGS = [
    0,
    re.IGNORECASE,
    re.VERBOSE,
    re.MULTILINE | re.DOTALL,
    re.ASCII,
    re.IGNORECASE | re.ASCII,
    re.IGNORECASE | re.MULTILINE,
]
TOKENS = [
    *["a", "b", "é", "\u212a", " ", "#", "\n", "-", "\\d", "\\W", "\\b"],
    *["\\1", "\\x41", "\\07", "\\400", "\\", ".", "^", "$"],
    *["(", "(", "(?:", "(?P<n>", "(?=", "(?!", "(?<=", "(?>", "(?(1)"],
    *["(?i:", "(?#c)", ")", ")", ")", ")", "|", "|"],
    *["*", "+", "?", "{2}", "{1,3}", "{", "}", "[a-c]", "[^b]", "[\\w-]", "[", "]", "??", "*+"],
]
SOUPS = 4000


def expected(pattern: str, flags: int) -> str:
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            re.compile(pattern, flags)
    except re.error as e:
        return f"no {-1 if e.pos is None else e.pos} {e.msg}"
    except (ValueError, OverflowError) as e:
        return f"raised {e}"
    try:
        made = compile_regex(pattern, ast.Pass(lineno=1, col_offset=0), flags, rust=False)
    except CompileError:
        return "no"
    names = "".join(f" <{name}>" for name in made.names)
    return f"ok {made.flags} {made.groups}{names} {' '.join(map(str, [*made.code, *made.linear]))}"


def compiled_in_c(cases: list[tuple[str, int]], exe: Path) -> list[str]:
    code = driver.to_c(USES_COMPILER)
    assert code.text.count("int main(") == 1
    rows = "\n".join(f"    show({', '.join(map(str, c_string(pattern)))}, {flags});" for pattern, flags in cases)
    program = code.text.replace("int main(", "int program_main(")
    shown = run_c(replace(code, text=f"{program}{SHOW}int main(void) {{\n{rows}\n    return 0;\n}}\n"), exe)
    return shown.split("\x1e")[:-1]


def agrees(got: str, want: str) -> bool:
    refused = want == "no" or want.startswith("no -1 look")
    return got.startswith("no -1 ") if refused else got == want


def disagreements(cases: list[tuple[str, int]], exe: Path) -> list[tuple[str, int, str, str]]:
    shown = compiled_in_c(cases, exe)
    assert len(shown) == len(cases)
    pairs = zip(cases, shown, strict=True)
    wanted = [(pattern, flags, got, expected(pattern, flags)) for (pattern, flags), got in pairs]
    return [case for case in wanted if not agrees(case[2], case[3])]


@pytest.mark.parametrize("patterns", [VALID, INVALID], ids=["valid", "invalid"])
def test_the_run_time_compiler_makes_the_words_of_the_compile_time_one(patterns: list[str], tmp_path: Path) -> None:
    cases = [(pattern, int(flags)) for pattern in patterns for flags in FLAGS]
    assert disagreements(cases, tmp_path / "words") == []


def test_random_pattern_texts_compile_or_fail_as_in_cpython(tmp_path: Path) -> None:
    rng = random.Random(11)
    soups = ["".join(rng.choices(TOKENS, k=rng.randint(1, 9))) for _ in range(SOUPS)]
    cases = [(soup, int(rng.choice(FLAGS))) for soup in soups]
    assert disagreements(cases, tmp_path / "words") == []


HOSTILE = f"""import re


def tried(name: str, pattern: str, text: str) -> None:
    try:
        print(name, re.search(pattern, text) is not None)
    except re.error as e:
        print(name, e)


def main() -> None:
    tried("deepest", "(" * 250 + "a" + ")" * 250, "a")
    tried("too deep", "(" * 90000, "a")
    tried("repeats", "(?:" * 250 + "a*" + ")*" * 250, "a")
    tried("long", "a" * 100001, "a")
    tried("many words", "a" * 60000, "a")
    tried("many groups", "(a)" * 15000, "a" * 15000)
    tried("many arms", "|".join([f"x{{k}}" for k in range(5000)]), "x4999")
    tried("wide class", "(?i)[" + "".join([chr(65536 + 2 * k) for k in range(30000)]) + "]", chr(65538))
    tried("wider class", "[" + "".join([chr(65536 + 2 * k) for k in range(40000)]) + "]", "a")
    tried("full classes", "(?i)" + "[\\x00-\\ufb4f]" * 12000, "a" * 12000)
    tried("counts", "(?:(?:a{{2147483646}}){{2147483646}}){{2147483646}}", "a" * 100)
    tried("too many", "a{{2147483647}}", "a")
    tried("open classes", "[" * 90000, "a")
{GUARD}"""


def test_a_hostile_pattern_is_refused_or_compiled_in_bounded_time(tmp_path: Path) -> None:
    done = run_native(HOSTILE, tmp_path)
    assert (done.returncode, done.stderr) == (0, "")
    assert done.stdout.splitlines() == [
        "deepest True",
        "too deep a pattern nested more than 250 deep is not supported at position 251",
        "repeats True",
        "long a pattern longer than 100000 characters is not supported",
        "many words a pattern this large is not supported",
        "many groups True",
        "many arms True",
        "wide class True",
        "wider class a pattern this large is not supported",
        "full classes True",
        "counts False",
        "too many a repetition of more than 2147483646 is not supported",
        "open classes unterminated character set at position 0",
    ]
