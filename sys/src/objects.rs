use std::ffi::{c_int, c_void};

use crate::module::held_run;
use crate::packages::{given, ran};
use crate::python as py;
use crate::python::{Object, ObjectHead, Owned, is_a};
use crate::state::State;

#[repr(C)]
struct Holder {
    head: ObjectHead,
    held: *mut c_void,
    class: usize,
    marks: isize,
    is_part: bool,
    state: *mut State,
}

#[derive(Clone, Copy)]
pub(crate) struct Class {
    object: Object,
    ends: *mut c_void,
    way: *mut c_void,
}

const CHANGING: isize = -1;
const LENT: i64 = 0;
const OTHER_CLASS: i64 = 1;
const IN_USE: i64 = 2;
const PART: i64 = 3;
const EMPTY: i64 = 4;

unsafe fn class(state: *mut State, at: usize) -> Class {
    unsafe { (&(*(*state).classes))[at] }
}

unsafe extern "C" fn freed(of: Object) {
    unsafe {
        let holder = of.cast::<Holder>();
        let (held, state) = ((*holder).held, (*holder).state);
        if !held.is_null() {
            held_run(state, class(state, (*holder).class).ends, held);
        }
        let own = py::class_of(of);
        let free = py::PyType_GetSlot(own, py::TYPE_FREE);
        let free = std::mem::transmute::<Object, unsafe extern "C" fn(Object)>(free);
        free(of);
        py::Py_DecRef(own);
    }
}

fn base_made() -> Object {
    let end = py::TypeSlot { at: 0, held: std::ptr::null_mut() };
    let mut slots = [py::TypeSlot { at: py::TYPE_ENDS, held: freed as *mut c_void }, end];
    let mut spec = py::TypeSpec {
        name: c"typethon.Object".as_ptr(),
        size: c_int::try_from(size_of::<Holder>()).unwrap_or(0),
        item: 0,
        flags: py::TYPE_PLAIN | py::TYPE_IS_BASE,
        slots: slots.as_mut_ptr(),
    };
    unsafe { py::PyType_FromSpec(&raw mut spec) }
}

#[unsafe(no_mangle)]
unsafe extern "C" fn tt_py_base(state: *mut State) -> Object {
    ran(state, base_made)
}

#[unsafe(no_mangle)]
unsafe extern "C" fn tt_py_method(_: *mut State, of: Object) -> Object {
    unsafe { py::PyInstanceMethod_New(of) }
}

#[unsafe(no_mangle)]
unsafe extern "C" fn tt_py_class_put(state: *mut State, at: usize, of: Object, ends: *mut c_void) -> i64 {
    unsafe { put(state, at, Class { object: given(of), ends, way: std::ptr::null_mut() }) };
    0
}

#[unsafe(no_mangle)]
unsafe extern "C" fn tt_py_error_put(state: *mut State, at: usize, of: Object, way: *mut c_void) -> i64 {
    unsafe {
        put(state, at, Class { object: given(of), ends: std::ptr::null_mut(), way });
        if (*state).raised.is_null() {
            (*state).raised = Box::into_raw(Box::default());
        }
        (*(*state).raised).push(at);
    }
    0
}

unsafe fn raised(state: *const State) -> &'static [usize] {
    unsafe { if (*state).raised.is_null() { &[] } else { &*(*state).raised } }
}

#[unsafe(no_mangle)]
unsafe extern "C" fn tt_py_error_at(state: *const State, back: usize) -> i64 {
    let all = unsafe { raised(state) };
    all.iter().rev().nth(back).map_or(-1, |at| at.cast_signed() as i64)
}

#[unsafe(no_mangle)]
unsafe extern "C" fn tt_py_error_kind(state: *mut State, of: Object) -> i64 {
    unsafe {
        let fits = |at: &&usize| is_a(of, class(state, **at).object);
        raised(state).iter().rev().find(fits).map_or(-1, |at| at.cast_signed() as i64)
    }
}

#[unsafe(no_mangle)]
unsafe extern "C" fn tt_py_error_way(state: *mut State, at: usize) -> *mut c_void {
    unsafe { class(state, at).way }
}

unsafe fn put(state: *mut State, at: usize, of: Class) {
    let classes = unsafe {
        if (*state).classes.is_null() {
            (*state).classes = Box::into_raw(Box::default());
        }
        &mut *(*state).classes
    };
    let nothing = std::ptr::null_mut();
    let none = Class { object: nothing, ends: nothing, way: nothing };
    classes.resize(classes.len().max(at + 1), none);
    classes[at] = of;
}

#[unsafe(no_mangle)]
unsafe extern "C" fn tt_py_class_at(state: *mut State, at: usize) -> Object {
    given(unsafe { class(state, at).object })
}

#[unsafe(no_mangle)]
unsafe extern "C" fn tt_py_hold(state: *mut State, at: usize, held: *mut c_void, is_part: bool) -> Object {
    unsafe {
        let made = py::PyType_GenericAlloc(class(state, at).object, 0);
        if !made.is_null() {
            let holder = made.cast::<Holder>();
            (*holder).held = held;
            (*holder).class = at;
            (*holder).is_part = is_part;
            (*holder).state = state;
        }
        made
    }
}

#[unsafe(no_mangle)]
unsafe extern "C" fn tt_py_start(state: *mut State, of: Object, at: usize, held: *mut c_void) -> i64 {
    unsafe {
        let known = class(state, at);
        let holder = of.cast::<Holder>();
        if !is_a(of, known.object) {
            return OTHER_CLASS;
        }
        if (*holder).marks != 0 {
            return IN_USE;
        }
        let before = std::mem::replace(&mut (*holder).held, held);
        (*holder).class = at;
        (*holder).state = state;
        if !before.is_null() {
            held_run(state, known.ends, before);
        }
    }
    LENT
}

#[unsafe(no_mangle)]
unsafe extern "C" fn tt_py_class_known(state: *mut State, at: usize) -> bool {
    unsafe {
        let classes = (*state).classes;
        !classes.is_null() && (&*classes).get(at).is_some_and(|one| !one.object.is_null())
    }
}

#[unsafe(no_mangle)]
unsafe extern "C" fn tt_py_is_held(state: *mut State, of: Object, at: usize) -> bool {
    is_a(of, unsafe { class(state, at).object })
}

#[unsafe(no_mangle)]
unsafe extern "C" fn tt_py_lend(state: *mut State, of: Object, at: usize, changes: bool) -> i64 {
    unsafe {
        let holder = of.cast::<Holder>();
        if !is_a(of, class(state, at).object) {
            return OTHER_CLASS;
        }
        if (*holder).held.is_null() {
            return EMPTY;
        }
        if changes && (*holder).is_part {
            return PART;
        }
        let marks = (*holder).marks;
        if marks == CHANGING || (changes && marks != 0) {
            return IN_USE;
        }
        (*holder).marks = if changes { CHANGING } else { marks + 1 };
        LENT
    }
}

#[unsafe(no_mangle)]
unsafe extern "C" fn tt_py_lent(_: *mut State, of: Object) -> *mut c_void {
    unsafe { (*of.cast::<Holder>()).held }
}

#[unsafe(no_mangle)]
unsafe extern "C" fn tt_py_give_back(_: *mut State, of: Object) -> i64 {
    unsafe {
        let marks = &mut (*of.cast::<Holder>()).marks;
        *marks = if *marks == CHANGING { 0 } else { *marks - 1 };
        drop(Owned(of));
    }
    LENT
}

#[unsafe(no_mangle)]
unsafe extern "C" fn tt_py_address(_: *mut State, at: *mut c_void) -> *mut c_void {
    at
}
