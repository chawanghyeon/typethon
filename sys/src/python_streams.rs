use std::ffi::{CStr, c_void};

use crate::module::{text_object, text_of};
use crate::packages::{let_go, nothing};
use crate::python as py;
use crate::python::{Object, Owned};
use crate::state::{State, Text};

pub(crate) fn join(state: &mut State) {
    state.writer = Some(write);
    state.flusher = Some(flushed);
    state.teller = Some(tell);
    state.reader = Some(read);
    state.args = Some(args);
}

unsafe fn called(stream: &CStr, method: &CStr, given: Object) -> Option<Owned> {
    unsafe {
        let stream = py::PySys_GetObject(stream.as_ptr());
        if stream.is_null() || stream == Owned(nothing()).0 {
            return None;
        }
        py::Py_IncRef(stream);
        let stream = Owned(stream);
        let name = Owned(py::PyUnicode_InternFromString(method.as_ptr()));
        let end = std::ptr::null_mut::<c_void>();
        Some(Owned(py::PyObject_CallMethodObjArgs(stream.0, name.0, given, end)))
    }
}

unsafe fn wrote(state: *mut State, stream: &CStr, text: Text) -> bool {
    let_go(state);
    let shown = text_object(text);
    unsafe { called(stream, c"write", shown.0) }.is_some_and(|done| done.0.is_null())
}

unsafe extern "C" fn write(state: *mut State, text: Text) -> bool {
    unsafe { wrote(state, c"stdout", text) }
}

unsafe extern "C" fn tell(state: *mut State, text: Text) -> bool {
    unsafe { wrote(state, c"stderr", text) }
}

unsafe extern "C" fn flushed() -> bool {
    unsafe { called(c"stdout", c"flush", std::ptr::null_mut()) }.is_some_and(|done| done.0.is_null())
}

unsafe extern "C" fn read(state: *mut State) -> bool {
    let_go(state);
    let Some(line) = (unsafe { called(c"stdin", c"readline", std::ptr::null_mut()) }) else {
        return false;
    };
    let text = if line.0.is_null() { Err(()) } else { unsafe { text_of(line.0) } };
    text.map(|text| crate::streams::ahead(unsafe { &mut *state }).given(text.bytes())).is_err()
}

fn args() -> Vec<String> {
    let mut found = Vec::new();
    unsafe {
        let args = py::PySys_GetObject(c"argv".as_ptr());
        let count = if args.is_null() { 0 } else { py::PyObject_Size(args) };
        for at in 0..count {
            let one = Owned(py::PySequence_GetItem(args, at));
            found.extend(text_of(one.0).map(|text| text.read().to_owned()));
        }
        py::PyErr_Clear();
    }
    found
}
