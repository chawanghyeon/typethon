from dataclasses import dataclass

from typethon.codegen.c_types import ctype, mangle, zero
from typethon.codegen.intrinsics import c_string
from typethon.codegen.json import reader
from typethon.middle.program import Program, WebSite
from typethon.middle.types import BYTES, STR, ClassT, ListT, OptT, SetT, Type, UnionT, VarTupleT, present
from typethon.middle.web_model import ModelField, ParamKind, Read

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


def request_function(kind: str, name: str, body: str) -> str:
    return f"static {kind} tt_web_{name}(void *request, int line) {{ (void)line; {body} }}"


def is_sequence(t: Type) -> bool:
    return isinstance(t.inner if isinstance(t, OptT) else t, ListT | SetT | VarTupleT)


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


def model_names(prog: Program, t: Type) -> list[ModelField] | None:
    inner = present(t)
    if isinstance(inner, UnionT):
        members = [prog.models.get(m.name) if isinstance(m, ClassT) else None for m in inner.members]
        if any(m is None for m in members):
            return None
        merged: dict[str, ModelField] = {}
        for m in members:
            assert m is not None
            for f in m.fields:
                merged.setdefault(f.key, f)
        return list(merged.values())
    return prog.models[inner.name].fields if isinstance(inner, ClassT) and inner.name in prog.models else None


def supplied_test(fields: list[ModelField]) -> str:
    return " || ".join(f"tt_web_next(c, {quoted(f.key)}, 0) < c->form.count" for f in fields)


def supplied(fields: list[ModelField]) -> str:
    return f"if (!({supplied_test(fields)})) return r; "


def model_given(name: str, fields: list[ModelField]) -> str:
    parsed = 'tt_web_ctx *c = tt_web_of(request); tt_web_texts(c, TT_IN_FORM, "", NULL, false);'
    return request_function("bool", name, f"{parsed} return {supplied_test(fields)};")


def model_reader(name: str, read: Read, t: Type, fields: list[ModelField]) -> str:
    place, group = PLACES[read.param.kind]
    many = read.param.kind in MULTIPLE
    rows = ", ".join(
        f"{{{quoted(wire_key(read, f))}, {str(many and is_sequence(f.type)).lower()}, {quoted(f.key)}}}" for f in fields
    )
    names = f"static const tt_web_name names[] = {{{rows}}};"
    body = f"tt_loc at = {{NULL, {quoted(group)}, 0}}; tt_json n = {{0}}; "
    relabels = " ".join(
        f"tt_web_relabel(&c->errors, before, {quoted(group)}, {quoted(f.key)}, {quoted(wire_key(read, f))});"
        for f in fields
        if wire_key(read, f) != f.key
    )
    ct = ctype(t)
    absent = supplied(fields) if isinstance(t, OptT) and read.param.kind is ParamKind.FORM and fields else ""
    cons = read.param.info.constraints
    parse = reader(t, cons if cons.discriminator else None)
    named = 0 if cons.discriminator else len(fields)
    return request_function(
        ct,
        name,
        f"{names} {ct} r = {zero(t)}; {body}"
        f"tt_web_ctx *c = tt_web_of(request); size_t before = c->errors.data.len; (void)before; "
        f"tt_web_object(c, {place}, names, {named}, &n); {absent}"
        f"c->errors.fronted = {str(named == 0).lower()}; bool ok = {parse}(&n, &r, &c->errors, &at); "
        f"c->errors.fronted = false; if (!ok) r = {zero(t)}; {relabels} return r;",
    )


def wire_key(read: Read, f: ModelField) -> str:
    converts = read.param.kind is ParamKind.HEADER and f.alias is None and read.param.info.convert_underscores
    return f.key.replace("_", "-") if converts else f.key


def file_value(t: Type, item: str, into: str) -> str:
    if t == BYTES:
        return f"{into} = tt_web_file_bytes({item});"
    text = f"{ctype(OptT(STR))}"
    return (
        f"if (!{item}->is_file) tt_web_not_file(&c->errors, &at, &{item}->text); else {{ "
        f"{into}.f_filename = ({text}){{true, tt_copy_str(&{item}->filename)}}; "
        f"if ({item}->has_type) {into}.f_content_type = ({text}){{true, tt_copy_str(&{item}->content_type)}}; "
        f"{into}.f_data = tt_web_file_bytes({item}); }}"
    )


