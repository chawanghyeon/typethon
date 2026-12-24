from support.native import GUARD

from typethon import driver
from typethon.mir.body import Assert
from typethon.mir.build_checks import TOO_BIG

INDEX = "list index out of range"
STORE = "list assignment index out of range"
STACK = "maximum recursion depth exceeded"


def checks(body: str, name: str = "f") -> list[str]:
    source = "from typethon import borrow, inout\n" + body + "\n\ndef main() -> None:\n    pass\n" + GUARD
    _, bodies = driver.lower(source)
    (found,) = [b for b in bodies if b.name == name]
    messages = [blk.terminator.message for blk in found.blocks if isinstance(blk.terminator, Assert)]
    return [m for m in messages if m != STACK]


def indexes(messages: list[str]) -> int:
    return len([m for m in messages if m in (INDEX, STORE)])


def divisions(messages: list[str]) -> int:
    return len([m for m in messages if "division" in m or "modulo" in m])


def test_a_counted_loop_over_a_list_reads_it_without_a_check() -> None:
    source = (
        "def f(xs: list[int]) -> int:\n"
        "    total = 0\n"
        "    for i in range(len(xs)):\n"
        "        total += xs[i]\n"
        "    return total\n"
    )
    assert checks(source) == [TOO_BIG]


def test_a_loop_bound_in_a_condition_proves_the_next_element() -> None:
    source = (
        "def f(xs: list[int]) -> int:\n"
        "    total = 0\n"
        "    i = 0\n"
        "    while i + 1 < len(xs):\n"
        "        total += xs[i] + xs[i + 1]\n"
        "        i += 1\n"
        "    return total\n"
    )
    assert indexes(checks(source)) == 0


def test_a_condition_on_the_index_proves_it() -> None:
    source = (
        "def f(xs: list[int], i: int) -> int:\n    if 0 <= i and i < len(xs):\n        return xs[i]\n    return 0\n"
    )
    assert indexes(checks(source)) == 0


def test_a_repeated_index_is_checked_once() -> None:
    source = "def f(xs: inout[list[int]], i: int) -> int:\n    xs[i] = xs[i] + 1\n    return xs[i]\n"
    assert indexes(checks(source)) == 1


def test_a_repeated_index_is_checked_again_after_the_list_shrinks() -> None:
    source = "def f(xs: inout[list[int]], i: int) -> int:\n    a = xs[i]\n    xs.pop()\n    return a + xs[i]\n"
    assert indexes(checks(source)) == 2


def test_a_repeated_index_is_checked_again_after_the_index_changes() -> None:
    source = "def f(xs: list[int], i: int) -> int:\n    a = xs[i]\n    i += 1\n    return a + xs[i]\n"
    assert indexes(checks(source)) == 2


def test_a_list_that_shrinks_in_the_loop_keeps_its_check() -> None:
    source = (
        "def f(xs: inout[list[int]]) -> int:\n"
        "    total = 0\n"
        "    for i in range(len(xs)):\n"
        "        xs.pop()\n"
        "        total += xs[i]\n"
        "    return total\n"
    )
    assert indexes(checks(source)) == 1


def test_a_list_changed_by_a_call_keeps_its_check() -> None:
    source = (
        "def shrink(xs: inout[list[int]]) -> None:\n"
        "    xs.clear()\n\n\n"
        "def f(xs: inout[list[int]]) -> int:\n"
        "    i = 0\n"
        "    total = 0\n"
        "    while i < len(xs):\n"
        "        shrink(xs)\n"
        "        total += xs[i]\n"
        "        i += 1\n"
        "    return total\n"
    )
    assert indexes(checks(source)) == 1


def test_a_list_changed_through_a_lent_reference_keeps_its_check() -> None:
    source = (
        "def same(xs: list[int]) -> borrow[list[int]]:\n"
        "    return xs\n\n\n"
        "def f(xs: inout[list[int]]) -> int:\n"
        "    n = len(xs)\n"
        "    r = same(xs)\n"
        "    r.clear()\n"
        "    if n > 0:\n"
        "        return xs[n - 1]\n"
        "    return 0\n"
    )
    assert indexes(checks(source)) == 1


def test_a_module_value_changed_by_a_call_keeps_its_check() -> None:
    source = (
        "data = [1, 2, 3]\n\n\n"
        "def drop_all() -> None:\n"
        "    global data\n"
        "    data.clear()\n\n\n"
        "def f() -> int:\n"
        "    n = len(data)\n"
        "    drop_all()\n"
        "    total = 0\n"
        "    for i in range(n):\n"
        "        total += data[i]\n"
        "    return total\n"
    )
    assert indexes(checks(source)) == 1


def test_another_lists_length_does_not_prove_the_index() -> None:
    source = (
        "def f(xs: list[int], ys: list[int]) -> int:\n"
        "    total = 0\n"
        "    for i in range(len(ys)):\n"
        "        total += xs[i]\n"
        "    return total\n"
    )
    assert indexes(checks(source)) == 1


def test_an_index_that_changed_after_the_condition_keeps_its_check() -> None:
    source = (
        "def f(xs: list[int], n: int) -> int:\n"
        "    i = 0\n"
        "    if i < len(xs):\n"
        "        i = n\n"
        "        return xs[i]\n"
        "    return 0\n"
    )
    assert indexes(checks(source)) == 1


def test_a_list_replaced_after_the_length_was_read_keeps_the_check() -> None:
    source = (
        "def f() -> int:\n"
        "    xs = [1, 2, 3]\n"
        "    n = len(xs)\n"
        "    xs = [4]\n"
        "    total = 0\n"
        "    for i in range(n):\n"
        "        total += xs[i]\n"
        "    return total\n"
    )
    assert indexes(checks(source)) == 1


def test_dividing_by_a_constant_needs_no_check() -> None:
    assert checks("def f(a: int) -> int:\n    return a // 2 + a % 3\n") == []


def test_dividing_by_a_variable_keeps_its_check() -> None:
    assert divisions(checks("def f(a: int, b: int) -> int:\n    return a // b\n")) == 1


def test_the_sum_of_bounded_values_needs_no_check() -> None:
    assert checks("def f() -> int:\n    x = 5\n    y = x * 3\n    return x + y + 1\n") == []


def test_an_addition_below_the_limit_needs_no_check_and_at_the_limit_keeps_it() -> None:
    below = "def f(x: int) -> int:\n    if x < 9223372036854775807:\n        return x + 1\n    return x\n"
    at = "def f(x: int) -> int:\n    if x <= 9223372036854775807:\n        return x + 1\n    return x\n"
    assert checks(below) == []
    assert checks(at) == [TOO_BIG]


def test_an_addition_to_an_unknown_value_keeps_its_check() -> None:
    assert checks("def f(x: int, y: int) -> int:\n    return x + y\n") == [TOO_BIG]


def test_a_counter_that_stops_below_a_bound_does_not_overflow() -> None:
    source = "def f(n: int) -> int:\n    i = 0\n    while i < n:\n        i += 1\n    return i\n"
    assert checks(source) == []
