import ast
from collections.abc import Mapping
from typing import TypeGuard

from typethon.middle.intrinsic import Intrinsic
from typethon.middle.program import CallTarget

KEY_OPERATORS: dict[type[ast.operator], Intrinsic] = {
    ast.BitOr: Intrinsic.KEYS_OR,
    ast.BitAnd: Intrinsic.KEYS_AND,
    ast.Sub: Intrinsic.KEYS_SUB,
    ast.BitXor: Intrinsic.KEYS_XOR,
}


def key_sides(e: ast.BinOp, calls: Mapping[ast.Call, CallTarget]) -> list[ast.expr]:
    return [
        side.args[0] if isinstance(side, ast.Call) and calls.get(side) is Intrinsic.KEY_SET else side
        for side in (e.left, e.right)
    ]


def defaulted_get(e: ast.expr, calls: Mapping[ast.Call, CallTarget]) -> TypeGuard[ast.Call]:
    return isinstance(e, ast.Call) and len(e.args) == 2 and calls.get(e) is Intrinsic.DICT_GET
