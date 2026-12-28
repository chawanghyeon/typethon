import ast
import os

from typethon.diagnostics.codes import Code
from typethon.diagnostics.errors import Applicability, Diagnostics, Fix, error_at, help_only, replaced
from typethon.libraries.os.environment import ENVIRON_READ_ONLY, ENVIRON_WRITES, lower_writes
from typethon.libraries.os.table import CONSTANTS, TABLE
from typethon.middle.natives import built
from typethon.syntax.annotation_parts import last_name
from typethon.syntax.astutil import anchor_of, placed, source_text
from typethon.syntax.calls import called_name
from typethon.syntax.expressions import is_constant, is_none, named
from typethon.syntax.import_forms import imports_module, local_name, reads_member, reads_module, rewrites_module
from typethon.syntax.imports import loads_from
from typethon.syntax.names import attributes_in, names_of, plain_names
from typethon.syntax.new_nodes import assigning, called, called_method, entries_given, loaded
from typethon.syntax.rebinding import CHANGING_METHODS
from typethon.syntax.statements import after_imports, assigned_targets, replaced_in
from typethon.syntax.walk import Transformer

MODULE = "os"
WALK = "walk"
SCANDIR = "scandir"
LOOPED = (WALK, SCANDIR)
PATH_LIKE = "PathLike"
EXEC, TERMINAL, SIZE = "exec", "terminal", "terminal_size"
WITH_ENVIRONMENT = ("execve", "execvpe")
NAMED = {
    **{"stat": "stat", "lstat": "stat", "stat_result": "stat", "DirEntry": SCANDIR, PATH_LIKE: PATH_LIKE},
    **dict.fromkeys(("execv", "execvp", *WITH_ENVIRONMENT), EXEC),
    **dict.fromkeys((SIZE, f"get_{SIZE}"), TERMINAL),
}
MEMBERS = (*LOOPED, *NAMED)
IMPORTED = {*MEMBERS, *(key.split(".")[1] for key in (*TABLE, *CONSTANTS) if key.startswith(f"{MODULE}."))}
PATH, POSIX = "path", "posixpath"
ENVIRON = "environ"
READERS = ("items", "keys", "values")
COPIED = ("len", "list", "sorted")
ENVIRON_ADVICE = "write `dict(os.environ)`, which copies it, or change it as `os.environ[key] = value`"
PATH_FUNCTIONS = (
    *("normpath", "abspath", "realpath", "relpath"),
    *("commonpath", "commonprefix", "expanduser", "expandvars"),
)
PREFIX = "_os_"
PRUNED = "Walk"
AT_START = "environ_at_start"
NO_NAMES = f"{PREFIX}no_names"
SHOWN = {
    f"{PREFIX}{ENVIRON}": "os.environ",
    f"{PREFIX}{AT_START}": "os.environ",
    **{f"{PREFIX}{name}": f"os.{name}" for name in MEMBERS},
    **{f"{PREFIX}{PATH}_{name}": f"os.{PATH}.{name}" for name in PATH_FUNCTIONS},
    f"{PREFIX}{PRUNED}": "os.walk",
}
BIRTH = "st_birthtime"
KEPT_BIRTH = f"        self.{BIRTH}: float = _os_seconds(ttw__native_fs_stat_part(13), ttw__native_fs_stat_part(14))\n"
NO_BIRTH = f"""
    @property
    def {BIRTH}(self) -> float:
        raise AttributeError("'os.stat_result' object has no attribute '{BIRTH}'")
"""
CONSUMERS = ("list", "next", "sorted")
NEEDS = {
    AT_START: (ENVIRON,),
    SCANDIR: ("stat",),
    WALK: ("names",),
    PRUNED: ("names",),
    "abspath": ("normpath",),
    "relpath": ("normpath", "abspath"),
}
STATS = ("stat", "lstat")
PARTS = {
    ENVIRON: """
def _os_environ() -> dict[str, str]:
    found: dict[str, str] = {}
    for at in range(ttw__native_fs_env_count()):
        name, given, value = ttw__native_fs_env_entry(at).partition("=")
        if given == "=" and name not in found:
            found[name] = value
    return found
""",
    AT_START: """
_os_environ_at_start: dict[str, str] = _os_environ()
""",
    "normpath": """
def _os_path_normpath(path: str) -> str:
    if path == "":
        return "."
    lead = ""
    if path.startswith("/"):
        lead = "//" if path.startswith("//") and not path.startswith("///") else "/"
    kept: list[str] = []
    for part in path.split("/"):
        if part == "" or part == ".":
            continue
        inside = len(kept) > 0 and kept[-1] != ".."
        if part == ".." and inside:
            kept.pop()
        elif part != ".." or lead == "":
            kept.append(part)
    text = lead + "/".join(kept)
    return text if text != "" else "."
""",
    "abspath": """
def _os_path_abspath(path: str) -> str:
    if path.startswith("/"):
        return _os_path_normpath(path)
    return _os_path_normpath(ttw__native_fs_getcwd() + "/" + path)
""",
    "relpath": """
def _os_path_named(path: str) -> list[str]:
    return [part for part in _os_path_abspath(path).split("/") if part != ""]


def _os_path_relpath(path: str, start: str = ".") -> str:
    if path == "":
        raise ValueError("no path specified")
    base = _os_path_named(start)
    parts = _os_path_named(path)
    same = 0
    while same < len(base) and same < len(parts) and base[same] == parts[same]:
        same += 1
    out: list[str] = []
    for _ in range(same, len(base)):
        out.append("..")
    for i in range(same, len(parts)):
        out.append(parts[i])
    return "/".join(out) if len(out) > 0 else "."
""",
    "commonpath": """
def _os_path_commonpath(paths: list[str]) -> str:
    if len(paths) == 0:
        raise ValueError("commonpath() arg is an empty sequence")
    rooted = paths[0].startswith("/")
    split: list[list[str]] = []
    for path in paths:
        if path.startswith("/") != rooted:
            raise ValueError("Can't mix absolute and relative paths")
        split.append([part for part in path.split("/") if part != "" and part != "."])
    same = len(split[0])
    for parts in split:
        k = 0
        while k < same and k < len(parts) and parts[k] == split[0][k]:
            k += 1
        same = k
    return ("/" if rooted else "") + "/".join(split[0][:same])
""",
    "commonprefix": """
def _os_path_commonprefix(m: list[str]) -> str:
    if len(m) == 0:
        return ""
    low, high = min(m), max(m)
    same = 0
    while same < len(low) and same < len(high) and low[same] == high[same]:
        same += 1
    return low[:same]
""",
    "expandvars": """
def _os_path_variable(path: str, at: int) -> int:
    if at < len(path) and path[at] == "{":
        return path.find("}", at) + 1
    end = at
    while end < len(path) and path[end].isascii() and (path[end].isalnum() or path[end] == "_"):
        end += 1
    return end if end > at else 0


def _os_path_expandvars(path: str) -> str:
    parts: list[str] = []
    at = 0
    while at < len(path):
        end = _os_path_variable(path, at + 1) if path[at] == "$" else 0
        if end == 0:
            parts.append(path[at])
            at += 1
            continue
        name = path[at + 1 : end]
        value = os.getenv(name[1:-1] if name.startswith("{") else name)
        parts.append(path[at:end] if value is None else value)
        at = end
    return "".join(parts)
""",
    "realpath": """
def _os_path_entered(base: str, name: str, links: inout[dict[str, str]]) -> str:
    here = os.path.join(base, name)
    if not os.path.islink(here):
        return here
    if here not in links:
        links[here] = here
        reached = _os_path_walked(base, ttw__native_fs_readlink(here), links)
        links[here] = reached
    return links[here]


def _os_path_walked(base: str, rest: str, links: inout[dict[str, str]]) -> str:
    at = "/" if rest.startswith("/") else base
    for name in rest.split("/"):
        if name == "..":
            at = os.path.dirname(at)
        elif name != "" and name != ".":
            at = _os_path_entered(at, name, links)
    return at


def _os_path_realpath(filename: str) -> str:
    if "\\x00" in filename:
        ttw__native_fs_stat(filename, False)
    links: dict[str, str] = {}
    if filename.startswith("/"):
        return _os_path_walked("/", filename, links)
    return _os_path_walked(ttw__native_fs_getcwd(), filename, links)
""",
    "expanduser": """
def _os_path_expanduser(path: str) -> str:
    if path.startswith("~"):
        return ttw__native_fs_expanduser(path)
    return path
""",
    "stat": """
def _os_seconds(whole: int, nanos: int) -> float:
    return whole + 1e-9 * nanos


class _os_stat_result:
    def __init__(self, path: str, follow: bool) -> None:
        ttw__native_fs_stat(path, follow)
        self.st_mode: int = ttw__native_fs_stat_part(0)
        self.st_ino: int = ttw__native_fs_stat_part(1)
        self.st_dev: int = ttw__native_fs_stat_part(2)
        self.st_nlink: int = ttw__native_fs_stat_part(3)
        self.st_uid: int = ttw__native_fs_stat_part(4)
        self.st_gid: int = ttw__native_fs_stat_part(5)
        self.st_size: int = ttw__native_fs_stat_part(6)
        self.st_atime: float = _os_seconds(ttw__native_fs_stat_part(7), ttw__native_fs_stat_part(8))
        self.st_mtime: float = _os_seconds(ttw__native_fs_stat_part(9), ttw__native_fs_stat_part(10))
        self.st_ctime: float = _os_seconds(ttw__native_fs_stat_part(11), ttw__native_fs_stat_part(12))
        self.st_atime_ns: int = ttw__native_fs_stat_part(7) * 1000000000 + ttw__native_fs_stat_part(8)
        self.st_mtime_ns: int = ttw__native_fs_stat_part(9) * 1000000000 + ttw__native_fs_stat_part(10)
        self.st_ctime_ns: int = ttw__native_fs_stat_part(11) * 1000000000 + ttw__native_fs_stat_part(12)
"""
    + (KEPT_BIRTH if hasattr(os.stat_result, BIRTH) else NO_BIRTH)
    + """

def _os_stat(path: str, *, follow_symlinks: bool = True) -> _os_stat_result:
    return _os_stat_result(path, follow_symlinks or "\\x00" in path)


def _os_lstat(path: str) -> _os_stat_result:
    return _os_stat_result(path, False)
""",
    SCANDIR: """
class _os_DirEntry:
    def __init__(self, name: str, path: str, kind: int) -> None:
        self.name: str = name
        self.path: str = path
        self.ttw__kind: int = kind

    def ttw__asked(self, follow: bool) -> int:
        if self.ttw__kind == 0 or (follow and self.ttw__kind == 3):
            return ttw__native_fs_kind(self.path, follow)
        return self.ttw__kind

    def __repr__(self) -> str:
        return f"<DirEntry {self.name!r}>"

    def is_dir(self, *, follow_symlinks: bool = True) -> bool:
        return self.ttw__asked(follow_symlinks) == 2

    def is_file(self, *, follow_symlinks: bool = True) -> bool:
        return self.ttw__asked(follow_symlinks) == 1

    def is_symlink(self) -> bool:
        return self.ttw__asked(False) == 3

    def stat(self, *, follow_symlinks: bool = True) -> _os_stat_result:
        return _os_stat_result(self.path, follow_symlinks)


def _os_scandir(path: str = ".") -> list[_os_DirEntry]:
    count = ttw__native_fs_scan(path)
    out: list[_os_DirEntry] = []
    try:
        for i in range(count):
            name = ttw__native_fs_scan_name(i)
            out.append(_os_DirEntry(name, os.path.join(path, name), ttw__native_fs_scan_kind(i)))
    finally:
        ttw__native_fs_scan_free()
    return out
""",
    "names": """
def _os_names(base: str) -> tuple[list[str], list[str], bool]:
    dirs: list[str] = []
    files: list[str] = []
    if "\\x00" in base:
        ttw__native_fs_scan(base)
    try:
        names = os.listdir(base)
    except OSError:
        return dirs, files, False
    for name in names:
        if os.path.isdir(os.path.join(base, name)):
            dirs.append(name)
        else:
            files.append(name)
    return dirs, files, True


def _os_below(base: str, dirs: list[str], followlinks: bool) -> list[str]:
    out: list[str] = []
    for name in reversed(dirs):
        path = os.path.join(base, name)
        if followlinks or not os.path.islink(path):
            out.append(path)
    return out
""",
    WALK: """
def _os_walk(
    top: str, topdown: bool = True, followlinks: bool = False
) -> Iterator[tuple[str, list[str], list[str]]]:
    stack: list[str] = [top]
    read: list[bool] = [False]
    held: list[tuple[str, list[str], list[str]]] = []
    while len(stack) > 0:
        base = stack.pop()
        if read.pop():
            yield held.pop()
            continue
        dirs, files, listed = _os_names(base)
        if not listed:
            continue
        below = _os_below(base, dirs, followlinks)
        if topdown:
            yield (base, dirs, files)
        else:
            stack.append(base)
            read.append(True)
            held.append((base, dirs, files))
        for path in below:
            stack.append(path)
            read.append(False)
""",
    PRUNED: """
def _os_no_names() -> list[str]:
    return []


class _os_Walk:
    def __init__(self, top: str, topdown: bool = True, followlinks: bool = False) -> None:
        self.base: str = ""
        self.links: bool = followlinks
        self.stack: list[str] = [top]
        self.dirs: list[str] = []
        self.files: list[str] = []

    def advance(self: inout[Self], kept: list[str]) -> bool:
        for path in _os_below(self.base, kept, self.links):
            self.stack.append(path)
        while len(self.stack) > 0:
            self.base = self.stack.pop()
            dirs, files, listed = _os_names(self.base)
            if listed:
                self.dirs = dirs
                self.files = files
                return True
        return False

    def root(self) -> str:
        return self.base

    def folders(self) -> list[str]:
        return self.dirs[:]

    def others(self) -> list[str]:
        return self.files[:]
""",
    EXEC: """
def _os_words(args: list[str] | tuple[str, ...], subject: str) -> list[str]:
    words = list(args) if isinstance(args, tuple) else args.copy()
    if len(words) == 0:
        raise ValueError(subject + " must not be empty")
    if words[0] == "":
        raise ValueError(subject + " first element cannot be empty")
    return words


def _os_pairs(env: dict[str, str]) -> list[str]:
    pairs: list[str] = []
    for key, value in env.items():
        if key == "" or "=" in key[1:]:
            raise ValueError("illegal environment variable name")
        pairs.append(key + "=" + value)
    return pairs


def _os_packed(items: list[str]) -> str:
    for item in items:
        if "\\x00" in item:
            raise ValueError("embedded null byte")
    return "\\x00".join(items)


def _os_replaced(file: str, words: list[str], pairs: list[str], flags: int) -> NoReturn:
    ttw__native_fs_proc_replace(file, _os_packed(words), _os_packed(pairs), flags)


def _os_execv(path: str, argv: list[str] | tuple[str, ...]) -> NoReturn:
    _os_replaced(path, _os_words(argv, "execv() arg 2"), [], 0)


def _os_execvp(file: str, args: list[str] | tuple[str, ...]) -> NoReturn:
    _os_replaced(file, _os_words(args, "execv() arg 2"), [], 512)


def _os_execve(path: str, argv: list[str] | tuple[str, ...], env: dict[str, str]) -> NoReturn:
    _os_replaced(path, _os_words(argv, "execve: argv"), _os_pairs(env), 1)


def _os_execvpe(file: str, args: list[str] | tuple[str, ...], env: dict[str, str]) -> NoReturn:
    _os_replaced(file, _os_words(args, "execve: argv"), _os_pairs(env), 513)
""",
    TERMINAL: """
class _os_terminal_size(NamedTuple):
    columns: int
    lines: int


def _os_get_terminal_size(fd: int = 1) -> _os_terminal_size:
    size = ttw__native_fs_terminal(fd)
    return _os_terminal_size(size // 65536, size % 65536)
""",
}
IMPORTS = {
    f"from pathlib import Path as {PREFIX}{PATH_LIKE}\n": {PATH_LIKE},
    "from collections.abc import Iterator\n": {WALK},
    "from typing import Self\n": {PRUNED},
    "from typing import NoReturn\n": {EXEC},
    "from typing import NamedTuple\n": {TERMINAL},
    "from typethon import inout\n": {"realpath", PRUNED},
}
TOPDOWN = "`topdown` is written out as `True` or `False` where the loop reads the list of folders"
TOPDOWN_ADVICE = "CPython prunes with that list only when `topdown` is true, so write one loop for each"
REBOUND_ADVICE = "write `{0}[:] = ...` to prune the walk, or give the new list a name of its own"


