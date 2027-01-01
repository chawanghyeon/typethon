use std::ffi::{CString, c_int};

use crate::module::{text_made, text_of};
use crate::python as py;
use crate::python::{Object, Owned};
use crate::start::measure;
use crate::state::{Boxed, State, Text};

type Two = unsafe extern "C" fn(Object, Object) -> Object;

const PLAIN: [Two; 12] = [
    py::PyNumber_Add,
    py::PyNumber_Subtract,
    py::PyNumber_Multiply,
    py::PyNumber_MatrixMultiply,
    py::PyNumber_TrueDivide,
    py::PyNumber_FloorDivide,
    py::PyNumber_Remainder,
    py::PyNumber_Lshift,
    py::PyNumber_Rshift,
    py::PyNumber_And,
    py::PyNumber_Or,
    py::PyNumber_Xor,
];

const CHANGING: [Two; 12] = [
    py::PyNumber_InPlaceAdd,
    py::PyNumber_InPlaceSubtract,
    py::PyNumber_InPlaceMultiply,
    py::PyNumber_InPlaceMatrixMultiply,
    py::PyNumber_InPlaceTrueDivide,
    py::PyNumber_InPlaceFloorDivide,
    py::PyNumber_InPlaceRemainder,
    py::PyNumber_InPlaceLshift,
    py::PyNumber_InPlaceRshift,
    py::PyNumber_InPlaceAnd,
    py::PyNumber_InPlaceOr,
    py::PyNumber_InPlaceXor,
];

const ENDED: i64 = -1;

pub(crate) fn let_go(state: *mut State) {
    unsafe {
        while !(*state).ending.is_null() {
            let all = Box::from_raw(std::mem::replace(&mut (*state).ending, std::ptr::null_mut()));
            let error: Boxed = std::mem::replace(&mut (*state).error, Boxed::NONE);
            all.into_iter().for_each(|one| py::Py_DecRef(one));
            (*state).error = error;
        }
        measure(&mut *state);
    }
}

pub(crate) fn ran<T>(state: *mut State, run: impl FnOnce() -> T) -> T {
    let_go(state);
    let answer = run();
    measure(unsafe { &mut *state });
    answer
}

pub(crate) fn named(text: Text) -> Owned {
    Owned(text_made(text))
}

pub(crate) fn nothing() -> Object {
    unsafe { py::Py_BuildValue(c"".as_ptr()) }
}

pub(crate) fn given(of: Object) -> Object {
    unsafe { py::Py_IncRef(of) };
    of
}

pub(crate) fn wrong(class: Object, text: &str) -> Object {
    let text = named(Text { start: text.as_ptr(), long: text.len() });
    unsafe { py::PyErr_SetObject(class, text.0) };
    std::ptr::null_mut()
}

pub(crate) fn attribute(of: Object, name: &str) -> Owned {
    let name = CString::new(name).unwrap_or_default();
    unsafe { Owned(py::PyObject_GetAttrString(of, name.as_ptr())) }
}

pub(crate) fn said(of: &Owned) -> String {
    let text = if of.0.is_null() { Err(()) } else { unsafe { text_of(of.0) } };
    text.map_or_else(
        |()| {
            unsafe { py::PyErr_Clear() };
            String::new()
        },
        |text| text.read().to_owned(),
    )
}

pub(crate) fn shown_or(of: Object, otherwise: &str) -> String {
    let shown = Owned(unsafe { py::PyObject_Str(of) });
    if shown.0.is_null() {
        unsafe { py::PyErr_Clear() };
        return otherwise.to_owned();
    }
    said(&shown)
}

fn imported(name: &str) -> Object {
    let Ok(name) = CString::new(name) else {
        return std::ptr::null_mut();
    };
    unsafe { py::PyImport_ImportModule(name.as_ptr()) }
}

#[unsafe(no_mangle)]
unsafe extern "C" fn tt_py_import(state: *mut State, start: *const u8, long: usize) -> Object {
    ran(state, || imported(Text { start, long }.read()))
}

#[unsafe(no_mangle)]
unsafe extern "C" fn tt_py_part(state: *mut State, home: Object, start: *const u8, long: usize) -> Object {
    ran(state, || unsafe {
        let name = Text { start, long };
        let found = py::PyObject_GetAttr(home, named(name).0);
        if !found.is_null() || py::PyErr_ExceptionMatches(py::PyExc_AttributeError) == 0 {
            return found;
        }
        py::PyErr_Clear();
        let module = said(&attribute(home, "__name__"));
        let found = imported(&format!("{module}.{}", name.read()));
        if !found.is_null() || py::PyErr_ExceptionMatches(py::PyExc_ImportError) == 0 {
            return found;
        }
        py::PyErr_Clear();
        let file = said(&attribute(home, "__file__"));
        let file = if file.is_empty() { "unknown location".to_owned() } else { file };
        let text = format!("cannot import name '{}' from '{module}' ({file})", name.read());
        wrong(py::PyExc_ImportError, &text)
    })
}

