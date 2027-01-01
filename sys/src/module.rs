use std::ffi::{CStr, CString, c_char, c_int, c_void};

use crate::python as py;
use crate::python::{Object, Owned};
use crate::start::measure;
use crate::state::{Boxed, State, Str, Text};

#[repr(C)]
#[derive(Clone, Copy)]
struct Slot {
    start: *mut i64,
    bits: u64,
}

const EMPTY: Slot = Slot { start: std::ptr::null_mut(), bits: 0 };

#[repr(C)]
struct Param {
    name: Text,
    kind: u64,
    passing: u64,
    has_default: u64,
    default: Slot,
}

#[repr(C)]
struct Function {
    name: Text,
    call: unsafe extern "C" fn(*const Slot, *mut Slot) -> bool,
    params: *const Param,
    count: usize,
    result: u64,
}

#[repr(C)]
struct Value {
    name: Text,
    kind: u64,
    start: Slot,
}

#[repr(C)]
struct Module {
    name: Text,
    functions: *const Function,
    count: usize,
    values: *const Value,
    kept: usize,
    starts: Option<unsafe extern "C" fn() -> bool>,
}

struct Export {
    state: *mut State,
    function: &'static Function,
}

const TEXT: u64 = 4;
const BY_KEYWORD: u64 = 2;
const BY_POSITION: u64 = 0;
const CAPSULE: &CStr = c"typethon.function";

pub(crate) type Read<T> = Result<T, ()>;

fn raise<T>(kind: &CStr, text: &str) -> Read<T> {
    unsafe {
        let class = class_named(kind);
        let shown = text_object(Text { start: text.as_ptr(), long: text.len() });
        py::PyErr_SetObject(class.0, shown.0);
    }
    Err(())
}

unsafe fn class_named(name: &CStr) -> Owned {
    unsafe {
        let builtins = Owned(py::PyImport_ImportModule(c"builtins".as_ptr()));
        Owned(py::PyObject_GetAttrString(builtins.0, name.as_ptr()))
    }
}

fn type_name(of: Object) -> String {
    unsafe {
        let name = Owned(py::PyObject_GetAttrString(py::class_of(of), c"__name__".as_ptr()));
        text_of(name.0).map_or_else(|()| "object".to_owned(), |text| text.read().to_owned())
    }
}

pub(crate) unsafe fn text_of(of: Object) -> Read<Text> {
    let mut long = 0;
    let start = unsafe { py::PyUnicode_AsUTF8AndSize(of, &raw mut long) };
    if start.is_null() { Err(()) } else { Ok(Text { start: start.cast(), long: long.unsigned_abs() }) }
}

fn nothing() -> Owned {
    unsafe { Owned(py::Py_BuildValue(c"".as_ptr())) }
}

fn class_for(kind: u64) -> (Object, &'static str) {
    match kind {
        0 => (py::class_of(nothing().0), "None"),
        1 => (&raw mut py::PyLong_Type, "int"),
        2 => (&raw mut py::PyFloat_Type, "float"),
        3 => (&raw mut py::PyBool_Type, "bool"),
        _ => (&raw mut py::PyUnicode_Type, "str"),
    }
}

fn read(state: *mut State, function: &Function, param: &Param, of: Object) -> Read<Slot> {
    let (class, name) = class_for(param.kind);
    let whole = &raw mut py::PyLong_Type;
    let widens = param.kind == 2 && py::is_a(of, whole);
    if !widens && !py::is_a(of, class) {
        let (func, own) = (function.name.read(), param.name.read());
        return raise(
            c"TypeError",
            &format!("{func}() argument '{own}' must be {name}, not {}", type_name(of)),
        );
    }
    let bits = |bits| Slot { start: std::ptr::null_mut(), bits };
    unsafe {
        match param.kind {
            0 => Ok(bits(0)),
            1 | 3 => whole_number(of).map(bits),
            2 => {
                let value = if widens { py::PyLong_AsDouble(of) } else { py::PyFloat_AsDouble(of) };
                let failed = value.to_bits() == (-1.0_f64).to_bits() && !py::PyErr_Occurred().is_null();
                if failed { Err(()) } else { Ok(bits(value.to_bits())) }
            }
            _ => text_of(of).map(|text| {
                let made = Str::new(&mut *state, text.read());
                Slot { start: made.block, bits: made.long as u64 }
            }),
        }
    }
}

unsafe fn whole_number(of: Object) -> Read<u64> {
    let mut over = 0;
    let value = unsafe { py::PyLong_AsLongLongAndOverflow(of, &raw mut over) };
    if over != 0 {
        return raise(c"OverflowError", "integer argument does not fit in 64 bits");
    }
    Ok(value.cast_unsigned())
}

