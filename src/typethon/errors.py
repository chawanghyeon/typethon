import ast


class InternalError(Exception):
    pass


class UsageError(ValueError):
    pass


class CompileError(Exception):
    def __init__(self, message: str, line: int, col: int) -> None:
        super().__init__(message)
        self.message = message
        self.line = line
        self.col = col

    def __str__(self) -> str:
        return f"{self.line}:{self.col}: error: {self.message}"


def error_at(node: ast.AST, message: str) -> CompileError:
    return CompileError(message, getattr(node, "lineno", 0), getattr(node, "col_offset", -1) + 1)


def already_named(node: ast.AST, name: str, kind: str) -> CompileError:
    return error_at(node, f"`{name}` is already a name; choose another {kind} name")
