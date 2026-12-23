import ast

from typethon.diagnostics.errors import Code, error_at, help_only, import_fix
from typethon.middle.program import SystemFn
from typethon.middle.system import SYSTEM_MODULES, Arg, Entry, default_of, label, lookup, result
from typethon.middle.types import ListT, Type, shares, show
from typethon.syntax.astutil import dotted_name
from typethon.typeck.context import CheckContext

SYSTEM_HELP = {
    "logging.getLogger": "a logger is used as `logging.getLogger(name).info(...)`, or kept in a module-level "
    "`logger = logging.getLogger(__name__)`",
}


class SystemCalls(CheckContext):
    def system_root(self, f: ast.Attribute) -> str | None:
        path = dotted_name(f)
        root = path.partition(".")[0] if path else ""
        return root if root in SYSTEM_MODULES else None

    def is_system(self, f: ast.Attribute) -> bool:
        root = self.system_root(f)
        if root is None:
            return False
        local = root in self.current().vars or root in self.classes or root in self.funcs or root in self.enums
        return not local and root not in self.module.constants and root not in self.module.temporal

    def system_call(self, e: ast.Call, f: ast.Attribute) -> Type:
        path, root = dotted_name(f), self.system_root(f)
        assert path is not None and root is not None
        if root not in self.module.systems:
            raise error_at(f, Code.MISSING_IMPORT, f"`{path}` is used without `import {root}`", import_fix(root))
        found = lookup(path, len(e.args) + len(e.keywords))
        if found is None or found[0] == "logging.getLogger":
            fix = help_only(SYSTEM_HELP[path]) if path in SYSTEM_HELP else None
            raise error_at(f, Code.UNRESOLVED_IMPORT, f"`{path}` is not supported here", fix)
        return self.system_typed(e, *found)

    def system_typed(self, e: ast.Call, key: str, entry: Entry) -> Type:
        what = label(key)
        if entry.executable and not self.module.executable:
            raise error_at(e, Code.INVALID_CALL, f"{what} is empty in an extension module: Python's caller owns it")
        self.bind(e, [(p.name, default_of(p)) for p in entry.args], what)
        given = self.arguments.get(e, e.args)
        self.arity(e, given, len(entry.args), what)
        types = [self.system_argument(a, p, i, what) for i, (a, p) in enumerate(zip(given, entry.args, strict=True))]
        if entry.unshared:
            self.require_unshared(e, key, types)
        self.calls[e] = SystemFn(key)
        return result(entry, types)

    def system_argument(self, a: ast.expr, p: Arg, i: int, what: str) -> Type:
        only = p.kinds[0] if len(p.kinds) == 1 and not isinstance(p.kinds[0], str) else None
        got = self.expr(a, only, p.mode)
        if not any(isinstance(got, ListT) if isinstance(k, str) else got == k for k in p.kinds):
            wanted = " or ".join("a list" if isinstance(k, str) else show(k) for k in p.kinds)
            raise error_at(
                a, Code.INVALID_ARGUMENT_TYPE, f"argument {i + 1} of {what} must be {wanted}, got {show(got)}"
            )
        if p.literal:
            self.literal_argument(a, p, what)
        return got

    def literal_argument(self, a: ast.expr, p: Arg, what: str) -> None:
        if not isinstance(a, ast.Constant):
            raise error_at(a, Code.INVALID_FORMAT, f"`{p.name}` of {what} is written out, so typethon checks it")
        problem = p.valid(str(a.value)) if p.valid is not None else None
        if problem is not None:
            raise error_at(a, Code.INVALID_FORMAT, problem)

    def require_unshared(self, e: ast.Call, key: str, types: list[Type]) -> None:
        item = next(t for t in types if isinstance(t, ListT)).elem
        if shares(item):
            raise error_at(
                e,
                Code.SHARED_REFERENCE,
                f"`{key.partition('/')[0]}` hands out an item of the list in CPython, so {show(item)} would be shared",
                help_only("pick an index with `random.randrange(len(xs))` and copy that item with `copy.deepcopy`"),
            )
