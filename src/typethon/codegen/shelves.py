from dataclasses import dataclass
from functools import cached_property
from typing import TypeVar

from typethon.codegen.c_names import mangle
from typethon.codegen.exports import Crossing, exported_names
from typethon.middle.bundle import ModuleFile
from typethon.middle.program import Func, Program

T = TypeVar("T")


@dataclass
class Shelf:
    prog: Program
    name: str

    def at(self, name: str) -> str:
        return "m"

    def home(self, name: str) -> str:
        return self.name

    def shows(self, name: str) -> bool:
        return bool(exported_names(self.prog, [name]))

    def constant_names(self, names: list[str]) -> list[str]:
        return names

    def constant_slots(self, n: int) -> tuple[str, str]:
        return "NULL", "NULL"

    def module(self, name: str) -> str:
        return "m"

    def functions(self, funcs: list[Func]) -> dict[str, str]:
        return {f.name: f'PyDict_GetItemString(PyModule_GetDict(m), "{f.name}")' for f in funcs}

    def objects(self, crossing: Crossing, funcs: list[Func]) -> dict[str, str]:
        return {
            **{name: f"tt_py_exceptions[{k}]" for k, name in enumerate(self.prog.exceptions)},
            **{name: f"tt_py_record_{mangle(record)}" for name, (record, _) in self.prog.records.items()},
            **{t.name: f"(PyObject *)tt_py_type_{mangle(t)}" for t in crossing.classes},
            **self.functions(funcs),
        }

    def grouped(self, given: list[tuple[str, T]]) -> list[tuple[str, list[T]]]:
        found: dict[str, list[T]] = {}
        for name, held in given:
            found.setdefault(self.at(name), []).append(held)
        return list(found.items())


class BundleShelf(Shelf):
    @cached_property
    def files(self) -> dict[str, ModuleFile]:
        return {file.name: file for file in self.prog.bundle.listed}

    @cached_property
    def exporters(self) -> dict[str, list[str]]:
        found: dict[str, list[str]] = {}
        for file in self.files.values():
            for _, name in file.exports:
                found.setdefault(name, []).append(file.name)
        return found

    def written_in(self, name: str) -> str:
        prog = self.prog
        node = prog.classes[name].node if name in prog.classes else None
        node = prog.funcs[name].node if name in prog.funcs else node
        return prog.bundle.home(name, node)

    def home(self, name: str) -> str:
        written = self.written_in(name)
        return written if written in self.files else self.holder(name)

    def holder(self, name: str) -> str:
        exporters, written = self.exporters.get(name, [next(iter(self.files))]), self.written_in(name)
        return written if written in exporters else exporters[0]

    def module(self, name: str) -> str:
        return f"tt_py_files[{list(self.prog.bundle.files).index(name)}].module"

    def at(self, name: str) -> str:
        return self.module(self.home(name))

    def constant_names(self, names: list[str]) -> list[str]:
        return [f"constant_{k}" for k in range(len(names))]

    def functions(self, funcs: list[Func]) -> dict[str, str]:
        return {f.name: f"tt_py_functions[{k}]" for k, f in enumerate(funcs)}

    def constant_slots(self, n: int) -> tuple[str, str]:
        slots = ", ".join(f"&tt_py_constants[{k}]" for k in range(n))
        return f"(PyObject **[]){{{slots}}}", f"(const int[]){{{', '.join('0' * n)}}}"

    def shows(self, name: str) -> bool:
        return False
