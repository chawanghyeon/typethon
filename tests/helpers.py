import textwrap

import pytest

from typethon import driver
from typethon.errors import CompileError


def source(code: str) -> str:
    return textwrap.dedent(code).strip() + "\n"


def compile_error(code: str) -> CompileError:
    with pytest.raises(CompileError) as info:
        driver.check(source(code))
    return info.value
