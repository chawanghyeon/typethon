use std::ffi::{c_char, c_int, c_long, c_longlong, c_void};

pub(crate) type Object = *mut c_void;
pub(crate) type Called = unsafe extern "C" fn(Object, *const Object, isize, Object) -> Object;

#[repr(C)]
pub(crate) struct MethodDef {
    pub(crate) name: *const c_char,
    pub(crate) called: Option<Called>,
    pub(crate) flags: c_int,
    pub(crate) doc: *const c_char,
}

#[repr(C)]
pub(crate) struct ObjectHead {
    pub(crate) counted: isize,
    pub(crate) kind: Object,
}

#[repr(C)]
pub(crate) struct ModuleDef {
    pub(crate) head: ObjectHead,
    pub(crate) init: Object,
    pub(crate) index: isize,
    pub(crate) copied: Object,
    pub(crate) name: *const c_char,
    pub(crate) doc: *const c_char,
    pub(crate) size: isize,
    pub(crate) methods: Object,
    pub(crate) slots: Object,
    pub(crate) traverse: Object,
    pub(crate) clear: Object,
    pub(crate) free: Object,
}

pub(crate) const FAST_WITH_KEYWORDS: c_int = 0x80 | 0x02;
pub(crate) const API: c_int = 1013;

unsafe extern "C" {
    pub(crate) fn PyModule_Create2(def: *mut ModuleDef, api: c_int) -> Object;
    pub(crate) fn PyObject_SetAttrString(of: Object, name: *const c_char, value: Object) -> c_int;
    pub(crate) fn PyObject_GetAttrString(of: Object, name: *const c_char) -> Object;
    pub(crate) fn PyCMethod_New(def: *mut MethodDef, own: Object, module: Object, class: Object) -> Object;
    pub(crate) fn PyCapsule_New(held: *mut c_void, name: *const c_char, end: Object) -> Object;
    pub(crate) fn PyCapsule_GetPointer(capsule: Object, name: *const c_char) -> *mut c_void;
    pub(crate) fn PyImport_ImportModule(name: *const c_char) -> Object;
    pub(crate) fn PyErr_Clear();
    pub(crate) fn PyErr_Occurred() -> Object;
    pub(crate) fn PyErr_SetObject(kind: Object, value: Object);
    pub(crate) fn PyErr_SetNone(kind: Object);
    pub(crate) fn PyLong_AsLongLongAndOverflow(of: Object, over: *mut c_int) -> c_longlong;
    pub(crate) fn PyLong_AsDouble(of: Object) -> f64;
    pub(crate) fn PyLong_FromLongLong(value: c_longlong) -> Object;
    pub(crate) fn PyFloat_AsDouble(of: Object) -> f64;
    pub(crate) fn PyFloat_FromDouble(value: f64) -> Object;
    pub(crate) fn PyBool_FromLong(value: c_long) -> Object;
    pub(crate) fn PyUnicode_AsUTF8AndSize(of: Object, size: *mut isize) -> *const c_char;
    pub(crate) fn PyUnicode_FromStringAndSize(start: *const c_char, size: isize) -> Object;
    pub(crate) fn PyUnicode_InternFromString(text: *const c_char) -> Object;
    pub(crate) fn PyObject_CallMethodObjArgs(of: Object, name: Object, ...) -> Object;
    pub(crate) fn PyTuple_Size(of: Object) -> isize;
    pub(crate) fn PyTuple_GetItem(of: Object, at: isize) -> Object;
    pub(crate) fn PySys_GetObject(name: *const c_char) -> Object;
    pub(crate) fn PyType_IsSubtype(one: Object, other: Object) -> c_int;
    pub(crate) fn Py_BuildValue(format: *const c_char, ...) -> Object;
    pub(crate) fn Py_IncRef(of: Object);
    pub(crate) fn Py_DecRef(of: Object);
    pub(crate) static mut PyLong_Type: c_void;
    pub(crate) static mut PyFloat_Type: c_void;
    pub(crate) static mut PyBool_Type: c_void;
    pub(crate) static mut PyUnicode_Type: c_void;
}

pub(crate) struct Owned(pub(crate) Object);

impl Drop for Owned {
    fn drop(&mut self) {
        if !self.0.is_null() {
            unsafe { Py_DecRef(self.0) };
        }
    }
}

pub(crate) fn class_of(of: Object) -> Object {
    unsafe { (*of.cast::<ObjectHead>()).kind }
}

pub(crate) fn is_a(of: Object, class: Object) -> bool {
    let own = class_of(of);
    own == class || unsafe { PyType_IsSubtype(own, class) != 0 }
}
