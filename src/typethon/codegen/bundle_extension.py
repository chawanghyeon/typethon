from functools import partial

from typethon.codegen.c_names import c_function, mangle
from typethon.codegen.extension import Given, extension_source, first_steps, module_table, things_made
from typethon.codegen.headers import BUNDLE, CProgram, header
from typethon.codegen.python_calls import method_row
from typethon.codegen.shelves import BundleShelf
from typethon.middle.bundle import LOADED, ModuleFile
from typethon.middle.program import Program

LOADER = """#include <Python.h>
PyMODINIT_FUNC PyInit_LEAF(void) {
    PyObject *bundle = PyImport_ImportModule("BUNDLE");
    PyObject *made = bundle ? PyObject_CallMethod(bundle, "module", "s", "NAME") : NULL;
    Py_XDECREF(bundle);
    return made;
}
"""


def loader_source(bundle: str, name: str) -> CProgram:
    leaf = name.rpartition(".")[2]
    return CProgram(LOADER.replace("LEAF", leaf).replace("BUNDLE", bundle).replace("NAME", name), ())


def part_run(given: Given, start: str) -> str:
    take, _ = given.uses.around([start])
    uses = take.removeprefix("tt_py_take") or "(NULL, 0)"
    return f"tt_py_run_part({c_function(start)}, {uses[1:]}"


def steps(given: Given, file: ModuleFile, numbers: dict[str, int]) -> list[str]:
    if file.left:
        return [f'tt_py_run_package("{file.name}")']
    starts = {start: name for name, start in given.prog.bundle.starts.items()}
    found: list[str] = []
    for segment in range(len(file.imports) + 1):
        if (file.name, segment) in starts:
            found.append(part_run(given, starts[file.name, segment]))
        if segment < len(file.imports):
            found.append(f"tt_py_run_file(tt_py_files, &tt_py_files[{numbers[file.imports[segment][1]]}])")
    return found


def file_run(given: Given, file: ModuleFile, k: int, numbers: dict[str, int]) -> str:
    return f"static bool tt_py_run_{k}(void) {{ return {' && '.join(steps(given, file, numbers)) or 'true'}; }}"


def file_row(prog: Program, file: ModuleFile, k: int, numbers: dict[str, int]) -> str:
    shown = prog.bundle.loaded_with(file.name)
    reached = prog.bundle.reached(shown)
    listed = ", ".join(str(numbers[name]) for name in reached)
    made_from = f"&tt_py_module_{k}" if file.listed else "NULL"
    return (
        f'{{.name = "{file.name}", .run = tt_py_run_{k}, .made_from = {made_from}, '
        f".reached = (const int[]){{{listed}}}, .count = {len(reached)}, .shown = {len(shown)}, "
        f".package = {str(file.left).lower()}}},"
    )


def shown_object(given: Given, name: str) -> str | None:
    prog = given.prog
    if name in prog.exceptions:
        return f"tt_py_exceptions[{list(prog.exceptions).index(name)}]"
    if name in prog.records:
        return f"tt_py_record_{mangle(prog.records[name][0])}"
    return next((f"(PyObject *)tt_py_type_{mangle(t)}" for t in given.crossing.classes if t.name == name), None)


def shown_as(given: Given, shelf: BundleShelf, file: ModuleFile, local: str, name: str) -> str:
    prog, here = given.prog, shelf.module(file.name)
    made = shown_object(given, name)
    if made is not None:
        return f'tt_py_show({here}, "{local}", {made})'
    holder = shelf.holder(name)
    known = name in prog.constants or name in [f.name for f in given.funcs]
    if not known or (holder == file.name and local == prog.renames.get(name, name)):
        return ""
    return f'tt_py_show_from({here}, "{local}", {shelf.module(holder)}, "{name}")'


def loaded_first(given: Given) -> list[str]:
    first = [part_run(given, name) for name, start in given.prog.bundle.starts.items() if start == LOADED]
    return [f"if (!({' && '.join(first)})) {{ Py_DECREF(m); return tt_py_raise(); }}"] if first else []


def bundle_init(given: Given) -> list[str]:
    prog, shelf = given.prog, BundleShelf(given.prog, given.name)
    files = list(prog.bundle.files.values())
    numbers = {file.name: k for k, file in enumerate(files)}
    shown = [shown_as(given, shelf, file, local, name) for file in prog.bundle.listed for local, name in file.exports]
    lines = [header(BUNDLE), f"static tt_py_file tt_py_files[{len(files)}];"]
    for k, file in enumerate(files):
        rows = [method_row(f) for f in given.funcs if shelf.holder(f.name) == file.name]
        if file.listed:
            lines += module_table(file.name, rows, f"tt_py_methods_{k}", f"tt_py_module_{k}")
        lines.append(file_run(given, file, k, numbers))
    row = '{"module", tt_py_module, METH_O, NULL},'
    return [
        *lines,
        f"static tt_py_file tt_py_files[{len(files)}] = {{",
        *(file_row(prog, file, k, numbers) for k, file in enumerate(files)),
        "};",
        "static PyObject *tt_py_open(PyObject *self, PyObject *name) {",
        f"return tt_py_module_of(tt_py_files, {len(files)}, name); }}",
        *module_table(given.name, [row.replace("tt_py_module", "tt_py_open")]),
        *first_steps(given.name, prog, given.crossing),
        f"if (!m || !tt_py_modules_made(tt_py_files, {len(files)}) || "
        f"{things_made(prog, given.crossing, given.funcs, shelf)}"
        f"{''.join(f' || !{call}' for call in shown if call)}) {{ Py_XDECREF(m); return NULL; }}",
        *loaded_first(given),
        "return made = Py_NewRef(m); }",
    ]


bundle_source = partial(extension_source, opened=bundle_init)
