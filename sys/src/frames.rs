use std::ffi::{c_int, c_void};

use crate::calls::{Runs, given_out, read_takes};
use crate::module::{left, outside_run, raise};
use crate::packages::{given, let_go, nothing, ran};
use crate::python as py;
use crate::python::{Object, ObjectHead, Owned};
use crate::state::{State, Text};

#[repr(C)]
struct Frame {
    head: ObjectHead,
    held: *mut c_void,
    owner: Object,
    state: *mut State,
    runs: bool,
    is_started: bool,
}

pub(crate) const BEGIN: usize = 3;
pub(crate) const STEP: usize = 4;
pub(crate) const ANSWER: usize = 5;
pub(crate) const END: usize = 6;
pub(crate) const LEFT: usize = 7;

unsafe fn ended(frame: *mut Frame) {
    unsafe {
        let held = std::mem::replace(&mut (*frame).held, std::ptr::null_mut());
        if !held.is_null() {
            let state = (*frame).state;
            let _ = outside_run(state, END, &[held]);
            crate::state::forget(&mut *state);
            let_go(state);
            drop(Owned((*frame).owner));
        }
    }
}

unsafe fn stopped(answer: &Owned) {
    unsafe {
        let (none, kind) = (Owned(nothing()), py::PyExc_StopIteration);
        if answer.0 == none.0 {
            py::PyErr_SetNone(kind);
        } else {
            let made = Owned(py::PyObject_Vectorcall(kind, &raw const answer.0, 1, std::ptr::null_mut()));
            py::PyErr_SetObject(kind, made.0);
        }
    }
}

unsafe fn over(thrown: Object) -> Object {
    unsafe {
        if thrown.is_null() {
            py::PyErr_SetNone(py::PyExc_StopIteration);
        } else {
            py::PyErr_SetObject(py::class_of(thrown), thrown);
        }
    }
    std::ptr::null_mut()
}

unsafe fn resumed(frame: *mut Frame, thrown: Object) -> Object {
    unsafe {
        let state = (*frame).state;
        if (*frame).runs {
            let _ = raise::<()>(c"ValueError", "generator already executing");
            return std::ptr::null_mut();
        }
        if (*frame).held.is_null() {
            return over(thrown);
        }
        ((*frame).runs, (*frame).is_started) = (true, true);
        let given = outside_run(state, STEP, &[(*frame).held, thrown]);
        let answer = given.filter(|made| made.is_null());
        let answer = answer.and_then(|_| outside_run(state, ANSWER, &[(*frame).held]));
        if given.is_none() {
            left(state);
        }
        (*frame).runs = false;
        let_go(state);
        if let Some(made) = given.filter(|made| !made.is_null()) {
            return made;
        }
        ended(frame);
        if let Some(answer) = answer {
            stopped(&Owned(answer));
        }
        std::ptr::null_mut()
    }
}

unsafe extern "C" fn itself(of: Object) -> Object {
    given(of)
}

unsafe extern "C" fn next(of: Object) -> Object {
    unsafe { resumed(of.cast(), std::ptr::null_mut()) }
}

unsafe extern "C" fn send(of: Object, args: *const Object, count: isize, _: Object) -> Object {
    unsafe {
        let none = Owned(nothing());
        if count == 1 && *args != none.0 && !(*of.cast::<Frame>()).is_started {
            let _ = raise::<()>(c"TypeError", "can't send non-None value to a just-started generator");
            return std::ptr::null_mut();
        }
        resumed(of.cast(), std::ptr::null_mut())
    }
}

unsafe extern "C" fn throw(of: Object, args: *const Object, count: isize, _: Object) -> Object {
    unsafe {
        let error = *args;
        if py::PyObject_IsInstance(error, py::PyExc_BaseException) == 1 {
            return resumed(of.cast(), error);
        }
        let none = Owned(nothing());
        let value = if count > 1 && *args.add(1) != none.0 { Some(*args.add(1)) } else { None };
        let made = match value {
            Some(value) if py::PyObject_IsInstance(value, error) == 1 => Owned(given(value)),
            Some(value) => Owned(py::PyObject_Vectorcall(error, &raw const value, 1, std::ptr::null_mut())),
            None => Owned(py::PyObject_Vectorcall(error, std::ptr::null(), 0, std::ptr::null_mut())),
        };
        if made.0.is_null() { made.given() } else { resumed(of.cast(), made.0) }
    }
}

unsafe extern "C" fn close(of: Object, _: *const Object, _: isize, _: Object) -> Object {
    unsafe {
        let frame = of.cast::<Frame>();
        if !(*frame).is_started {
            ended(frame);
        }
        if (*frame).held.is_null() {
            return nothing();
        }
        let kind = py::PyExc_GeneratorExit;
        let error = Owned(py::PyObject_Vectorcall(kind, std::ptr::null(), 0, std::ptr::null_mut()));
        let made = Owned(resumed(frame, error.0));
        if !made.0.is_null() {
            let _ = raise::<()>(c"RuntimeError", "generator ignored GeneratorExit");
            return std::ptr::null_mut();
        }
        let passes = [kind, py::PyExc_StopIteration].map(|one| py::PyErr_ExceptionMatches(one));
        if passes == [0, 0] {
            return std::ptr::null_mut();
        }
        py::PyErr_Clear();
        nothing()
    }
}

unsafe extern "C" fn freed(of: Object) {
    unsafe {
        let [class, value, trace] = py::error_taken();
        ended(of.cast());
        py::PyErr_Restore(class, value, trace);
        py::freed(of);
    }
}

fn class_made() -> Object {
    let method = |name: &'static std::ffi::CStr, called: py::Called| py::MethodDef {
        name: name.as_ptr(),
        called: Some(called),
        flags: py::FAST_WITH_KEYWORDS,
        doc: std::ptr::null(),
    };
    let last = py::MethodDef { name: std::ptr::null(), called: None, flags: 0, doc: std::ptr::null() };
    let methods = Box::new([method(c"send", send), method(c"throw", throw), method(c"close", close), last]);
    let slot = |at: c_int, held: *mut c_void| py::TypeSlot { at, held };
    let mut slots = [
        slot(py::TYPE_ENDS, freed as *mut c_void),
        slot(py::TYPE_ITER, itself as *mut c_void),
        slot(py::TYPE_NEXT, next as *mut c_void),
        slot(py::TYPE_METHODS, Box::into_raw(methods).cast()),
        slot(0, std::ptr::null_mut()),
    ];
    py::class_made::<Frame>(c"typethon.generator", py::TYPE_PLAIN, &mut slots)
}

pub(crate) unsafe fn begun(
    state: *mut State,
    own: Object,
    (make, args): (*mut c_void, *const Object),
) -> Object {
    unsafe {
        let Some(held) = outside_run(state, BEGIN, &[make, args.cast_mut().cast()]) else {
            left(state);
            return std::ptr::null_mut();
        };
        if (*state).frame_class.is_null() {
            (*state).frame_class = class_made();
        }
        let made = py::PyType_GenericAlloc((*state).frame_class, 0);
        let frame = made.cast::<Frame>();
        ((*frame).held, (*frame).owner, (*frame).state) = (held, given(own), state);
        made
    }
}

#[unsafe(no_mangle)]
unsafe extern "C" fn tt_py_frames(state: *mut State, about: Text, make: *mut c_void) -> Object {
    let (name, takes) = read_takes(about);
    ran(state, || unsafe { given_out(state, name, takes, Runs::Frames(make)) })
}
