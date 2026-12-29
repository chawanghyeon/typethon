from collections.abc import Mapping
from pathlib import Path

from typethon.codegen.error_codes import exception_code
from typethon.codegen.intrinsics import c_string
from typethon.diagnostics.errors import FileTop, Span, top_of
from typethon.diagnostics.load_order import SCRIPT
from typethon.middle.function_names import INIT, LOCALS, MODULE, WRITTEN_AS, shown_name
from typethon.middle.program import Program

Site = tuple[int | None, str, int]


def trace_path(top: FileTop) -> str:
    if not top.path:
        return "<string>"
    path = Path(top.path)
    if path.is_relative_to(Path.cwd()):
        return path.relative_to(Path.cwd()).as_posix()
    inside = top.module.count(".") + 1 + (path.name == "__init__.py")
    return "/".join(path.parts[-inside:])


def trace_name(prog: Program, name: str) -> str:
    if name.startswith(INIT):
        return MODULE
    func = prog.funcs.get(name)
    written = prog.renames.get(name, name)
    last = written.rpartition(LOCALS)[2] or written
    if func is not None and WRITTEN_AS in vars(func.node):
        return vars(func.node)[WRITTEN_AS]
    if func is not None and func.owner is not None and LOCALS not in name:
        last = last.rpartition(".")[2]
    return shown_name(last)


def trace_class(prog: Program, homes: Mapping[str, str], name: str) -> str:
    home = top_of(prog.files, vars(prog.bundle.nodes[name]).get("file")).module if name in prog.bundle.nodes else ""
    shown, home = prog.class_names.get(name, name), homes.get(name, home)
    return prog.sources.get(name) or (f"{home}.{shown}" if home not in ("", SCRIPT) else shown)


def class_function(prog: Program, homes: Mapping[str, str]) -> str:
    named = {name: trace_class(prog, homes, name) for name in prog.exceptions.every()}
    apart = [(n, text) for n, text in named.items() if text != prog.class_names.get(n, n)]
    cases = " ".join(f"if (error == {exception_code(prog, n)}) return {quoted(text)};" for n, text in apart)
    return f"static const char *tt_trace_class(tt_error error) {{ {cases} return tt_exception_class_name(error); }}"


def quoted(text: str) -> str:
    return c_string(text)[0]


class Sites:
    def __init__(self) -> None:
        self.numbers: dict[Site, int] = {}

    def passed(self, function: str, span: Span) -> str:
        if span.line < 1:
            return ""
        number = self.numbers.setdefault((span.file, function, span.line), len(self.numbers))
        return f"tt_passed({number}); "

    def definitions(self, prog: Program, homes: Mapping[str, str]) -> list[str]:
        return [class_function(prog, homes), self.definition(prog)]

    def definition(self, prog: Program) -> str:
        files = {file: trace_path(top_of(prog.files, file)) for file, _, _ in self.numbers}
        rows = [f"{{{quoted(files[f])}, {quoted(trace_name(prog, n))}, {line}}}" for f, n, line in self.numbers]
        table = f"static const tt_site sites[] = {{{', '.join(rows)}}}; return sites[at];"
        return f"static tt_site tt_site_at(int32_t at) {{ {table if rows else '(void)at; return (tt_site){0};'} }}"
