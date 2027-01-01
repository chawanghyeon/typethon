use std::ffi::{CStr, c_char, c_int, c_void};

use crate::calls::{Runs, given_out, read_takes};
use crate::module::{left, outside_run, raise};
use crate::packages::{given, let_go, nothing, ran};
use crate::python as py;
use crate::python::{Object, ObjectHead, Owned};
use crate::state::{State, Text};
use crate::waits;

#[repr(C)]
struct Frame {
    head: ObjectHead,
    held: *mut c_void,
    owner: Object,
    name: Object,
    state: *mut State,
    runs: bool,
    is_started: bool,
    waits: bool,
}

pub(crate) struct Made<'a> {
    pub(crate) owner: Object,
    pub(crate) name: &'a CStr,
    pub(crate) waits: bool,
}

impl Frame {
    fn word(&self) -> &'static str {
        if self.waits { "coroutine" } else { "generator" }
    }

    fn fails(&self, kind: &CStr, text: &str) -> Object {
        let _ = raise::<()>(kind, &text.replace('@', self.word()));
        std::ptr::null_mut()
    }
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

unsafe fn over(frame: &Frame, thrown: Object) -> Object {
    unsafe {
        if frame.waits {
            return frame.fails(c"RuntimeError", "cannot reuse already awaited coroutine");
        }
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
            return (*frame).fails(c"ValueError", "@ already executing");
        }
        if (*frame).held.is_null() {
            return over(&*frame, thrown);
        }
        if !thrown.is_null() && !(*frame).is_started {
            ended(frame);
            waits::passed((*frame).word(), thrown);
            return std::ptr::null_mut();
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
            let text = "can't send non-None value to a just-started @";
            return (*of.cast::<Frame>()).fails(c"TypeError", text);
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
            return (*frame).fails(c"RuntimeError", "@ ignored GeneratorExit");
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
        let frame = of.cast::<Frame>();
        if (*frame).waits && !(*frame).is_started && !(*frame).held.is_null() {
            waits::never_awaited((*frame).name);
        }
        ended(frame);
        drop(Owned((*frame).name));
        py::PyErr_Restore(class, value, trace);
        py::freed(of);
    }
}

unsafe extern "C" fn awaited(of: Object) -> Object {
    unsafe {
        let frame = &*of.cast::<Frame>();
        if frame.held.is_null() {
            return over(frame, std::ptr::null_mut());
        }
        if frame.is_started {
            return frame.fails(c"RuntimeError", "coroutine is being awaited already");
        }
    }
    given(of)
}

unsafe extern "C" fn shown(of: Object) -> Object {
    unsafe {
        let frame = &*of.cast::<Frame>();
        waits::shown(frame.word(), frame.name, of)
    }
}

const fn member(name: &'static CStr, at: usize) -> py::MemberDef {
    py::MemberDef { name: name.as_ptr(), kind: 16, at: at.cast_signed(), flags: 1, doc: std::ptr::null() }
}

fn class_made(waits: bool) -> Object {
    let method = |name: &'static std::ffi::CStr, called: py::Called| py::MethodDef {
        name: name.as_ptr(),
        called: Some(called),
        flags: py::FAST_WITH_KEYWORDS,
        doc: std::ptr::null(),
    };
    let last = py::MethodDef { name: std::ptr::null(), called: None, flags: 0, doc: std::ptr::null() };
    let methods = Box::new([method(c"send", send), method(c"throw", throw), method(c"close", close), last]);
    let at = std::mem::offset_of!(Frame, name);
    let end = py::MemberDef { name: std::ptr::null::<c_char>(), ..member(c"", 0) };
    let members = Box::new([member(c"__name__", at), member(c"__qualname__", at), end]);
    let slot = |at: c_int, held: *mut c_void| py::TypeSlot { at, held };
    let (begins, name) = if waits {
        (slot(py::TYPE_AWAIT, awaited as *mut c_void), c"typethon.coroutine")
    } else {
        (slot(py::TYPE_ITER, itself as *mut c_void), c"typethon.generator")
    };
    let mut slots = [
        slot(py::TYPE_ENDS, freed as *mut c_void),
        begins,
        slot(py::TYPE_REPR, shown as *mut c_void),
        slot(py::TYPE_MEMBERS, Box::into_raw(members).cast()),
        slot(py::TYPE_NEXT, next as *mut c_void),
        slot(py::TYPE_METHODS, Box::into_raw(methods).cast()),
        slot(0, std::ptr::null_mut()),
    ];
    py::class_made::<Frame>(name, py::TYPE_PLAIN, &mut slots)
}

pub(crate) unsafe fn begun(
    state: *mut State,
    made: Made,
    (make, args): (*mut c_void, *const Object),
) -> Object {
    unsafe {
        let Some(held) = outside_run(state, BEGIN, &[make, args.cast_mut().cast()]) else {
            left(state);
            return std::ptr::null_mut();
        };
        placed(state, made, held)
    }
}

unsafe fn placed(state: *mut State, made: Made, held: *mut c_void) -> Object {
    unsafe {
        let class = if made.waits { &mut (*state).wait_class } else { &mut (*state).frame_class };
        if class.is_null() {
            *class = class_made(made.waits);
        }
        let object = py::PyType_GenericAlloc(*class, 0);
        let frame = object.cast::<Frame>();
        ((*frame).held, (*frame).owner, (*frame).state) = (held, made.owner, state);
        if !made.owner.is_null() {
            given(made.owner);
        }
        (*frame).name = py::PyUnicode_InternFromString(made.name.as_ptr());
        (*frame).waits = made.waits;
        object
    }
}

#[unsafe(no_mangle)]
unsafe extern "C" fn tt_py_frames(state: *mut State, about: Text, make: *mut c_void, waits: bool) -> Object {
    let (name, takes) = read_takes(about);
    ran(state, || unsafe { given_out(state, name, takes, Runs::Frames(make, waits)) })
}

#[unsafe(no_mangle)]
unsafe extern "C" fn tt_py_coroutine(state: *mut State, name: Text, frame: *mut c_void) -> Object {
    let name = std::ffi::CString::new(name.read()).unwrap_or_default();
    let made = Made { owner: std::ptr::null_mut(), name: &name, waits: true };
    ran(state, || unsafe { placed(state, made, frame) })
}
