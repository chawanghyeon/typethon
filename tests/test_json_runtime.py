import json
import subprocess
from pathlib import Path

import pytest

from typethon import driver
from typethon.emit_c import Literals, pow10_table
from typethon.headers import RUNTIME, header
from typethon.json_c import json_prelude
from typethon.unicode import definitions

HARNESS = """int main(void) {
    char top;
    tt_runtime_init(&top);
    static char buf[1 << 16];
    int64_t n = (int64_t)fread(buf, 1, sizeof buf, stdin);
    char mode = buf[0];
    tt_str text = tt_str_view(buf + 1, n - 1);
    tt_text out = {0};
    if (mode == 'r' || mode == 'y') {
        tt_json_put_float(&out, strtod(buf + 1, NULL), mode == 'y');
    } else {
        tt_json_doc doc = {0};
        bool ok = mode == 'p' ? tt_json_parse_python(&text, &doc) : tt_json_parse(&text, &doc);
        if (ok) {
            tt_json_put_node(&out, doc.root, mode == 'p');
            tt_json_free(&doc);
        } else {
            tt_json_describe(&doc, &out);
            char tail[48];
            int k = snprintf(tail, sizeof tail, "|%lld", (long long)tt_json_error_chars(&doc));
            tt_text_put(&out, tail, (size_t)k);
        }
    }
    fwrite(out.ptr, 1, (size_t)out.len, stdout);
    tt_free(out.ptr);
    return 0;
}
"""

PYTHON_ERRORS = [
    "",
    "   ",
    "[",
    "[1,",
    "[1 2]",
    "[1,]",
    '{"a"}',
    '{"a":1,}',
    "{a:1}",
    '{"a":1 "b":2}',
    '"abc',
    '"a\\q"',
    '"a\\u12"',
    '"a\nb"',
    "01",
    "1.",
    "-",
    "1 2",
    "nul",
    "tru",
    "[1]]",
]

PYTHON_VALUES = [
    "null",
    "true",
    ' [1, 2.5, -3e2, "x"] ',
    '{"a": [1, {"b": null}], "a": 2}',
    '"\\ud83d\\ude00 \\u00e9 \\n"',
    "123456789012345678901234567890",
    "[]",
    "{}",
]

FLOATS = [
    "0.0",
    "-0.0",
    "1.0",
    "1.5",
    "100.0",
    "1e16",
    "1e15",
    "1.5e-7",
    "0.0001",
    "0.00001",
    "123456789.125",
    "5e-324",
]


def run_harness(tmp_path: Path, mode: str, text: str) -> str:
    exe = tmp_path / "json_harness"
    if not exe.exists():
        parts = [Literals().definition(), json_prelude()[0], *(header(n) for n in RUNTIME)]
        parts.insert(1 + RUNTIME.index("format.h"), pow10_table())
        parts += [*definitions({"isspace", "repr"}), *json_prelude()[1:], HARNESS]
        driver.compile_c("\n".join(parts), tmp_path / "json_harness.c", [*driver.C_FLAGS, *driver.SANITIZE_FLAGS], exe)
    done = subprocess.run([str(exe)], input=(mode + text).encode(), check=False, capture_output=True, timeout=60)
    assert done.returncode == 0, done.stderr.decode()
    return done.stdout.decode()


def python_error(text: str) -> str:
    try:
        json.loads(text)
    except json.JSONDecodeError as e:
        return f"{e.msg}|{e.pos}"
    raise AssertionError(text)


@pytest.fixture(scope="module")
def tmp(tmp_path_factory: pytest.TempPathFactory) -> Path:
    return tmp_path_factory.mktemp("json")


@pytest.mark.parametrize("text", PYTHON_ERRORS)
def test_python_mode_gives_the_message_and_position_of_json_loads(tmp: Path, text: str) -> None:
    assert run_harness(tmp, "p", text) == python_error(text)


@pytest.mark.parametrize("text", PYTHON_VALUES)
def test_python_mode_reads_what_json_loads_reads(tmp: Path, text: str) -> None:
    assert json.loads(run_harness(tmp, "p", text)) == json.loads(text)


@pytest.mark.parametrize(
    ("text", "message"),
    [
        ("", "EOF while parsing a value at line 1 column 0|0"),
        ("{a:1}", "key must be a string at line 1 column 2|1"),
        ("[1,]", "trailing comma at line 1 column 4|3"),
        ("[1 2]", "expected `,` or `]` at line 1 column 4|3"),
        ("-", "EOF while parsing a value at line 1 column 1|1"),
        ("01", "invalid number at line 1 column 2|1"),
        ("[1] x", "trailing characters at line 1 column 5|4"),
        ('"a\\q"', "invalid escape at line 1 column 4|3"),
    ],
)
def test_jiter_mode_gives_pydantic_core_messages(tmp: Path, text: str, message: str) -> None:
    assert run_harness(tmp, "j", text) == message


@pytest.mark.parametrize("text", FLOATS)
def test_python_floats_print_as_json_dumps_does(tmp: Path, text: str) -> None:
    assert run_harness(tmp, "y", text) == json.dumps(float(text))


@pytest.mark.parametrize(
    ("text", "shown"),
    [
        ("1.0", "1.0"),
        ("100.0", "100.0"),
        ("1e16", "1e16"),
        ("1e15", "1000000000000000.0"),
        ("1.5e-7", "1.5e-7"),
        ("0.0001", "0.0001"),
        ("0.00001", "0.00001"),
        ("0.000001", "1e-6"),
        ("-0.0", "-0.0"),
        ("123456789.125", "123456789.125"),
    ],
)
def test_serializer_floats_print_as_ryu_does(tmp: Path, text: str, shown: str) -> None:
    assert run_harness(tmp, "r", text) == shown