def iterating(e: ast.expr) -> str | None:
    func = e.func if isinstance(e, ast.Call) else None
    if isinstance(func, ast.Attribute) and reads_module(func.value, MODULE) and func.attr in LOOPED:
        return func.attr
    return None


def uses_of(body: list[ast.stmt], name: str, kind: type[ast.expr_context]) -> list[ast.Name]:
    return [n for n in names_of(body, name) if isinstance(n.ctx, kind)]


def three_names(target: ast.expr) -> list[str]:
    items = target.elts if isinstance(target, ast.Tuple | ast.List) else []
    names = plain_names(items)
    return names if len(names) == len(items) == 3 else []


def option(call: ast.Call, name: str, position: int) -> ast.expr | None:
    if len(call.args) > position:
        return call.args[position]
    return next((kw.value for kw in call.keywords if kw.arg == name), None)


def changes_environment(nodes: list[ast.AST]) -> bool:
    given = [n for n in nodes if isinstance(n, ast.Assign | ast.AnnAssign) and n.value is not None]
    held = {last_name(t) for n in given if last_name(n.value) == ENVIRON for t in assigned_targets(n)}
    return any(changed_place(n) in {ENVIRON, *held} for n in nodes)


def changed_place(node: ast.AST) -> str | None:
    if isinstance(node, ast.Subscript) and not isinstance(node.ctx, ast.Load):
        return last_name(node.value)
    if isinstance(node, ast.Attribute) and node.attr in CHANGING_METHODS:
        return last_name(node.value)
    return last_name(node.target) if isinstance(node, ast.AugAssign) else None


