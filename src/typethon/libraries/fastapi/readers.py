from dataclasses import dataclass

from typethon.codegen.c_names import ctype, mangle
from typethon.codegen.intrinsics import c_string
from typethon.codegen.values import zero
from typethon.libraries.fastapi.web_model import ParamKind, Read
from typethon.libraries.json.codec import read_into
from typethon.libraries.json.crossing import Constraints, ModelField, crossing
from typethon.middle.program import Program
from typethon.middle.types import BYTES, STR, ClassT, ListT, OptT, SetT, TupleT, Type, members_of, present

PLACES = {
    ParamKind.PATH: ("TT_IN_PATH", "path"),
    ParamKind.QUERY: ("TT_IN_QUERY", "query"),
    ParamKind.HEADER: ("TT_IN_HEADER", "header"),
    ParamKind.COOKIE: ("TT_IN_COOKIE", "cookie"),
    ParamKind.BODY: ("TT_IN_FIELD", "body"),
    ParamKind.FORM: ("TT_IN_FORM", "body"),
    ParamKind.FILE: ("TT_IN_FORM", "body"),
}
MULTIPLE = (ParamKind.QUERY, ParamKind.HEADER, ParamKind.FORM)
SENT = {
    "TT_IN_PATH": "c->route->count > 0",
    "TT_IN_QUERY": "c->query.len > 0",
    "TT_IN_HEADER": "c->request->header_count > 0",
    "TT_IN_COOKIE": "c->cookies.len > 0",
    "TT_IN_FORM": "c->form.count > 0",
}
MISSING = "tt_fail(&c->errors, &at, NULL, TT_ET_MISSING); return r;"


def request_function(kind: str, name: str, body: str) -> str:
    return f"static {kind} tt_web_{name}(void *request, int line) {{ (void)line; {body} }}"


def is_sequence(t: Type) -> bool:
    return any(isinstance(m, ListT | SetT | TupleT) for m in members_of(present(t) or t))


def quoted(text: str | None) -> str:
    return "NULL" if text is None else c_string(text)[0]


@dataclass(frozen=True)
class Source:
    place: str
    group: str
    key: str
    many: bool

    @property
    def location(self) -> str:
        if self.place == "TT_IN_BODY":
            return 'tt_loc at = {NULL, "body", 0};'
        return f"tt_loc up = {{NULL, {quoted(self.group)}, 0}}, at = {{&up, {quoted(self.key)}, 0}};"

    def find(self, into: str) -> str:
        return f"tt_web_find(tt_web_of(request), {self.place}, {quoted(self.key)}, {str(self.many).lower()}, {into})"


def source_of(read: Read, t: Type) -> Source:
    kind = read.param.kind
    place, group = PLACES[kind]
    whole = kind is ParamKind.BODY and not read.embed
    many = kind in MULTIPLE and is_sequence(t)
    return Source("TT_IN_BODY" if whole else place, group, read.param.info.key, many)


@dataclass(frozen=True)
class Group:
    fields: list[tuple[ModelField, list[str]]]
    takes_extra: bool


@dataclass(frozen=True)
class NamedPart:
    field: ModelField
    key: str
    wire: str
    again: bool


def group_of(prog: Program, t: Type) -> Group | None:
    held = [crossing(prog).models.get(m.name) if isinstance(m, ClassT) else None for m in members_of(present(t) or t)]
    if None in held:
        return None
    models = [m for m in held if m is not None]
    merged: dict[str, tuple[ModelField, list[str]]] = {}
    for model in models:
        for f in model.fields:
            merged.setdefault(f.key, (f, model.accepted_keys(f)))
    return Group(list(merged.values()), any(m.extra != "ignore" for m in models))


def named_parts(read: Read, group: Group) -> list[NamedPart]:
    return [
        NamedPart(f, key, wire_key(read, f, key), i > 0)
        for f, accepted in group.fields
        for i, key in enumerate(accepted)
    ]


def supplied_test(read: Read, group: Group) -> str:
    place, _ = PLACES[read.param.kind]
    if group.takes_extra:
        return SENT[place]
    form = place == "TT_IN_FORM"
    names = [quoted(part.wire) for part in named_parts(read, group)]
    tests = [
        f"tt_web_next(c, {name}, 0) < c->form.count" if form else f"tt_web_texts(c, {place}, {name}, NULL, true) > 0"
        for name in names
    ]
    return " || ".join(tests) or "false"