#[unsafe(no_mangle)]
unsafe extern "C" fn tt_py_read(state: *mut State, of: Object, start: *const u8, long: usize) -> Object {
    ran(state, || unsafe { py::PyObject_GetAttr(of, named(Text { start, long }).0) })
}

#[unsafe(no_mangle)]
unsafe extern "C" fn tt_py_write(
    state: *mut State,
    of: Object,
    start: *const u8,
    long: usize,
    value: Object,
) -> i64 {
    ran(state, || i64::from(unsafe { py::PyObject_SetAttr(of, named(Text { start, long }).0, value) }))
}

fn keywords(names: Text) -> Owned {
    let names = names.read();
    if names.is_empty() {
        return Owned(std::ptr::null_mut());
    }
    let all: Vec<&str> = names.split_terminator('\0').collect();
    unsafe {
        let tuple = py::PyTuple_New(all.len().cast_signed());
        for (at, name) in all.iter().enumerate() {
            let name = text_made(Text { start: name.as_ptr(), long: name.len() });
            py::PyTuple_SetItem(tuple, at.cast_signed(), name);
        }
        Owned(tuple)
    }
}

#[unsafe(no_mangle)]
unsafe extern "C" fn tt_py_call(
    state: *mut State,
    of: Object,
    args: *const Object,
    count: i64,
    names: Text,
) -> Object {
    ran(state, || unsafe {
        let names = keywords(names);
        let named = if names.0.is_null() { 0 } else { py::PyTuple_Size(names.0).unsigned_abs() };
        py::PyObject_Vectorcall(of, args, usize::try_from(count).unwrap_or(0) - named, names.0)
    })
}

#[unsafe(no_mangle)]
unsafe extern "C" fn tt_py_call_spread(
    state: *mut State,
    of: Object,
    args: *const Object,
    count: i64,
    marks: Text,
) -> Object {
    let marks = marks.read().split_terminator('\0');
    ran(state, || unsafe {
        let (list, table) = (Owned(py::PyList_New(0)), Owned(py::PyDict_New()));
        for (at, mark) in (0..count).zip(marks) {
            let given = *args.offset(at.try_into().unwrap_or(0));
            let failed = match mark {
                "" => py::PyList_Append(list.0, given) != 0,
                "*" => Owned(py::PySequence_InPlaceConcat(list.0, given)).0.is_null(),
                "**" => !merged(table.0, given),
                name => !put_once(table.0, text_made(Text { start: name.as_ptr(), long: name.len() }), given),
            };
            if failed {
                return std::ptr::null_mut();
            }
        }
        py::PyObject_Call(of, Owned(py::PySequence_Tuple(list.0)).0, table.0)
    })
}

unsafe fn merged(table: Object, given: Object) -> bool {
    unsafe {
        let rows = Owned(py::PyMapping_Items(given));
        if rows.0.is_null() {
            return false;
        }
        (0..py::PyObject_Size(rows.0)).all(|at| {
            let row = Owned(py::PySequence_GetItem(rows.0, at));
            let value = Owned(py::PySequence_GetItem(row.0, 1));
            put_once(table, py::PySequence_GetItem(row.0, 0), value.0)
        })
    }
}

unsafe fn put_once(table: Object, name: Object, value: Object) -> bool {
    let name = Owned(name);
    unsafe {
        if py::PySequence_Contains(table, name.0) == 0 {
            return py::PyDict_SetItem(table, name.0, value) == 0;
        }
        if py::PyErr_Occurred().is_null() {
            let text = format!("got multiple values for keyword argument '{}'", shown_or(name.0, "?"));
            wrong(py::PyExc_TypeError, &text);
        }
        false
    }
}

#[unsafe(no_mangle)]
unsafe extern "C" fn tt_py_item(state: *mut State, of: Object, key: Object) -> Object {
    ran(state, || unsafe { py::PyObject_GetItem(of, key) })
}

#[unsafe(no_mangle)]
unsafe extern "C" fn tt_py_put(state: *mut State, of: Object, key: Object, value: Object) -> i64 {
    ran(state, || i64::from(unsafe { py::PyObject_SetItem(of, key, value) }))
}

