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
    return [*found, *handed_on(given.prog, file, numbers)]


def handed_on(prog: Program, file: ModuleFile, numbers: dict[str, int]) -> list[str]:
    found: list[str] = []
    for local, name in file.exports if file.listed else ():
        home = prog.bundle.home(name, prog.held_by_python[name]) if name in prog.held_by_python else file.name
        if home != file.name and prog.bundle.files[home].listed:
            given, taker = prog.renames.get(name, name), numbers[file.name]
            ends = f'&tt_py_files[{numbers[home]}], "{given}", &tt_py_files[{taker}], "{local}"'
            found.append(f"tt_py_handed_on({ends})")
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


def objects_shown(given: Given) -> dict[str, str]:
    prog = given.prog
    return {
        **{name: f"tt_py_exceptions[{k}]" for k, name in enumerate(prog.exceptions)},
        **{name: f"tt_py_record_{mangle(record)}" for name, (record, _) in prog.records.items()},
        **{t.name: f"(PyObject *)tt_py_type_{mangle(t)}" for t in given.crossing.classes},
        **{name: f"tt_py_constants[{k}]" for k, name in enumerate(prog.constants)},
        **{f.name: f"tt_py_functions[{k}]" for k, f in enumerate(given.funcs)},
    }


def names_shown(given: Given, shelf: BundleShelf, objects: dict[str, str]) -> dict[tuple[str, str], str]:
    written = given.prog.renames
    homes = {(shelf.written_in(name), written.get(name, name)): name for name in objects}
    own = {(home, local): name for (home, local), name in homes.items() if home in shelf.files and "." not in local}
    return own | {(f.name, local): name for f in shelf.files.values() for local, name in f.exports if name in objects}


def functions_made(given: Given, shelf: BundleShelf) -> tuple[list[str], str]:
    funcs = given.funcs
    if not funcs:
        return [], ""
    homes = ", ".join(f'{{{shelf.module(shelf.home(f.name))}, "{shelf.written_in(f.name)}"}}' for f in funcs)
    lines = [
        f"static PyObject *tt_py_functions[{len(funcs)}];",
        "static PyMethodDef tt_py_function_rows[] = {",
        *map(method_row, funcs),
        "};",
    ]
    made = f"(const tt_py_written_in[]){{{homes}}}, tt_py_functions, {len(funcs)}"
    return lines, f" || !tt_py_functions_made(tt_py_function_rows, {made})"


def loaded_first(given: Given) -> list[str]:
    first = [part_run(given, name) for name, start in given.prog.bundle.starts.items() if start == LOADED]
    return [f"if (!({' && '.join(first)})) {{ Py_DECREF(m); return tt_py_raise(); }}"] if first else []


def bundle_init(given: Given) -> list[str]:
    prog, shelf = given.prog, BundleShelf(given.prog, given.name)
    files = list(prog.bundle.files.values())
    numbers = {file.name: k for k, file in enumerate(files)}
    functions, making = functions_made(given, shelf)
    objects = objects_shown(given)
    names = names_shown(given, shelf, objects).items()
    shown = [f'tt_py_show({shelf.module(at)}, "{local}", {objects[name]})' for (at, local), name in names]
    lines = [header(BUNDLE), f"static tt_py_file tt_py_files[{len(files)}];", *functions]
    lines += [f"static PyObject *tt_py_constants[{len(prog.constants)}];"] if prog.constants else []
    for k, file in enumerate(files):
        if file.listed:
            lines += module_table(file.name, [], file.doc, f"_{k}")
        lines.append(file_run(given, file, k, numbers))
    row = '{"module", tt_py_module, METH_O, NULL},'
    return [
        *lines,
        f"static tt_py_file tt_py_files[{len(files)}] = {{",
        *(file_row(prog, file, k, numbers) for k, file in enumerate(files)),
        "};",
        "static PyObject *tt_py_open(PyObject *self, PyObject *name) {",
        f"return tt_py_module_of(tt_py_files, {len(files)}, name); }}",
        *module_table(given.name, [row.replace("tt_py_module", "tt_py_open")], None),
        *first_steps(given.name, prog, given.crossing),
        f"if (!m || !tt_py_modules_made(tt_py_files, {len(files)}) || "
        f"{things_made(prog, given.crossing, given.funcs, shelf)}"
        f"{making}{given.shells(shelf)}{''.join(f' || !{call}' for call in shown)}) {{ Py_XDECREF(m); return NULL; }}",
        *loaded_first(given),
        "return made = Py_NewRef(m); }",
    ]


bundle_source = partial(extension_source, opened=bundle_init)