def model_given(name: str, read: Read, group: Group) -> str:
    place, _ = PLACES[read.param.kind]
    parsed = f'tt_web_ctx *c = tt_web_of(request); tt_web_texts(c, {place}, "", NULL, false);'
    return request_function("bool", name, f"{parsed} return {supplied_test(read, group)};")


def model_reader(name: str, read: Read, t: Type, group: Group) -> str:
    place, where = PLACES[read.param.kind]
    many, parts = read.param.kind in MULTIPLE, named_parts(read, group)
    rows = ", ".join(
        f"{{{quoted(part.wire)}, {str(many and is_sequence(part.field.type)).lower()}, {quoted(part.key)}, "
        f"{str(part.again).lower()}}}"
        for part in parts
    )
    names = f"static const tt_web_name names[] = {{{rows}}};"
    body = f"tt_loc at = {{NULL, {quoted(where)}, 0}}; tt_json n = {{0}}; "
    relabels = " ".join(
        f"tt_web_relabel(&c->errors, before, {quoted(where)}, {quoted(part.key)}, {quoted(part.wire)});"
        for part in parts
        if part.wire != part.key
    )
    ct = ctype(t)
    absent = f"if (!({supplied_test(read, group)})) {{ {MISSING} }} " if isinstance(t, OptT) else ""
    cons = read.param.info.constraints
    parse = read_into(t, cons if cons.discriminator else None, "&n, &r, &c->errors, &at")
    named = 0 if cons.discriminator else len(parts)
    return request_function(
        ct,
        name,
        f"{names} {ct} r = {zero(t)}; {body}"
        f"tt_web_ctx *c = tt_web_of(request); size_t before = c->errors.data.len; (void)before; "
        f"tt_web_object(c, {place}, names, {named}, &n); {absent}"
        f"c->errors.fronted = {str(named == 0).lower()}; {parse} c->errors.fronted = false; {relabels} return r;",
    )


def wire_key(read: Read, f: ModelField, key: str) -> str:
    header = read.param.kind is ParamKind.HEADER and read.param.info.convert_underscores
    return key.replace("_", "-") if header and key == f.name and key not in f.choices else key


def file_value(t: Type, item: str, into: str, place: str) -> str:
    if t == BYTES:
        return f"{into} = tt_web_file_bytes({item});"
    text = f"{ctype(OptT(STR))}"
    return (
        f"if (!{item}->is_file) tt_web_not_file(&c->errors, {place}, &{item}->text); else {{ "
        f"{into}.f_filename = ({text}){{true, tt_copy_str(&{item}->filename)}}; "
        f"if ({item}->has_type) {into}.f_content_type = ({text}){{true, tt_copy_str(&{item}->content_type)}}; "
        f"{into}.f_$data = tt_web_file_bytes({item}); }}"
    )


def sizes(name: str, least: int | None, most: int | None) -> str:
    low, high = (-1 if size is None else size for size in (least, most))
    return f"static const tt_cons {name} = {{.min_len = {low}, .max_len = {high}}};"


def files_read(key: str, inner: ListT, cons: Constraints) -> str:
    m, elem = mangle(inner), inner.elem
    given = f"found, n, {str(elem == BYTES).lower()}, &at"
    first = last = ""
    if cons.max_length is not None:
        first = (
            f"{sizes('most', None, cons.max_length)} "
            f"if (!tt_web_files_fit(c, &most, {given})) {{ tt_free(found); return r; }} "
        )
    if cons.min_length is not None:
        last = (
            f"{sizes('least', cons.min_length, None)} "
            f"if (c->errors.count == before) tt_web_files_fit(c, &least, {given}); "
        )
    return (
        f"int64_t n = tt_web_files(c, {key}, NULL), before = c->errors.count; (void)before; "
        f"if (n == 0) {{ {MISSING} }} "
        f"tt_form_item **found = tt_alloc((size_t)tt_size(0, n, (int64_t)sizeof *found)); "
        f"tt_web_files(c, {key}, found); {first}{ctype(inner)} held = tt_new_{m}(n); "
        f"for (int64_t i = 0; i < n; i++) {{ {ctype(elem)} v = {zero(elem)}; "
        f"tt_loc place = {{&at, NULL, i}}; (void)place; "
        f"{file_value(elem, 'found[i]', 'v', '&place')} tt_push_{m}(&held, v); }} {last}tt_free(found); "
    )


