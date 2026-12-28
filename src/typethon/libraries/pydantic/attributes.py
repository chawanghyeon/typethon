import ast
import zlib
from collections.abc import Iterable

from typethon.codegen.c_names import c_function, ctype, mangle, printed_name, table_name
from typethon.codegen.intrinsics import c_string
from typethon.codegen.structs import is_boxed
from typethon.codegen.vtables import boxed_as
from typethon.diagnostics.errors import UsageError
from typethon.libraries.dataclasses.values import FieldTrees, class_text
from typethon.libraries.json.crossing import Model, ModelField, crossing
from typethon.libraries.json.names import define, dropped, lent_name, refined
from typethon.libraries.json.support import known_models
from typethon.libraries.json.trees import ITEM, KEY, MADE, TREE, VALUE, text_tree
from typethon.libraries.pydantic.url_types import is_url
from typethon.middle.program import Func, Program
from typethon.middle.types import (
    FLOAT,
    INT,
    JSONV,
    NONE,
    STR,
    ClassT,
    DictT,
    DynT,
    EnumT,
    ListT,
    Mode,
    NamedT,
    OpaqueT,
    OptT,
    SetT,
    Type,
    UnionT,
    lent_empty,
    parted,
    parts_of,
)
from typethon.syntax.declarations import annotated_fields, classes_by_name, decorated_by, field_name
from typethon.syntax.names import texts_in

DAYS = ("date", "datetime")
PROPERTY = "property"


def exact_name(t: Type) -> str:
    return f"{printed_name(t)}{refined(t)}"


def lent_copy(made: str) -> str:
    return f"tt_lent_copy(&{made}, sizeof {made})"


def pointer_to(made: str, at: str) -> str:
    return f"&{made}" if made == at else lent_copy(made)


def takes_text(t: Type) -> bool:
    return t == STR and not class_text(t)


