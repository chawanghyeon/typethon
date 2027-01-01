use std::ffi::c_int;

use crate::module::{text_made, text_of};
use crate::packages::{attribute, nothing, ran, said};
use crate::python as py;
use crate::python::{Object, Owned};
use crate::state::{State, Str, Text};

const NONE: i64 = 0;
const INT: i64 = 1;
const FLOAT: i64 = 2;
const BOOL: i64 = 3;
const STR: i64 = 4;
const LIST: i64 = 5;
const TUPLE: i64 = 6;
const DICT: i64 = 7;
const SET: i64 = 8;
const FROZENSET: i64 = 9;
const BYTES: i64 = 10;
const BIG: i64 = 11;
const BROKEN_TEXT: i64 = 12;
const COUNTS: i64 = 13;
const OTHER: i64 = 14;

#[unsafe(no_mangle)]
unsafe extern "C" fn tt_py_kind(_: *mut State, of: Object) -> i64 {
    let is = |class: Object| py::is_a(of, class);
    unsafe {
        if of == Owned(nothing()).0 {
            NONE
        } else if is(&raw mut py::PyBool_Type) {
            BOOL
        } else if is(&raw mut py::PyLong_Type) {
            let mut over = 0;
            py::PyLong_AsLongLongAndOverflow(of, &raw mut over);
            if over == 0 { INT } else { BIG }
        } else if is(&raw mut py::PyFloat_Type) {
            FLOAT
        } else if is(&raw mut py::PyUnicode_Type) {
            if text_of(of).is_ok() {
                STR
            } else {
                py::PyErr_Clear();
                BROKEN_TEXT
            }
        } else {
            holder(of)
        }
    }
}

fn holder(of: Object) -> i64 {
    let classes = [
        (&raw mut py::PyList_Type, LIST),
        (&raw mut py::PyTuple_Type, TUPLE),
        (&raw mut py::PyDict_Type, DICT),
        (&raw mut py::PySet_Type, SET),
        (&raw mut py::PyFrozenSet_Type, FROZENSET),
        (&raw mut py::PyBytes_Type, BYTES),
    ];
    let known = classes.iter().find(|(class, _)| py::is_a(of, *class));
    let counts = || if unsafe { py::PyIndex_Check(of) } != 0 { COUNTS } else { OTHER };
    known.map_or_else(counts, |(_, kind)| *kind)
}

#[unsafe(no_mangle)]
unsafe extern "C" fn tt_py_whole(_: *mut State, of: Object) -> i64 {
    let mut over = 0;
    unsafe { py::PyLong_AsLongLongAndOverflow(of, &raw mut over) }
}

#[unsafe(no_mangle)]
unsafe extern "C" fn tt_py_number(_: *mut State, of: Object) -> f64 {
    unsafe { py::PyFloat_AsDouble(of) }
}

#[unsafe(no_mangle)]
unsafe extern "C" fn tt_py_text(state: &mut State, of: Object) -> Str {
    let text = unsafe { text_of(of) };
    Str::new(state, text.map_or("", Text::read))
}

#[unsafe(no_mangle)]
unsafe extern "C" fn tt_py_class(state: &mut State, of: Object) -> Str {
    let class = py::class_of(of);
    let (home, name) = (said(&attribute(class, "__module__")), said(&attribute(class, "__qualname__")));
    let whole = if home.is_empty() || home == "builtins" { name } else { format!("{home}.{name}") };
    Str::new(state, &whole)
}

#[unsafe(no_mangle)]
unsafe extern "C" fn tt_py_of_none(_: *mut State) -> Object {
    nothing()
}

#[unsafe(no_mangle)]
unsafe extern "C" fn tt_py_of_bool(_: *mut State, value: bool) -> Object {
    unsafe { py::PyBool_FromLong(value.into()) }
}

#[unsafe(no_mangle)]
unsafe extern "C" fn tt_py_of_int(_: *mut State, value: i64) -> Object {
    unsafe { py::PyLong_FromLongLong(value) }
}

#[unsafe(no_mangle)]
unsafe extern "C" fn tt_py_of_float(_: *mut State, value: f64) -> Object {
    unsafe { py::PyFloat_FromDouble(value) }
}

#[unsafe(no_mangle)]
unsafe extern "C" fn tt_py_of_str(_: *mut State, start: *const u8, long: usize) -> Object {
    text_made(Text { start, long })
}

#[unsafe(no_mangle)]
unsafe extern "C" fn tt_py_of_bytes(_: *mut State, start: *const u8, long: usize) -> Object {
    unsafe { py::PyBytes_FromStringAndSize(start.cast(), long.cast_signed()) }
}

#[unsafe(no_mangle)]
unsafe extern "C" fn tt_py_bytes(state: &mut State, of: Object) -> Str {
    let (mut start, mut long) = (std::ptr::null_mut(), 0);
    unsafe {
        py::PyBytes_AsStringAndSize(of, &raw mut start, &raw mut long);
        Str::held(state, std::slice::from_raw_parts(start.cast(), long.unsigned_abs()))
    }
}

#[unsafe(no_mangle)]
unsafe extern "C" fn tt_py_of_many(state: *mut State, kind: i64, items: *const Object, count: i64) -> Object {
    let count = isize::try_from(count).unwrap_or(0);
    ran(state, || unsafe {
        let fill = |made: Object, put: unsafe extern "C" fn(Object, isize, Object) -> c_int| {
            for at in 0..count {
                let item = *items.offset(at);
                py::Py_IncRef(item);
                put(made, at, item);
            }
            made
        };
        if kind == LIST {
            return fill(py::PyList_New(count), py::PyList_SetItem);
        }
        let whole = fill(py::PyTuple_New(count), py::PyTuple_SetItem);
        match kind {
            SET => py::PySet_New(Owned(whole).0),
            FROZENSET => py::PyFrozenSet_New(Owned(whole).0),
            _ => whole,
        }
    })
}

#[unsafe(no_mangle)]
unsafe extern "C" fn tt_py_of_table(
    state: *mut State,
    keys: *const Object,
    items: *const Object,
    count: i64,
) -> Object {
    ran(state, || unsafe {
        let made = Owned(py::PyDict_New());
        for at in 0..usize::try_from(count).unwrap_or(0) {
            if py::PyDict_SetItem(made.0, *keys.add(at), *items.add(at)) != 0 {
                return std::ptr::null_mut();
            }
        }
        made.given()
    })
}

#[unsafe(no_mangle)]
unsafe extern "C" fn tt_py_rows(_: *mut State, of: Object) -> Object {
    unsafe {
        if py::is_a(of, &raw mut py::PyDict_Type) { py::PyDict_Items(of) } else { py::PySequence_Tuple(of) }
    }
}

#[unsafe(no_mangle)]
unsafe extern "C" fn tt_py_at(_: *mut State, of: Object, at: i64) -> Object {
    unsafe { py::PySequence_GetItem(of, isize::try_from(at).unwrap_or(0)) }
}
