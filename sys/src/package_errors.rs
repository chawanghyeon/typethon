use std::ffi::c_void;

use crate::packages::{attribute, ran, said, shown_or, tt_py_end};
use crate::python as py;
use crate::python::{Object, Owned};
use crate::state::{State, Str};

#[unsafe(no_mangle)]
unsafe extern "C" fn tt_py_raised(_: *mut State) -> Object {
    let (mut class, mut value, mut trace) =
        (std::ptr::null_mut(), std::ptr::null_mut(), std::ptr::null_mut());
    unsafe {
        py::PyErr_Fetch(&raw mut class, &raw mut value, &raw mut trace);
        py::PyErr_NormalizeException(&raw mut class, &raw mut value, &raw mut trace);
        let (_class, trace) = (Owned(class), Owned(trace));
        if !trace.0.is_null() {
            py::PyException_SetTraceback(value, trace.0);
        }
    }
    value
}

#[unsafe(no_mangle)]
unsafe extern "C" fn tt_py_error_class(state: &mut State, error: Object, at: i64) -> Str {
    let lines = attribute(py::class_of(error), "__mro__");
    let at = isize::try_from(at).unwrap_or(0);
    unsafe {
        if at >= py::PyTuple_Size(lines.0) {
            return Str::new(state, "BaseException");
        }
        let class = py::PyTuple_GetItem(lines.0, at);
        let is_builtin = said(&attribute(class, "__module__")) == "builtins";
        let name = if is_builtin { said(&attribute(class, "__name__")) } else { String::new() };
        Str::new(state, &name)
    }
}

#[unsafe(no_mangle)]
unsafe extern "C" fn tt_py_error_text(state: *mut State, error: Object, is_args: bool) -> Str {
    let text = ran(state, || {
        if is_args {
            let args = attribute(error, "args");
            said(&Owned(unsafe { py::PyObject_Repr(args.0) }))
        } else {
            shown_or(error, "<exception str() failed>")
        }
    });
    Str::new(unsafe { &mut *state }, &text)
}

pub(crate) unsafe extern "C" fn released(state: *mut State, origin: *mut c_void) {
    unsafe { tt_py_end(state, origin) };
}

pub(crate) unsafe fn restored(origin: Object) {
    unsafe {
        let class = py::class_of(origin);
        py::Py_IncRef(class);
        py::Py_IncRef(origin);
        py::PyErr_Restore(class, origin, py::PyException_GetTraceback(origin));
    }
}
