from collections.abc import Callable
from hashlib import blake2b

from typethon.codegen.c_names import ctype, mangle
from typethon.codegen.callables import argument_type, returned
from typethon.codegen.error_codes import exception_code
from typethon.codegen.intrinsics import c_string
from typethon.codegen.python_functions import read_result
from typethon.codegen.python_values import to_python
from typethon.codegen.values import drop, zero
from typethon.libraries.python_packages.calls import Given
from typethon.libraries.python_packages.objects import HEADER, NAME, OBJECT
from typethon.middle.library import CText, DerivedCall
from typethon.middle.types import NONE, Mode, NamedT, Type, is_copy

Operation = Callable[[int, int], str]
Emitter = Callable[[DerivedCall], CText]


def named(words: int) -> str:
    return "words" if words else "NULL"


BINARY = {
    "Add": "PyNumber_Add",
    "Sub": "PyNumber_Subtract",
    "Mult": "PyNumber_Multiply",
    "Div": "PyNumber_TrueDivide",
    "FloorDiv": "PyNumber_FloorDivide",
    "Mod": "PyNumber_Remainder",
    "MatMult": "PyNumber_MatrixMultiply",
    "LShift": "PyNumber_Lshift",
    "RShift": "PyNumber_Rshift",
    "BitAnd": "PyNumber_And",
    "BitOr": "PyNumber_Or",
    "BitXor": "PyNumber_Xor",
    "item": "PyObject_GetItem",
}
UNARY = {"USub": "PyNumber_Negative", "UAdd": "PyNumber_Positive", "Invert": "PyNumber_Invert"}
COMPARED = {"Eq": "Py_EQ", "NotEq": "Py_NE", "Lt": "Py_LT", "LtE": "Py_LE", "Gt": "Py_GT", "GtE": "Py_GE"}


def fixed(text: str) -> tuple[int, Operation]:
    return 0, lambda n, words: text


OPERATIONS: dict[str, tuple[int, Operation]] = {
    **{name: fixed(f"{function}(given[0], given[1])") for name, function in BINARY.items()},
    **{name: fixed(f"{function}(given[0])") for name, function in UNARY.items()},
    **{name: fixed(f"PyObject_RichCompare(given[0], given[1], {op})") for name, op in COMPARED.items()},
    "Pow": fixed("PyNumber_Power(given[0], given[1], Py_None)"),
    "In": fixed("tt_package_holds(given[1], given[0])"),
    "Is": fixed("PyBool_FromLong(given[0] == given[1])"),
    **{name: fixed("Py_NewRef(given[0])") for name in ("awaited", "chosen")},
    "made": fixed("tt_package_made(given[0])"),
    "entered": fixed("tt_package_entered(given[0])"),
    "entering": fixed("tt_package_enter(given[0], &tt_package_async_with)"),
    "ending": fixed("tt_package_leave(given[0], &tt_package_async_with, Py_None, Py_None, Py_None)"),
    "slice": fixed("PySlice_New(given[0], given[1], given[2])"),
    "root": (1, lambda n, words: "PyImport_ImportModuleLevelObject(word[0], NULL, NULL, NULL, 0)"),
    "module": (1, lambda n, words: "PyImport_Import(word[0])"),
    "member": (2, lambda n, words: "tt_package_member(word[0], word[1])"),
    "attribute": (1, lambda n, words: "PyObject_GetAttr(given[0], word[0])"),
    "set_attribute": (1, lambda n, words: "tt_package_stored(PyObject_SetAttr(given[1], word[0], given[0]))"),
    "set_item": fixed("tt_package_stored(PyObject_SetItem(given[1], given[2], given[0]))"),
    "call": (0, lambda n, words: f"tt_package_called(given, {n - words}, {named(words)})"),
    "method": (1, lambda n, words: f"tt_package_method(word[0], given, {n - words}, {named(words)})"),
    "list": (0, lambda n, words: f"tt_package_list(given, {n})"),
    "tuple": (0, lambda n, words: f"tt_package_tuple(given, {n})"),
    "set": (0, lambda n, words: f"tt_package_set(given, {n})"),
    "dict": (0, lambda n, words: f"tt_package_dict(given, {n})"),
}


def given_object(t: Type, i: int, owned: bool) -> str:
    if t == OBJECT:
        return f"Py_NewRef(a{i}->o)"
    return to_python(t, f"&a{i}" if owned or is_copy(t) else f"a{i}")


def words_of(texts: tuple[str, ...]) -> str:
    return f"(const char *const[]){{{', '.join(c_string(text)[0] for text in texts)}}}, {len(texts)}"


def result_of(t: Type) -> str:
    if t == OBJECT:
        return f"if (o) {{ tt_call_back(kept); return ({ctype(t)}){{o}}; }}"
    return read_result(t)