class OsForms(Transformer):
    def __init__(self, errors: Diagnostics, executable: bool) -> None:
        self.errors = errors
        self.executable = executable
        self.used: set[str] = set()
        self.looked_up: list[ast.expr] = []
        self.walks = 0

    def visit_Module(self, node: ast.Module) -> ast.Module:
        if self.executable:
            lower_writes(node, self.errors)
        self.generic_visit(node)
        return node

    def use(self, part: str) -> None:
        self.used |= {part, *NEEDS.get(part, ())}

    def without_onerror(self, call: ast.Call) -> None:
        given = option(call, "onerror", 2)
        if given is not None and not is_none(given):
            self.errors.unsupported(
                given,
                "`onerror` of `os.walk` is not supported",
                "leave it out, as `os.walk` then skips a folder it cannot read, or call `os.listdir` in a `try`",
            )
        if len(call.args) > 2:
            call.keywords += [placed(ast.keyword("followlinks", e), e) for e in call.args[3:4]]
            call.args = call.args[:2]
        call.keywords = [kw for kw in call.keywords if kw.arg != "onerror"]

    def renamed(self, call: ast.expr, name: str, part: str) -> ast.expr:
        assert isinstance(call, ast.Call)
        if part != SCANDIR:
            self.without_onerror(call)
        self.use(part)
        call.func = loaded(f"{PREFIX}{name}", call.func)
        self.generic_visit(call)
        return call

    def read(self, e: ast.expr) -> ast.expr:
        name = iterating(e)
        return e if name is None else self.renamed(e, name, name)

    def read_items(self, node: ast.For | ast.comprehension) -> None:
        node.iter = self.environment(self.read(node.iter))
        self.generic_visit(node)

    def visit_For(self, node: ast.For) -> ast.For | list[ast.stmt]:
        if iterating(node.iter) == WALK and self.prunes(node):
            return self.pruned(node)
        self.read_items(node)
        return node

    def prunes(self, node: ast.For) -> bool:
        names = three_names(node.target)
        if not names:
            advice = "write `for root, dirs, files in os.walk(...)`"
            self.errors.unsupported(node.target, "a loop over `os.walk` names the three parts of each item", advice)
            return False
        assert isinstance(node.iter, ast.Call)
        topdown = option(node.iter, "topdown", 1)
        if not uses_of(node.body, names[1], ast.Load) or (topdown is not None and is_constant(topdown, False)):
            return False
        if topdown is not None and not is_constant(topdown, True):
            self.errors.unsupported(topdown, TOPDOWN, TOPDOWN_ADVICE)
        for stored in uses_of(node.body, names[1], ast.Store):
            message = f"`{names[1]}` is given another list, which does not change what `os.walk` visits"
            self.errors.unsupported(stored, message, REBOUND_ADVICE.format(names[1]))
        return True

    def pruned(self, node: ast.For) -> list[ast.stmt]:
        root, dirs, files = three_names(node.target)
        self.walks += 1
        walk = f"$walk{self.walks}"
        at = node.target
        parts = ((root, "root"), (dirs, "folders"), (files, "others"))
        given: list[ast.stmt] = [
            assigning(name, called_method(loaded(walk, at), method, [], at), at) for name, method in parts
        ]
        made = self.renamed(node.iter, PRUNED, PRUNED)
        more = called_method(loaded(walk, at), "advance", [loaded(dirs, at)], at)
        body = [*given, *replaced_in(node.body, self)]
        return [
            assigning(walk, made, node.iter),
            assigning(dirs, called(NO_NAMES, [], at), at),
            placed(ast.While(more, body, replaced_in(node.orelse, self)), node),
        ]

    def visit_comprehension(self, node: ast.comprehension) -> ast.comprehension:
        self.read_items(node)
        return node

    def visit_With(self, node: ast.With) -> ast.With | list[ast.stmt]:
        item = node.items[0]
        if len(node.items) != 1 or iterating(item.context_expr) != SCANDIR:
            self.generic_visit(node)
            return node
        name = item.optional_vars
        if not isinstance(name, ast.Name) or len(uses_of(node.body, name.id, ast.Load)) != 1:
            self.errors.unsupported(
                item.context_expr,
                "`os.scandir` gives its entries once, so its `with` names them and reads the name once",
                "write `for entry in os.scandir(path):`, or keep `entries = list(os.scandir(path))`",
            )
            return node
        return [assigning(name.id, self.read(item.context_expr), node), *replaced_in(node.body, self)]

    def environment(self, e: ast.expr) -> ast.expr:
        if not reads_member(e, MODULE, ENVIRON):
            return e
        self.use(ENVIRON)
        return called(f"{PREFIX}{ENVIRON}", [], e)

    def visit_Dict(self, node: ast.Dict) -> ast.Dict:
        node.values = [self.environment(v) if k is None else v for k, v in zip(node.keys, node.values, strict=True)]
        self.generic_visit(node)
        return node

    def with_names(self, copy: ast.expr, node: ast.Call) -> ast.expr:
        if not node.keywords:
            return copy
        return self.visit(entries_given([copy], node))

    def visit_arguments(self, node: ast.arguments) -> ast.arguments:
        self.generic_visit(node)
        node.defaults = [self.once(e) for e in node.defaults]
        node.kw_defaults = [None if e is None else self.once(e) for e in node.kw_defaults]
        return node

    def once(self, e: ast.expr) -> ast.expr:
        if called_name(e) != f"{PREFIX}{ENVIRON}":
            return e
        self.use(AT_START)
        return loaded(f"{PREFIX}{AT_START}", e)

    def read_environment(self, node: ast.Call) -> ast.expr | None:
        func = node.func
        if isinstance(func, ast.Attribute) and func.attr == "copy" and reads_member(func.value, MODULE, ENVIRON):
            return self.environment(func.value)
        if named(func, ("dict",)) and len(node.args) == 1 and reads_member(node.args[0], MODULE, ENVIRON):
            return self.with_names(self.environment(node.args[0]), node)
        if isinstance(func, ast.Attribute) and func.attr == "update":
            node.args = [self.environment(arg) for arg in node.args]
        if isinstance(func, ast.Attribute) and func.attr in READERS:
            func.value = self.environment(func.value)
        if called_name(node) in COPIED and node.args:
            node.args[0] = self.environment(node.args[0])
        for kw in node.keywords:
            kw.value = self.environment(kw.value) if kw.arg == "env" else kw.value
        return None

    def spread_size(self, node: ast.Call) -> None:
        pair = node.args[0] if len(node.args) == 1 else None
        if isinstance(pair, ast.Tuple) and len(pair.elts) == 2:
            node.args = pair.elts
            return
        message = "`os.terminal_size` is given its two numbers written out"
        self.errors.unsupported(node, message, "write `os.terminal_size((columns, lines))`")

    def arrange(self, node: ast.Call) -> None:
        if reads_member(node.func, MODULE, "fdopen"):
            node.func = loaded("open", node.func)
        if reads_member(node.func, MODULE, SIZE):
            self.spread_size(node)
        if any(reads_member(node.func, MODULE, name) for name in WITH_ENVIRONMENT):
            node.args = [self.environment(arg) for arg in node.args]

    def visit_Call(self, node: ast.Call) -> ast.expr:
        self.arrange(node)
        copied = self.read_environment(node)
        if copied is not None:
            return copied
        reader = called_name(node)
        kind = iterating(node.args[0]) if reader in CONSUMERS and node.args else None
        if kind is not None:
            node.args[0] = self.read(node.args[0])
        self.generic_visit(node)
        return node.args[0] if kind == SCANDIR and reader == "list" and len(node.args) == 1 else node

    def visit_Subscript(self, node: ast.Subscript) -> ast.expr:
        if any(reads_member(node.value, MODULE, name) for name in ("DirEntry", PATH_LIKE)):
            if not named(node.slice, ("str",)):
                self.errors.unsupported(node, "typethon reads a path as a text", "write `str` between the brackets")
            return self.visit(node.value)
        self.looked_up.append(node.value)
        self.generic_visit(node)
        return node

    def visit_Compare(self, node: ast.Compare) -> ast.Compare:
        self.looked_up += node.comparators
        self.generic_visit(node)
        return node

    def kept(self, node: ast.Attribute) -> None:
        copied = Fix(ENVIRON_ADVICE, Applicability.UNSAFE, (replaced(node, f"dict({source_text(node)})"),))
        fix = help_only(ENVIRON_ADVICE) if changes_environment(self.errors.written_nodes()) else copied
        with self.errors.within():
            message = "`os.environ` is not a value a name can hold in typethon"
            raise error_at(node, Code.UNSUPPORTED_SYNTAX, message, fix)

    def visit_Attribute(self, node: ast.Attribute) -> ast.expr:
        if reads_member(node, MODULE, ENVIRON) and not any(node is e for e in self.looked_up):
            self.kept(node)
            return node
        if node.attr == "get":
            self.looked_up.append(node.value)
        elif reads_member(node.value, MODULE, ENVIRON):
            self.errors.unsupported(node, *(ENVIRON_WRITES if self.executable else ENVIRON_READ_ONLY))
            return node
        if node.attr in PATH_FUNCTIONS and reads_member(node.value, MODULE, PATH):
            self.use(node.attr)
            return loaded(f"{PREFIX}{PATH}_{node.attr}", node)
        if not reads_module(node.value, MODULE) or node.attr not in MEMBERS:
            self.generic_visit(node)
            return node
        if node.attr in LOOPED:
            self.errors.unsupported(
                node,
                f"`os.{node.attr}` is called where its items are read: in a `for`, a comprehension, `sorted` or `list`",
                f"write `for ... in os.{node.attr}(path):` where the items are used",
            )
            return node
        self.use(NAMED[node.attr])
        return loaded(f"{PREFIX}{node.attr}", node)