#[unsafe(no_mangle)]
unsafe extern "C" fn tt_py_delete(state: *mut State, of: Object, key: Object) -> i64 {
    ran(state, || i64::from(unsafe { py::PyObject_DelItem(of, key) }))
}

#[unsafe(no_mangle)]
unsafe extern "C" fn tt_py_slice(_: *mut State, first: Object, last: Object, step: Object) -> Object {
    unsafe { py::PySlice_New(first, last, step) }
}

#[unsafe(no_mangle)]
unsafe extern "C" fn tt_py_two(
    state: *mut State,
    op: i64,
    changes: bool,
    one: Object,
    other: Object,
) -> Object {
    let table = if changes { &CHANGING } else { &PLAIN };
    let known = usize::try_from(op).ok().and_then(|op| table.get(op));
    ran(state, || unsafe {
        match known {
            Some(run) => run(one, other),
            None => py::PyNumber_Power(one, other, Owned(nothing()).0),
        }
    })
}

#[unsafe(no_mangle)]
unsafe extern "C" fn tt_py_one(state: *mut State, op: i64, of: Object) -> Object {
    ran(state, || unsafe {
        match op {
            0 => py::PyNumber_Negative(of),
            1 => py::PyNumber_Positive(of),
            2 => py::PyNumber_Invert(of),
            3 => py::PyNumber_Absolute(of),
            4 => py::PyNumber_Long(of),
            5 => py::PyNumber_Float(of),
            6 => py::PyObject_Str(of),
            7 => py::PyObject_Repr(of),
            8 => py::PyObject_GetIter(of),
            9 => py::PyNumber_Index(of),
            10 => given(py::class_of(of)),
            _ => py::PySequence_Tuple(of),
        }
    })
}

#[unsafe(no_mangle)]
unsafe extern "C" fn tt_py_compare(state: *mut State, op: i64, one: Object, other: Object) -> Object {
    ran(state, || unsafe { py::PyObject_RichCompare(one, other, c_int::try_from(op).unwrap_or(0)) })
}

#[unsafe(no_mangle)]
unsafe extern "C" fn tt_py_calls(_: *mut State, of: Object) -> bool {
    unsafe { py::PyCallable_Check(of) != 0 }
}

#[unsafe(no_mangle)]
unsafe extern "C" fn tt_py_truth(state: *mut State, of: Object) -> i64 {
    ran(state, || i64::from(unsafe { py::PyObject_IsTrue(of) }))
}

#[unsafe(no_mangle)]
unsafe extern "C" fn tt_py_holds(state: *mut State, of: Object, item: Object) -> i64 {
    ran(state, || i64::from(unsafe { py::PySequence_Contains(of, item) }))
}

#[unsafe(no_mangle)]
unsafe extern "C" fn tt_py_size(state: *mut State, of: Object) -> i64 {
    ran(state, || unsafe { py::PyObject_Size(of) } as i64)
}

#[unsafe(no_mangle)]
unsafe extern "C" fn tt_py_is_a(state: *mut State, of: Object, class: Object) -> i64 {
    ran(state, || i64::from(unsafe { py::PyObject_IsInstance(of, class) }))
}

#[unsafe(no_mangle)]
unsafe extern "C" fn tt_py_find(state: *mut State, of: Object, name: Object) -> i64 {
    ran(state, || unsafe {
        let found = py::PyObject_GetAttr(of, name);
        if !found.is_null() || py::PyErr_ExceptionMatches(py::PyExc_AttributeError) == 0 {
            return found as i64;
        }
        py::PyErr_Clear();
        ENDED
    })
}

#[unsafe(no_mangle)]
unsafe extern "C" fn tt_py_next(state: *mut State, of: Object) -> i64 {
    ran(state, || unsafe {
        let item = py::PyIter_Next(of);
        if item.is_null() && py::PyErr_Occurred().is_null() { ENDED } else { item as i64 }
    })
}

#[unsafe(no_mangle)]
unsafe extern "C" fn tt_py_format(state: *mut State, of: Object, start: *const u8, long: usize) -> Object {
    ran(state, || unsafe { py::PyObject_Format(of, named(Text { start, long }).0) })
}

#[unsafe(no_mangle)]
unsafe extern "C" fn tt_py_share(_: *mut State, of: Object) -> Object {
    given(of)
}

#[unsafe(no_mangle)]
pub(crate) unsafe extern "C" fn tt_py_end(state: *mut State, of: Object) -> i64 {
    unsafe {
        if !py::is_last(of) {
            py::Py_DecRef(of);
            return 0;
        }
        if (*state).ending.is_null() {
            (*state).ending = Box::into_raw(Box::default());
        }
        (*(*state).ending).push(of);
    }
    0
}