pub(crate) fn text_made(text: Text) -> Object {
    let text = text.read();
    unsafe { py::PyUnicode_FromStringAndSize(text.as_ptr().cast(), isize::try_from(text.len()).unwrap_or(0)) }
}

fn text_object(text: Text) -> Owned {
    Owned(text_made(text))
}

fn made(kind: u64, slot: Slot) -> Object {
    unsafe {
        match kind {
            1 => py::PyLong_FromLongLong(slot.bits.cast_signed()),
            2 => py::PyFloat_FromDouble(f64::from_bits(slot.bits)),
            3 => py::PyBool_FromLong(i64::from(slot.bits != 0)),
            4 => {
                let text = Str { block: slot.start, long: slot.bits.try_into().unwrap_or(0) };
                text_made(text.text())
            }
            _ => py::Py_BuildValue(c"".as_ptr()),
        }
    }
}

struct Given<'a> {
    args: &'a [Object],
    keywords: Vec<(Text, Object)>,
}

unsafe fn given<'a>(args: *const Object, count: isize, names: Object) -> Read<Given<'a>> {
    let by_place = count.unsigned_abs() & (usize::MAX >> 1);
    let mut keywords = Vec::new();
    unsafe {
        let named = if names.is_null() { 0 } else { py::PyTuple_Size(names) };
        for at in 0..named {
            let name = text_of(py::PyTuple_GetItem(names, at))?;
            keywords.push((name, *args.add(by_place + at.unsigned_abs())));
        }
        let args = if by_place == 0 { &[][..] } else { std::slice::from_raw_parts(args, by_place) };
        Ok(Given { args, keywords })
    }
}

fn plural(count: usize) -> &'static str {
    if count == 1 { "" } else { "s" }
}

fn placed(function: &Function, params: &[Param], given: &Given) -> Read<Vec<Option<Object>>> {
    let name = function.name.read();
    let room = params.iter().filter(|p| p.passing != BY_KEYWORD).count();
    let count = given.args.len();
    if count > room {
        let were = if count == 1 { "was" } else { "were" };
        let least = params.iter().filter(|p| p.passing != BY_KEYWORD && p.has_default == 0).count();
        let from = if least == room { String::new() } else { format!("from {least} to ") };
        let text = format!(
            "{name}() takes {from}{room} positional argument{} but {count} {were} given",
            plural(room)
        );
        return raise(c"TypeError", &text);
    }
    let mut objects: Vec<Option<Object>> = given.args.iter().copied().map(Some).collect();
    objects.resize(params.len(), None);
    for (word, object) in &given.keywords {
        let word = word.read();
        let found = params.iter().position(|p| p.passing != BY_POSITION && p.name.read() == word);
        let Some(at) = found else {
            return raise(c"TypeError", &format!("{name}() got an unexpected keyword argument '{word}'"));
        };
        if objects[at].replace(*object).is_some() {
            return raise(c"TypeError", &format!("{name}() got multiple values for argument '{word}'"));
        }
    }
    Ok(objects)
}

fn slot(state: *mut State, function: &Function, param: &Param, object: Option<Object>) -> Read<Slot> {
    if let Some(object) = object {
        return read(state, function, param, object);
    }
    if param.has_default != 0 {
        return Ok(param.default);
    }
    let how = if param.passing == BY_KEYWORD { "keyword-only" } else { "positional" };
    let (name, own) = (function.name.read(), param.name.read());
    raise(c"TypeError", &format!("{name}() missing 1 required {how} argument: '{own}'"))
}

fn bound(state: *mut State, function: &Function, params: &[Param], given: &Given) -> Read<Vec<Slot>> {
    let objects = placed(function, params, given)?;
    let mut slots = Vec::new();
    for (param, object) in params.iter().zip(objects) {
        match slot(state, function, param, object) {
            Ok(slot) => slots.push(slot),
            Err(()) => {
                ended(state, params, &slots);
                return Err(());
            }
        }
    }
    Ok(slots)
}

fn ended(state: *mut State, params: &[Param], slots: &[Slot]) {
    for (param, slot) in params.iter().zip(slots) {
        dropped(state, param.kind, *slot);
    }
}

fn dropped(state: *mut State, kind: u64, slot: Slot) {
    if kind == TEXT {
        let text = Str { block: slot.start, long: 0 };
        text.drop(unsafe { &mut *state });
    }
}

unsafe extern "C" fn called(own: Object, args: *const Object, count: isize, names: Object) -> Object {
    unsafe {
        let export = &*py::PyCapsule_GetPointer(own, CAPSULE.as_ptr()).cast::<Export>();
        let function = export.function;
        let params = if function.count == 0 {
            &[][..]
        } else {
            std::slice::from_raw_parts(function.params, function.count)
        };
        let Ok(slots) =
            given(args, count, names).and_then(|given| bound(export.state, function, params, &given))
        else {
            return std::ptr::null_mut();
        };
        measure(&mut *export.state);
        let mut into = EMPTY;
        let raised = (function.call)(slots.as_ptr(), &raw mut into);
        ended(export.state, params, &slots);
        if raised {
            left(export.state);
            return std::ptr::null_mut();
        }
        let object = made(function.result, into);
        dropped(export.state, function.result, into);
        object
    }
}

