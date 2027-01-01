use std::ffi::{CStr, CString, c_char, c_int, c_void};

use crate::calls::{Runs, Takes, given_out};
use crate::packages::let_go;
use crate::python as py;
use crate::python::{Object, Owned};
use crate::start::measure;
use crate::state::{Boxed, State, Str, Text};

#[repr(C)]
#[derive(Clone, Copy)]
pub(crate) struct Slot {
    start: *mut i64,
    bits: u64,
}

pub(crate) type Call = unsafe extern "C" fn(*const Slot, *mut Slot) -> bool;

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
pub(crate) struct Function {
    name: Text,
    call: Call,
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
    outside: [Option<Call>; 8],
}

const TEXT: u64 = 4;

pub(crate) type Read<T> = Result<T, ()>;

pub(crate) fn raise<T>(kind: &CStr, text: &str) -> Read<T> {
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

fn bound(state: *mut State, function: &Function, objects: &[Object]) -> Read<Vec<Slot>> {
    let params = function.params();
    let mut slots = Vec::new();
    for (param, object) in params.iter().zip(objects) {
        let made = if object.is_null() { Ok(param.default) } else { read(state, function, param, *object) };
        match made {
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

impl Function {
    fn params(&self) -> &'static [Param] {
        if self.count == 0 { &[] } else { unsafe { std::slice::from_raw_parts(self.params, self.count) } }
    }

    fn takes(&self) -> Vec<Takes> {
        let taken = |param: &Param| Takes {
            name: param.name.read().to_owned(),
            passing: param.passing,
            has_default: param.has_default != 0,
        };
        self.params().iter().map(taken).collect()
    }

    pub(crate) unsafe fn run(&self, state: *mut State, objects: &[Object]) -> Object {
        let Ok(slots) = bound(state, self, objects) else {
            return std::ptr::null_mut();
        };
        let mut into = EMPTY;
        let raised = unsafe {
            measure(&mut *state);
            (self.call)(slots.as_ptr(), &raw mut into)
        };
        ended(state, self.params(), &slots);
        if raised {
            unsafe { left(state) };
            return std::ptr::null_mut();
        }
        let object = made(self.result, into);
        dropped(state, self.result, into);
        object
    }
}

pub(crate) unsafe fn held_call(state: *mut State, held: *mut c_void, args: *const Object) -> Object {
    unsafe {
        let Some(call) = (*state).outside[0] else {
            return std::ptr::null_mut();
        };
        let slots = [address(held), address(args.cast_mut().cast())];
        let mut into = EMPTY;
        measure(&mut *state);
        if call(slots.as_ptr(), &raw mut into) {
            left(state);
            return std::ptr::null_mut();
        }
        std::ptr::with_exposed_provenance_mut(into.bits.try_into().unwrap_or(0))
    }
}

pub(crate) unsafe fn held_end(state: *mut State, held: *mut c_void) {
    unsafe {
        if let Some(end) = (*state).outside[1] {
            let mut into = EMPTY;
            end([address(held)].as_ptr(), &raw mut into);
            let_go(state);
        }
    }
}

pub(crate) unsafe fn held_run(state: *mut State, held: *mut c_void, given: *mut c_void) {
    unsafe {
        if let Some(call) = (*state).outside[0] {
            let mut into = EMPTY;
            call([address(held), address(given)].as_ptr(), &raw mut into);
            let_go(state);
        }
    }
}

pub(crate) unsafe fn outside_run(state: *mut State, at: usize, given: &[*mut c_void]) -> Option<*mut c_void> {
    unsafe {
        let call = (&(*state).outside)[at]?;
        let slots: Vec<Slot> = given.iter().map(|one| address(*one)).collect();
        let mut into = EMPTY;
        measure(&mut *state);
        let raised = call(slots.as_ptr(), &raw mut into);
        (!raised).then(|| std::ptr::with_exposed_provenance_mut(into.bits.try_into().unwrap_or(0)))
    }
}

fn address(of: *mut c_void) -> Slot {
    Slot { bits: of.expose_provenance() as u64, ..EMPTY }
}

unsafe fn shown(state: *mut State, error: &mut Boxed) -> Option<Owned> {
    unsafe {
        let show = (*state).outside[2]?;
        let mut into = EMPTY;
        let raised = show([address(std::ptr::from_mut(error).cast())].as_ptr(), &raw mut into);
        crate::state::forget(&mut *state);
        let made = std::ptr::with_exposed_provenance_mut(into.bits.try_into().unwrap_or(0));
        (!raised).then_some(Owned(made))
    }
}

pub(crate) unsafe fn left(state: *mut State) {
    unsafe {
        let mut error = std::mem::replace(&mut (*state).error, Boxed::NONE);
        let whole = error;
        let object = shown(state, &mut error);
        let origin = object.as_ref().map_or(error.origin(), |made| made.0);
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
        whole.drop(&mut *state);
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

unsafe extern "C" fn write(state: *mut State, text: Text) -> bool {
    unsafe {
        let_go(state);
        let shown = text_object(text);
        on_stdout(c"write", shown.0)
    }
}

unsafe extern "C" fn flushed() -> bool {
    unsafe { on_stdout(c"flush", std::ptr::null_mut()) }
}

pub(crate) fn kept_text(text: Text) -> *const c_char {
    CString::new(text.read()).unwrap_or_default().into_raw()
}

unsafe fn export(module: Object, state: *mut State, function: &'static Function) -> c_int {
    unsafe {
        let name = function.name.read();
        let made = Owned(given_out(state, name, function.takes(), Runs::Plain(function)));
        if made.0.is_null() {
            return -1;
        }
        py::PyObject_SetAttrString(module, kept_text(function.name), made.0)
    }
}

#[unsafe(no_mangle)]
extern "C" fn tt_module_loads(state: &mut State) -> bool {
    state.loads
}

#[unsafe(no_mangle)]
unsafe extern "C" fn tt_module(state: *mut State, module: &'static Module) -> Object {
    unsafe {
        (*state).writer = Some(write);
        (*state).flusher = Some(flushed);
        (*state).releaser = Some(crate::package_errors::released);
        (*state).outside = module.outside;
        measure(&mut *state);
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
        (*state).module = made_module;
        (*state).loads = true;
        let mut failed = 0;
        for at in 0..module.count {
            failed |= export(made_module, state, &*module.functions.add(at));
        }
        for at in 0..module.kept {
            let value = &*module.values.add(at);
            let object = Owned(made(value.kind, value.start));
            failed |= py::PyObject_SetAttrString(made_module, kept_text(value.name), object.0);
        }
        if failed == 0 && module.starts.is_some_and(|starts| starts()) {
            left(state);
            failed = -1;
        }
        (*state).loads = false;
        let_go(state);
        if failed == 0 {
            return made_module;
        }
        py::Py_DecRef(made_module);
        std::ptr::null_mut()
    }
}