class AttributeTrees(FieldTrees):
    prefix = "tt_attributes_of"

    def __init__(self, prog: Program, target: Type) -> None:
        super().__init__(prog)
        self.models = known_models(prog, crossing(prog).models)
        self.lent: dict[str, None] = {}
        self.wanted = self.opened([target])

    def opened(self, wanted: Iterable[Type]) -> tuple[Type, ...]:
        found: dict[str, Type] = {}
        work = list(wanted)
        while work:
            t = work.pop()
            if exact_name(t) not in found:
                found[exact_name(t)] = t
                work += self.within(t)
        return tuple(found.values())

    def within(self, t: Type) -> Iterable[Type]:
        if isinstance(t, OptT):
            return [t.inner]
        if isinstance(t, UnionT):
            return t.members
        if isinstance(t, DynT):
            return [ClassT(t.name)]
        model = self.models.get(t.name) if isinstance(t, ClassT) else None
        return [model.fields[0].type] if model is not None and model.root else []

    def name(self, t: Type) -> str:
        wanted = "|".join(sorted(map(exact_name, self.wanted)))
        return f"{super().name(t)}_w{zlib.crc32(wanted.encode()):08x}"

    def part(self, t: Type, at: int | str) -> str:
        wanted, self.wanted = self.wanted, self.sought(at)
        name = self.maker(t)
        self.wanted = wanted
        return name

    def sought(self, at: int | str) -> tuple[Type, ...]:
        return self.opened(part for t in self.wanted for part in self.parts_at(t, at))

    def parts_at(self, wanted: Type, at: int | str) -> Iterable[Type]:
        if wanted == JSONV:
            return [JSONV]
        if isinstance(wanted, DictT):
            return [wanted.key if at == KEY else wanted.value]
        if isinstance(wanted, ListT | SetT):
            return [wanted.elem]
        if parted(wanted):
            return parts_of(wanted)[at : at + 1] if isinstance(at, int) else parts_of(wanted)
        return self.field_types(wanted.name, at) if isinstance(wanted, ClassT) else []

    def field_types(self, name: str, at: int | str) -> list[Type]:
        model = self.models.get(name)
        if model is None or isinstance(at, int) or at == ITEM:
            return []
        if at == KEY:
            return [STR]
        found = [f for f in model.fields if at == VALUE or at[1:] in model.accepted_keys(f)]
        return [JSONV if model.before_models or f.name in model.raw_validators else f.type for f in found]

    def body(self, t: Type) -> str:
        made = "" if JSONV in self.wanted else self.leaf(t)
        return f"(void)objects; {made} return made;" if made else super().body(t)

    def leaf(self, t: Type) -> str:
        if isinstance(t, EnumT):
            return self.enum_value(t)
        if isinstance(t, NamedT):
            return self.tupled(t)
        if isinstance(t, OpaqueT) and self.turns(t):
            return self.whole(t)
        alike = class_text(t) and any(class_text(w) == class_text(t) for w in self.wanted)
        return f"{TREE} made = {MADE[STR]};" if alike else ""

    def enum_value(self, t: EnumT) -> str:
        enum = self.prog.enums[t.name]
        taken = [w for w in self.wanted if w in (t, INT) or takes_text(w)]
        if enum.data or not (taken or enum.mixin or enum.prints_value):
            return ""
        if enum.value_type() == STR or not taken or any(w in (t, INT) for w in taken):
            return self.member(t)
        text = f"tt_str held = tt_str_from_int(tt_evalue_{printed_name(t)}(*v));"
        return f"{text} {TREE} made = tt_any_text_of(&held); tt_drop_str(&held);"

    def turns(self, t: OpaqueT) -> bool:
        if any(w == t or takes_text(w) for w in self.wanted):
            return False
        if t.rules.number:
            return any(w in (INT, FLOAT) for w in self.wanted)
        return t.name in DAYS and any(isinstance(w, OpaqueT) and w.name in DAYS for w in self.wanted)

    def json(self, t: Type) -> str:
        return self.whole(t) if isinstance(t, OpaqueT) and t.rules.json is not None else super().json(t)

    def held(self, t: Type) -> str:
        if isinstance(t, SetT):
            each = f"if (!tt_unwinding) tt_any_push(made.block, {self.part(t.elem, ITEM)}(&v->keys.data[j], objects));"
            return f"{TREE} made = tt_any_room(TT_JSON_LIST, v->used); TT_EACH_LIVE(v, j) {each}"
        if isinstance(t, DynT):
            return self.boxed(t)
        if isinstance(t, ClassT) and not self.prog.classes[t.name].typed:
            return self.object(t)
        return super().held(t)

    def keyed(self, t: DictT) -> str:
        named = isinstance(t.key, EnumT) and any(w == t.key or takes_text(w) for w in self.sought(KEY))
        return self.entries(t) if named else super().keyed(t)

    def boxed(self, t: DynT) -> str:
        numbers = self.prog.class_ranges()
        inside = [ClassT(c) for c in boxed_as(self.prog, t.name)]
        cases = " ".join(
            f"case {numbers[c.name][0]}: made = {self.maker(c)}(({ctype(c)} *)v->data, objects); break;" for c in inside
        )
        return f"{TREE} made = {{0}}; switch (((const tt_vt *)v->vt)->cls) {{ {cases} }}"

    def object(self, t: ClassT) -> str:
        if JSONV in self.wanted:
            return f"*objects = true; {self.whole(t)}"
        names = [w.name for w in self.wanted if isinstance(w, ClassT)]
        base = next((c for c in self.prog.chain(t.name) if c in names and self.base_parts(t.name, c, "v->")), None)
        if base is not None:
            return self.lend(t, ClassT(base))
        if is_url(t) and any(map(is_url, self.wanted)):
            return f"{TREE} made = tt_any_text_of(&v->f_$href);"
        models = [self.models[name] for name in names if name in self.models]
        models = [m for m in models if not m.dataclass and not m.typed and not m.root]
        refused = f"{TREE} made = tt_lent_tree(v, {c_string(f'{t.name} object')[0]});"
        return self.attributes(t, models) if models else refused

    def seen_as(self, kind: Type, held: Type, at: str) -> str | None:
        numbered = isinstance(held, EnumT) or isinstance(kind, EnumT)
        if held == kind or (ctype(held) == ctype(kind) and not numbered):
            return at
        if isinstance(kind, OptT):
            return self.seen_as_optional(kind, held, at)
        if isinstance(kind, UnionT) and held in kind.members:
            i = kind.members.index(held)
            return f"({ctype(kind)}){{{i}, .m{i} = {at}}}"
        if kind == INT and isinstance(held, EnumT) and self.prog.enums[held.name].mixin == "int":
            return f"tt_evalue_{printed_name(held)}({at})"
        return self.seen_as_base(kind, held, at) if isinstance(held, ClassT) else None

    def seen_as_base(self, kind: Type, held: ClassT, at: str) -> str | None:
        if not isinstance(kind, ClassT | DynT) or kind.name not in self.prog.chain(held.name):
            return None
        parts = self.base_parts(held.name, kind.name, f"{at}.")
        if parts is None:
            return None
        made = f"({ctype(ClassT(kind.name))}){{{parts}}}"
        return (
            made
            if isinstance(kind, ClassT)
            else f"({ctype(kind)}){{{table_name(kind.name, kind.name)}(), {lent_copy(made)}}}"
        )

    def seen_as_optional(self, kind: OptT, held: Type, at: str) -> str | None:
        boxes, whole = self.prog.boxed(), ctype(kind)
        boxed = is_boxed(kind, boxes)
        if isinstance(held, OptT):
            inside = f"(*{at}.val)" if is_boxed(held, boxes) else f"{at}.val"
            made = self.seen_as(kind.inner, held.inner, inside)
            made = made if made is None or not boxed else pointer_to(made, inside)
            return None if made is None else f"({at}.has ? ({whole}){{true, {made}}} : ({whole}){{0}})"
        made = self.seen_as(kind.inner, held, at)
        if made is None:
            return None
        return f"({whole}){{true, {pointer_to(made, at) if boxed else made}}}"

    def base_parts(self, name: str, base: str, at: str) -> str | None:
        fields, held = self.prog.classes[base].fields, self.prog.classes[name].fields
        parts = {f: self.seen_as(kind, held[f], f"{at}f_{f}") if f in held else None for f, kind in fields.items()}
        if None in parts.values():
            return None
        return ", ".join(f".f_{f} = {part}" for f, part in parts.items()) or "0"

    def lend(self, t: ClassT, base: ClassT) -> str:
        self.lent[base.name] = None
        name = c_string(lent_name(base.name))[0]
        if t == base:
            return f"{TREE} made = tt_lent_tree(v, {name});"
        return (
            f"{ctype(base)} *base = tt_alloc(sizeof *base); "
            f"*base = ({ctype(base)}){{{self.base_parts(t.name, base.name, 'v->')}}}; "
            f"tt_lend(base, tt_free); {TREE} made = tt_lent_tree(base, {name});"
        )

    def attributes(self, t: ClassT, models: list[Model]) -> str:
        found = dict.fromkeys(self.attribute(t, m, f) for m in models for f in m.fields)
        each = " ".join(self.entered_attribute(t, key) for key in found if key is not None)
        kind = "" if any(m.before_models for m in models) else " made.size = TT_ANY_ATTRIBUTES;"
        return f"{TREE} made = tt_any_room(TT_JSON_OBJECT, {len(found)}); {each}{kind}"

    def attribute(self, t: ClassT, model: Model, f: ModelField) -> str | None:
        fields = self.prog.classes[t.name].fields
        return next((k for k in model.accepted_keys(f) if k in fields or self.computed(t, k) is not None), None)

    def computed(self, t: ClassT, name: str) -> Func | None:
        func = self.prog.funcs.get(f"{t.name}.{name}")
        return func if func is not None and func.decorator == PROPERTY else None

    def entered_attribute(self, t: ClassT, name: str) -> str:
        func = self.computed(t, name)
        if func is None:
            return self.entered(name, self.prog.classes[t.name].fields[name])
        if func.params[0].mode is not Mode.READ:
            raise UsageError(
                f"the property `{name}` of `{t.name}` changes its object, and the response model reads it: "
                f"write `{name}` as a method, or give the response a field that holds its value"
            )
        kind = func.ret
        if func.lends and isinstance(kind, OptT) and lent_empty(kind):
            made = f"got ? {self.part(kind.inner, '.' + name)}(got, objects) : ({TREE}){{0}}"
            return self.asked(func, kind.inner, name, made)
        return self.asked(func, kind, name, f"{self.part(kind, '.' + name)}(got, objects)")

    def asked(self, func: Func, t: Type, name: str, made: str) -> str:
        call = f"{c_function(func.name)}(v)"
        got = f"{ctype(t)} *got = {call};" if func.lends else self.kept_result(t, call)
        if t == NONE:
            got, made = f"{call};", f"({TREE}){{0}}"
        entered = f"tt_any_enter(made.block, {text_tree(name)}, {made});"
        return f"if (!tt_unwinding) {{ {got} if (!tt_unwinding) {entered} }}"

    def kept_result(self, t: Type, call: str) -> str:
        free = f"tt_attribute_free_{mangle(t)}"
        self.texts[define(f"static void {free}(void *v)", f"{dropped(t, f'({ctype(t)} *)v')} tt_free(v);")] = None
        return (
            f"{ctype(t)} *got = tt_alloc(sizeof *got); *got = {call}; "
            f"if (tt_unwinding) tt_free(got); else tt_lend(got, {free});"
        )


def read_properties(prog: Program) -> tuple[str, ...]:
    keys = {key for m in crossing(prog).models.values() for f in m.fields for key in m.accepted_keys(f)}
    held = ((name, func) for name, func in prog.funcs.items() if func.decorator == PROPERTY)
    return tuple(name for name, func in held if name.rpartition(".")[2] in keys)


def inherited_properties(tree: ast.Module) -> set[str]:
    classes = classes_by_name(tree.body)
    written = [f for node in classes.values() for f in annotated_fields(node)]
    read = {*map(field_name, written), *texts_in(written)}
    found: set[str] = set()
    for name in classes:
        work, seen = [name], set[str]()
        while work:
            node = classes.get(work.pop())
            if node is None or node.name in seen:
                continue
            seen.add(node.name)
            work += [base.id for base in node.bases if isinstance(base, ast.Name)]
            owned = [f.name for f in node.body if isinstance(f, ast.FunctionDef) and decorated_by(f, PROPERTY)]
            found |= {f"{name}.{owned_name}" for owned_name in owned if owned_name in read}
    return found