def file_read(key: str, inner: Type, cons: Constraints) -> str:
    limits = ""
    if inner == BYTES and cons.limited:
        limits = (
            f"{sizes('limits', cons.min_length, cons.max_length)} "
            f"if (!tt_web_data_fits(c, &limits, it, &at)) return r; "
        )
    return (
        f"tt_form_item *it; if (!tt_web_file(c, {key}, &it)) {{ {MISSING} }} {limits}"
        f"{ctype(inner)} held = {zero(inner)}; {file_value(inner, 'it', 'held', '&at')} "
    )


def file_reader(name: str, read: Read, t: Type) -> str:
    key, ct, inner = quoted(read.param.info.key), ctype(t), present(t) or t
    cons = read.param.info.constraints
    made = files_read(key, inner, cons) if isinstance(inner, ListT) else file_read(key, inner, cons)
    return request_function(
        ct,
        name,
        f"tt_web_ctx *c = tt_web_of(request); "
        f'{ct} r = {zero(t)}; tt_loc up = {{NULL, "body", 0}}, at = {{&up, {key}, 0}}; '
        f"{made}return {'held' if inner == t else f'tt_some_{mangle(t)}(held)'};",
    )


def holds_files(read: Read) -> bool:
    t = read.param.info.type
    inner = present(t) or t
    part = inner.elem if isinstance(inner, ListT) else inner
    return part == ClassT("UploadFile") or (part == BYTES and read.param.kind is ParamKind.FILE)


def value_given(name: str, read: Read) -> str:
    t = read.param.info.type
    if not holds_files(read):
        return request_function("bool", name, f"return {source_of(read, t).find('NULL')};")
    find, test = ("tt_web_files", " > 0") if is_sequence(t) else ("tt_web_file", "")
    found = f"{find}(tt_web_of(request), {quoted(read.param.info.key)}, NULL){test}"
    return request_function("bool", name, f"return {found};")


def value_reader(name: str, read: Read, t: Type) -> str:
    source, ct = source_of(read, t), ctype(t)
    freed = "tt_free(n.items); " if source.many else ""
    text = read.param.kind is ParamKind.BODY and (present(t) or t) != BYTES
    whole = "if (tt_web_spoiled(tt_web_of(request), line)) return r; " if text else ""
    return request_function(
        ct,
        name,
        f"{ct} r = {zero(t)}; tt_json n = {{0}}; "
        f"tt_errors *e = &tt_web_of(request)->errors; {source.location} {whole}"
        f"if (!{source.find('&n')}) {{ tt_fail(e, &at, NULL, TT_ET_MISSING); return r; }} "
        f"{read_into(t, read.param.info.constraints, '&n, &r, e, &at')} {freed}return r;",
    )


def json_reader(name: str, t: Type, params: str, text: str) -> str:
    ct = ctype(t)
    return (
        f"static {ct} tt_web_{name}({params}int line) {{ (void)line; {ct} r = {zero(t)}; tt_json_doc doc = {{0}}; "
        f"tt_errors e = {{0}}; if (!tt_json_parse_python({text}, &doc)) tt_json_refuse(&doc, line); "
        f"else {{ {read_into(t, None, 'doc.root, &r, &e, NULL')} }} if (!tt_unwinding && e.count) "
        "tt_raise_str(TT_VALUE_ERROR, tt_str_view(e.data.ptr, (int64_t)e.data.len), line); "
        "tt_errors_drop(&e); tt_json_free(&doc); return r; }"
    )


def request_reader(name: str, t: Type) -> str:
    return json_reader(name, t, "void *request, ", "&tt_web_of(request)->request->body")


def message_reader(name: str, t: Type) -> str:
    return json_reader(name, t, "tt_str *text, ", "text")