def body_of(kind: str, call: DerivedCall) -> str:
    shown, layout, *texts = call.words
    first, operation = OPERATIONS[kind]
    names, keywords = tuple(texts[:first]), tuple(texts[first:])
    places = [i for i, how in enumerate(layout) if how != Given.NOTHING]
    owned = [layout[place] == Given.OWNED for place in places]
    made = dict.fromkeys(range(len(layout)), "Py_NewRef(Py_None)")
    made |= {p: given_object(t, i, own) for i, (p, t, own) in enumerate(zip(places, call.types, owned, strict=True))}
    ready = "".join(f" && (given[{i}] = {item})" for i, item in made.items())
    statics = "static PyObject *word_tuple; " if names else ""
    statics += "static PyObject *words; " if keywords else ""
    found = f" && tt_package_words(&word_tuple, {words_of(names)})" if names else ""
    found += f" && tt_package_words(&words, {words_of(keywords)})" if keywords else ""
    word = "PyObject *const *word = ok ? ((PyTupleObject *)word_tuple)->ob_item : NULL; " if names else ""
    drops = "".join(f"{drop(t, f'&a{i}')} " for i, (t, own) in enumerate(zip(call.types, owned, strict=True)) if own)
    failed = "return;" if call.result == NONE else f"return {zero(call.result)};"
    size = len(layout)
    return (
        f"{{ {statics}PyObject *given[{max(size, 1)}] = {{NULL}}; tt_call kept = tt_call_aside(); "
        f"bool ok = true{found}{ready}; {word}"
        f"tt_py_bits alone = tt_py_hand_out(&kept); "
        f"PyObject *o = ok ? {operation(size, len(keywords))} : NULL; tt_py_hand_back(&kept, alone); "
        f"tt_package_release(given, {size}); {drops}"
        f"const tt_py_at at = {{.name = {c_string(shown)[0]}, .exact = true}}; {result_of(call.result)} "
        f"Py_XDECREF(o); tt_call_back(kept); tt_py_pass(); {failed} }}"
    )


def caught(call: DerivedCall) -> CText:
    parts = zip(call.args, call.words, strict=True)
    tests = [f"tt_package_caught({root}, {c_string(path)[0]})" for root, path in parts]
    return CText(" || ".join(tests), includes=(HEADER,))


def class_object(call: DerivedCall) -> CText:
    held = call.named[0]
    record = isinstance(held, NamedT)
    name = f"tt_py_{'record' if record else 'type'}_{mangle(held)}"
    declared = f"static {'PyObject' if record else 'PyTypeObject'} *{name};"
    return CText(f"({ctype(OBJECT)}){{Py_NewRef((PyObject *){name})}}", (declared,), (HEADER,))


def error_object(call: DerivedCall) -> CText:
    code = exception_code(call.prog, call.words[0])
    return CText(f"({ctype(OBJECT)}){{Py_NewRef(tt_py_error_type({code}, true))}}", includes=(HEADER,))


def shown(call: DerivedCall) -> CText:
    return CText(f"tt_package_shown({c_string(call.words[0])[0]}, {call.args[0]})", includes=(HEADER,))


def passed_flag(mark: str) -> str:
    return f"tt_package_passed_{mark}"


def passed(call: DerivedCall) -> CText:
    flag = passed_flag(call.words[0])
    return CText(f"{flag} = true", (f"static bool {flag};",))


def defined(call: DerivedCall) -> CText:
    mark, name = call.words
    flag, message = passed_flag(mark), c_string(f"name '{name}' is not defined")[0]
    return CText(f"tt_package_defined({flag}, {message})", (f"static bool {flag};",), (HEADER,))


def called_as(function: str) -> Emitter:
    return lambda call: CText(f"{function}({', '.join(call.args)})", includes=(HEADER,))


def emitter(kind: str) -> Emitter:
    def emit(call: DerivedCall) -> CText:
        _, layout, *_ = call.words
        kinds = [how for how in layout if how != Given.NOTHING]
        modes = [Mode.OWN if how == Given.OWNED else Mode.READ for how in kinds]
        listed = zip(call.types, modes, strict=True)
        params = ", ".join(f"{argument_type(t, mode)} a{i}" for i, (t, mode) in enumerate(listed)) or "void"
        body = body_of(kind, call)
        name = f"tt_{NAME}_{blake2b(f'{returned(call.result)}{params}{body}'.encode(), digest_size=8).hexdigest()}"
        head = f"static {returned(call.result)} {name}({params})"
        return CText(f"{name}({', '.join(call.args)})", (f"{head};",), (HEADER,), late=(f"{head} {body}",))

    return emit
