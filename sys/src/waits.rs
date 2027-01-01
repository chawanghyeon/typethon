use std::ffi::{CString, c_void};

use crate::package_errors::restored;
use crate::packages::{attribute, given, nothing, ran, said, wrong};
use crate::python as py;
use crate::python::{Object, Owned};
use crate::state::State;

const DONE: i64 = 0;
const WAITS: i64 = 1;
const RAISED: i64 = -1;

type Awaits = unsafe extern "C" fn(Object) -> Object;

pub(crate) unsafe fn never_awaited(name: Object) {
    unsafe {
        let text = format!("coroutine '{}' was never awaited", said(&Owned(given(name))));
        let text = CString::new(text).unwrap_or_default();
        if py::PyErr_WarnEx(py::PyExc_RuntimeWarning, text.as_ptr(), 1) < 0 {
            py::PyErr_WriteUnraisable(name);
        }
    }
}

fn whole_error() -> [Object; 3] {
    let [mut class, mut value, mut trace] = py::error_taken();
    unsafe { py::PyErr_NormalizeException(&raw mut class, &raw mut value, &raw mut trace) };
    [class, value, trace]
}

pub(crate) unsafe fn passed(word: &str, error: Object) {
    unsafe {
        if !py::is_a(error, py::PyExc_StopIteration) {
            return restored(error);
        }
        let _ = crate::module::raise::<()>(c"RuntimeError", &format!("{word} raised StopIteration"));
        let [class, value, trace] = whole_error();
        py::PyException_SetCause(value, given(error));
        py::PyException_SetContext(value, given(error));
        py::PyErr_Restore(class, value, trace);
    }
}

pub(crate) unsafe fn shown(word: &str, name: Object, of: Object) -> Object {
    let name = said(&Owned(given(name)));
    let text = format!("<{word} object {name} at {of:p}>");
    crate::module::text_made(crate::state::Text { start: text.as_ptr(), long: text.len() })
}

unsafe fn class_name(of: Object) -> String {
    said(&attribute(py::class_of(of), "__name__"))
}

#[unsafe(no_mangle)]
unsafe extern "C" fn tt_py_awaited(state: *mut State, of: Object) -> Object {
    ran(state, || unsafe {
        let begins = py::PyType_GetSlot(py::class_of(of), py::TYPE_AWAIT);
        if begins.is_null() {
            let text = format!("object {} can't be used in 'await' expression", class_name(of));
            return wrong(py::PyExc_TypeError, &text);
        }
        let begins = std::mem::transmute::<*mut c_void, Awaits>(begins);
        let steps = Owned(begins(of));
        if steps.0.is_null() || py::PyIter_Check(steps.0) != 0 {
            return steps.given();
        }
        let text = format!("__await__() returned non-iterator of type '{}'", class_name(steps.0));
        wrong(py::PyExc_TypeError, &text)
    })
}

unsafe fn finished(state: *mut State) -> i64 {
    unsafe {
        if py::PyErr_ExceptionMatches(py::PyExc_StopIteration) == 0 {
            return RAISED;
        }
        let [_class, error, _trace] = whole_error().map(Owned);
        (*state).turn = attribute(error.0, "value").given();
        DONE
    }
}

unsafe fn closed(steps: Object) -> bool {
    unsafe {
        let close = attribute(steps, "close");
        if close.0.is_null() {
            py::PyErr_Clear();
            return true;
        }
        let none = std::ptr::null_mut();
        !Owned(py::PyObject_Vectorcall(close.0, std::ptr::null(), 0, none)).0.is_null()
    }
}

unsafe fn thrown(state: *mut State, steps: Object, error: Owned) -> i64 {
    unsafe {
        let throw = attribute(steps, "throw");
        if py::is_a(error.0, py::PyExc_GeneratorExit) || throw.0.is_null() {
            py::PyErr_Clear();
            if throw.0.is_null() || closed(steps) {
                restored(error.0);
            }
            return RAISED;
        }
        let made = py::PyObject_Vectorcall(throw.0, &raw const error.0, 1, std::ptr::null_mut());
        if made.is_null() {
            return finished(state);
        }
        (*state).turn = made;
        WAITS
    }
}

#[unsafe(no_mangle)]
unsafe extern "C" fn tt_py_step(state: *mut State, steps: Object) -> i64 {
    ran(state, || unsafe {
        let error = Owned(std::mem::replace(&mut (*state).thrown, std::ptr::null_mut()));
        if !error.0.is_null() {
            return thrown(state, steps, error);
        }
        let (none, mut made) = (Owned(nothing()), std::ptr::null_mut());
        let how = py::PyIter_Send(steps, none.0, &raw mut made);
        if how >= 0 {
            (*state).turn = made;
        }
        how.into()
    })
}

#[unsafe(no_mangle)]
unsafe extern "C" fn tt_py_turn(state: &mut State) -> Object {
    std::mem::replace(&mut state.turn, std::ptr::null_mut())
}

#[unsafe(no_mangle)]
unsafe extern "C" fn tt_py_interrupt(state: &mut State, error: Object) -> i64 {
    drop(Owned(std::mem::replace(&mut state.thrown, given(error))));
    0
}
