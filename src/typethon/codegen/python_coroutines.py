from dataclasses import dataclass

from typethon.codegen.c_names import c_function, ctype, mangle
from typethon.codegen.coroutines import TAKEN
from typethon.codegen.intrinsics import c_string
from typethon.codegen.python_iterators import Kept, handed
from typethon.middle.program import Func, Program
from typethon.middle.types import NONE, AsyncIterT, CoroT


def turned(prog: Program) -> list[str]:
    return [name for name, f in prog.funcs.items() if f.coroutine or isinstance(f.ret, AsyncIterT)]


def host_uses(taken: str, given: str) -> list[str]:
    return [
        f"static bool tt_host_take(void) {{ return {taken or 'true'}; }}",
        f"static void tt_host_give(void) {{ {given} }}",
    ]


@dataclass(frozen=True)
class Driven:
    func: Func
    given: list[Kept]
    lead: tuple[str, ...]

    @property
    def name(self) -> str:
        return c_function(self.func.name)

    @property
    def kept(self) -> list[Kept]:
        return [k for k in self.given if k.held or k.ref]

    def result(self) -> str:
        made, m = self.func.ret, self.name
        assert isinstance(made, CoroT)
        owner = f"tt_py_await_{m} *w = h->owner; " if any(k.watched for k in self.kept) else ""
        unread = "".join(k.unread(self.func.name) for k in self.kept if k.watched)
        value = "PyObject *made = Py_NewRef(Py_None);"
        if made.result != NONE:
            value = (
                f"PyObject *made; {handed(made.result, f'(({ctype(made.result)} *)h->result)')} "
                f"*(int32_t *)h->frame = {TAKEN};"
            )
        return f"static PyObject *tt_py_awaited_{m}(tt_handle *h) {{ {owner}{value} {unread}return made; }}"

    def declared(self) -> str:
        m, fields = self.name, " ".join(["PyObject *around;"] * bool(self.lead) + [k.declared() for k in self.kept])
        freed = " ".join([k.released() for k in self.kept] + ["tt_py_let_go(w->around);"] * bool(self.lead))
        return "\n".join(
            [
                f"typedef struct {{ int32_t given; {fields} }} tt_py_await_{m};",
                f"static void tt_py_done_{m}(void *p) {{ tt_py_await_{m} *w = p; {freed} tt_free(w); }}",
                self.result(),
                "",
            ]
        )

    def begun(self, returned: str) -> list[str]:
        m, made = self.name, self.func.ret
        assert isinstance(made, CoroT)
        shown = c_string(self.func.name.rpartition(".")[2])[0], c_string(self.func.name)[0]
        return [
            f"tt_py_await_{m} *w = tt_alloc(sizeof *w);",
            f"w->given = {len(self.kept)};",
            *(["w->around = Py_NewRef(self);"] if self.lead else []),
            *(k.stored() for k in self.kept),
            f"tt_handle *h = tt_new_{mangle(made)}({m}({', '.join([*self.lead, *(k.passed() for k in self.given)])}));",
            f"h->owner = w; h->leave = tt_py_done_{m};",
            f"PyObject *made = tt_host_made(h, tt_py_awaited_{m}, {', '.join(shown)});",
            *(f"tt_py_rested({k.place});" for k in self.given if k.held),
            *(f"tt_py_loosen(w->w{k.number}, tt_py_rested);" for k in self.given if k.watched),
            returned,
            "return made;",
        ]