def file_reader(name: str, read: Read, t: Type) -> str:
    key, ct, inner = quoted(read.param.info.key), ctype(t), present(t) or t
    head = (
        f"tt_web_ctx *c = tt_web_of(request); "
        f'{ct} r = {zero(t)}; tt_loc up = {{NULL, "body", 0}}, at = {{&up, {key}, 0}}; '
    )
    missing = "tt_fail(&c->errors, &at, NULL, TT_ET_MISSING); return r;"
    if isinstance(inner, ListT):
        m, elem = mangle(inner), inner.elem
        kept = "held" if inner == t else f"tt_some_{mangle(t)}(held)"
        return request_function(
            ct,
            name,
            f"{head}int64_t n = tt_web_files(c, {key}, NULL); if (n == 0) {{ {missing} }} "
            f"tt_form_item **found = tt_alloc((size_t)tt_size(0, n, (int64_t)sizeof *found)); "
            f"tt_web_files(c, {key}, found); {ctype(inner)} held = tt_new_{m}(n); "
            f"for (int64_t i = 0; i < n; i++) {{ {ctype(elem)} v = {zero(elem)}; "
            f"{file_value(elem, 'found[i]', 'v')} tt_push_{m}(&held, v); }} tt_free(found); "
            f"return {kept};",
        )
    kept = "v" if inner == t else f"tt_some_{mangle(t)}(v)"
    return request_function(
        ct,
        name,
        f"{head}tt_form_item *it; if (!tt_web_file(c, {key}, &it)) {{ {missing} }} "
        f"{ctype(inner)} v = {zero(inner)}; {file_value(inner, 'it', 'v')} return {kept};",
    )


def holds_files(t: Type) -> bool:
    inner = present(t) or t
    part = inner.elem if isinstance(inner, ListT) else inner
    return part == BYTES or part == ClassT("UploadFile")


def read_function(name: str, read: Read, site: WebSite) -> str:
    t, c = site.type, read.param.info.constraints
    if site.kind == "given" and holds_files(read.param.info.type):
        many = is_sequence(read.param.info.type)
        find, test = ("tt_web_files", " > 0") if many else ("tt_web_file", "")
        found = f"{find}(tt_web_of(request), {quoted(read.param.info.key)}, NULL){test}"
        return request_function("bool", name, f"return {found};")
    if site.kind == "given":
        source = source_of(read, read.param.info.type)
        return request_function("bool", name, f"return {source.find('NULL')};")
    source, ct = source_of(read, t), ctype(t)
    freed = "tt_free(n.items); " if source.many else ""
    return request_function(
        ct,
        name,
        f"{ct} r = {zero(t)}; tt_json n = {{0}}; "
        f"tt_errors *e = &tt_web_of(request)->errors; {source.location} "
        f"if (!{source.find('&n')}) {{ tt_fail(e, &at, NULL, TT_ET_MISSING); return r; }} "
        f"if (!{reader(t, c)}(&n, &r, e, &at)) r = {zero(t)}; {freed}return r;",
    )


def json_reader(name: str, t: Type, params: str, text: str) -> str:
    ct = ctype(t)
    return (
        f"static {ct} tt_web_{name}({params}int line) {{ (void)line; {ct} r = {zero(t)}; tt_json_doc doc = {{0}}; "
        f"tt_errors e = {{0}}; if (!tt_json_parse_python({text}, &doc)) "
        "tt_errors_json_invalid(&e, &doc, NULL); "
        f"else if (!{reader(t)}(doc.root, &r, &e, NULL)) r = {zero(t)}; if (!tt_unwinding && e.count) "
        "tt_raise_str(TT_VALUE_ERROR, tt_str_view(e.data.ptr, (int64_t)e.data.len), line); "
        "tt_errors_drop(&e); tt_json_free(&doc); return r; }"
    )


def request_reader(name: str, t: Type) -> str:
    return json_reader(name, t, "void *request, ", "&tt_web_of(request)->request->body")


def message_reader(name: str, t: Type) -> str:
    return json_reader(name, t, "tt_str *text, ", "text")
