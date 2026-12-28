from pathlib import Path

from support.native import both

READING = """import configparser


def read(text: str) -> str:
    cfg = configparser.ConfigParser()
    cfg.read_string(text)
    return cfg.get("a", "x")


def added(name: str) -> None:
    cfg = configparser.ConfigParser()
    cfg.add_section(name)
    cfg.add_section(name)
"""

ERRORS = """import copy
import pickle

import mod

LOOKUPS = ["[a]\\nx = %(no)s\\n", "[a]\\nx = %q\\n", "[a]\\nx = %(x)s\\n", "[b]\\n", "[a]\\n"]
LAYOUTS = ["[a]\\nx = 1\\nx = 2\\n", "[a]\\n[a]\\n", "x = 1\\n", "[a]\\nnothing here\\nx = 1\\n!!\\n"]
for call, text in [*((mod.read, text) for text in LOOKUPS + LAYOUTS), (mod.added, "a")]:
    try:
        call(text)
    except Exception as e:
        print(type(e).__name__, e.args, str(e))
        for again in (pickle.loads(pickle.dumps(e)), copy.copy(e)):
            print(type(again) is type(e), again.args == e.args, str(again) == str(e))
"""


def test_an_error_of_configparser_has_the_arguments_that_make_it_again(tmp_path: Path) -> None:
    got, want = both(tmp_path, READING, ERRORS)
    assert got == want