unsafe fn left(state: *mut State) {
    unsafe {
        let mut error: Boxed = (*state).error;
        let origin = error.origin();
        if !origin.is_null() {
            crate::package_errors::restored(origin);
        } else if py::PyErr_Occurred().is_null() {
            let builtins = Owned(py::PyImport_ImportModule(c"builtins".as_ptr()));
            while !error.is_none() && !known(builtins.0, &error) {
                error = error.base();
            }
            let kind = CString::new(error.name()).unwrap_or_default();
            if error.message().is_empty() {
                py::PyErr_SetNone(class_named(&kind).0);
            } else {
                let _ = raise::<()>(&kind, error.message());
            }
        }
        crate::state::forget(&mut *state);
    }
}

unsafe fn known(builtins: Object, error: &Boxed) -> bool {
    let name = CString::new(error.name()).unwrap_or_default();
    let found = unsafe { Owned(py::PyObject_GetAttrString(builtins, name.as_ptr())) };
    if found.0.is_null() {
        unsafe { py::PyErr_Clear() };
    }
    !found.0.is_null()
}

unsafe fn on_stdout(method: &CStr, given: Object) -> bool {
    unsafe {
        let out = py::PySys_GetObject(c"stdout".as_ptr());
        if out.is_null() || out == nothing().0 {
            return false;
        }
        py::Py_IncRef(out);
        let out = Owned(out);
        let name = Owned(py::PyUnicode_InternFromString(method.as_ptr()));
        let done =
            Owned(py::PyObject_CallMethodObjArgs(out.0, name.0, given, std::ptr::null_mut::<c_void>()));
        done.0.is_null()
    }
}

unsafe extern "C" fn write(text: Text) -> bool {
    unsafe {
        let shown = text_object(text);
        on_stdout(c"write", shown.0)
    }
}

unsafe extern "C" fn flushed() -> bool {
    unsafe { on_stdout(c"flush", std::ptr::null_mut()) }
}

fn kept_text(text: Text) -> *const c_char {
    CString::new(text.read()).unwrap_or_default().into_raw()
}

unsafe fn export(module: Object, state: *mut State, function: &'static Function) -> c_int {
    unsafe {
        let name = kept_text(function.name);
        let held = Box::into_raw(Box::new(Export { state, function }));
        let own = Owned(py::PyCapsule_New(held.cast(), CAPSULE.as_ptr(), std::ptr::null_mut()));
        let def = Box::into_raw(Box::new(py::MethodDef {
            name,
            called: Some(called),
            flags: py::FAST_WITH_KEYWORDS,
            doc: std::ptr::null(),
        }));
        let own_name = Owned(py::PyObject_GetAttrString(module, c"__name__".as_ptr()));
        let made = Owned(py::PyCMethod_New(def, own.0, own_name.0, std::ptr::null_mut()));
        if made.0.is_null() { -1 } else { py::PyObject_SetAttrString(module, name, made.0) }
    }
}

#[unsafe(no_mangle)]
unsafe extern "C" fn tt_module(state: *mut State, module: &'static Module) -> Object {
    unsafe {
        (*state).writer = Some(write);
        (*state).flusher = Some(flushed);
        (*state).releaser = Some(crate::package_errors::released);
        measure(&mut *state);
        if module.starts.is_some_and(|starts| starts()) {
            left(state);
            return std::ptr::null_mut();
        }
        let nothing = std::ptr::null_mut();
        let def = Box::into_raw(Box::new(py::ModuleDef {
            head: py::ObjectHead { counted: 1, kind: nothing },
            init: nothing,
            index: 0,
            copied: nothing,
            name: kept_text(module.name),
            doc: std::ptr::null(),
            size: -1,
            methods: nothing,
            slots: nothing,
            traverse: nothing,
            clear: nothing,
            free: nothing,
        }));
        let made_module = py::PyModule_Create2(def, py::API);
        if made_module.is_null() {
            return made_module;
        }
        let mut failed = 0;
        for at in 0..module.count {
            failed |= export(made_module, state, &*module.functions.add(at));
        }
        for at in 0..module.kept {
            let value = &*module.values.add(at);
            let object = Owned(made(value.kind, value.start));
            failed |= py::PyObject_SetAttrString(made_module, kept_text(value.name), object.0);
        }
        if failed == 0 {
            return made_module;
        }
        py::Py_DecRef(made_module);
        std::ptr::null_mut()
    }
}