def read_posixpath(tree: ast.Module) -> None:
    for stmt in tree.body:
        if loads_from(stmt, (POSIX,)):
            stmt.module = f"{MODULE}.{PATH}"
        for alias in stmt.names if isinstance(stmt, ast.Import) else []:
            if alias.name == POSIX:
                alias.name, alias.asname = f"{MODULE}.{PATH}", local_name(alias)


def import_whole(tree: ast.Module) -> None:
    for alias in (a for s in tree.body if isinstance(s, ast.Import) for a in s.names):
        if alias.name == f"{MODULE}.{PATH}" and alias.asname is None:
            alias.name = MODULE


def lower_os(tree: ast.Module, errors: Diagnostics, executable: bool) -> None:
    forms = OsForms(errors, executable)
    if imports_module(tree, "pathlib") and not attributes_in(tree).isdisjoint(STATS):
        forms.use("stat")
    import_whole(tree)
    rewrites_module(tree, MODULE, IMPORTED, forms, errors)
    if not forms.used:
        return
    errors.shown |= SHOWN
    used = {need for part in forms.used for need in (part, *NEEDS.get(part, ()))}
    source = "".join(text for part, text in PARTS.items() if part in used)
    needed = "".join(line for line, parts in IMPORTS.items() if not used.isdisjoint(parts))
    at = after_imports(tree.body)
    tree.body[at:at] = built(needed + source, anchor_of(tree.body))
