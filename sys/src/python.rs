use std::ffi::{CStr, c_char, c_int, c_long, c_longlong, c_uint, c_void};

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

#[repr(C)]
pub(crate) struct MemberDef {
    pub(crate) name: *const c_char,
    pub(crate) kind: c_int,
    pub(crate) at: isize,
    pub(crate) flags: c_int,
    pub(crate) doc: *const c_char,
}

#[repr(C)]
pub(crate) struct TypeSlot {
    pub(crate) at: c_int,
    pub(crate) held: *mut c_void,
}

#[repr(C)]
pub(crate) struct TypeSpec {
    pub(crate) name: *const c_char,
    pub(crate) size: c_int,
    pub(crate) item: c_int,
    pub(crate) flags: c_uint,
    pub(crate) slots: *mut TypeSlot,
}

pub(crate) const TYPE_ENDS: c_int = 52;
pub(crate) const TYPE_ITER: c_int = 62;
pub(crate) const TYPE_NEXT: c_int = 63;
pub(crate) const TYPE_METHODS: c_int = 64;
pub(crate) const TYPE_FREE: c_int = 74;
pub(crate) const TYPE_REPR: c_int = 66;
pub(crate) const TYPE_MEMBERS: c_int = 72;
pub(crate) const TYPE_AWAIT: c_int = 77;
pub(crate) const TYPE_PLAIN: c_uint = 1 << 18;
pub(crate) const TYPE_IS_BASE: c_uint = 1 << 10;
pub(crate) const FAST_WITH_KEYWORDS: c_int = 0x80 | 0x02;
pub(crate) const API: c_int = 1013;

unsafe extern "C" {
    pub(crate) fn PyModule_Create2(def: *mut ModuleDef, api: c_int) -> Object;
    pub(crate) fn PyObject_SetAttrString(of: Object, name: *const c_char, value: Object) -> c_int;
    pub(crate) fn PyObject_GetAttrString(of: Object, name: *const c_char) -> Object;
    pub(crate) fn PyCMethod_New(def: *mut MethodDef, own: Object, module: Object, class: Object) -> Object;
    pub(crate) fn PyType_FromSpec(spec: *mut TypeSpec) -> Object;
    pub(crate) fn PyType_GetSlot(of: Object, at: c_int) -> *mut c_void;
    pub(crate) fn PyType_GenericAlloc(of: Object, count: isize) -> Object;
    pub(crate) fn PyInstanceMethod_New(of: Object) -> Object;
    pub(crate) fn PyCapsule_New(
        held: *mut c_void,
        name: *const c_char,
        end: Option<unsafe extern "C" fn(Object)>,
    ) -> Object;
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
    pub(crate) fn PyBytes_AsStringAndSize(of: Object, start: *mut *mut c_char, size: *mut isize) -> c_int;
    pub(crate) fn PyBytes_FromStringAndSize(start: *const c_char, size: isize) -> Object;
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
    pub(crate) fn PyObject_GetAttr(of: Object, name: Object) -> Object;
    pub(crate) fn PyObject_SetAttr(of: Object, name: Object, value: Object) -> c_int;
    pub(crate) fn PyObject_GetItem(of: Object, key: Object) -> Object;
    pub(crate) fn PyObject_SetItem(of: Object, key: Object, value: Object) -> c_int;
    pub(crate) fn PyObject_DelItem(of: Object, key: Object) -> c_int;
    pub(crate) fn PyObject_Vectorcall(of: Object, args: *const Object, count: usize, names: Object)
    -> Object;
    pub(crate) fn PyObject_Str(of: Object) -> Object;
    pub(crate) fn PyObject_Repr(of: Object) -> Object;
    pub(crate) fn PyObject_Format(of: Object, spec: Object) -> Object;
    pub(crate) fn PyObject_GetIter(of: Object) -> Object;
    pub(crate) fn PyObject_IsTrue(of: Object) -> c_int;
    pub(crate) fn PyObject_Size(of: Object) -> isize;
    pub(crate) fn PyObject_RichCompare(one: Object, other: Object, op: c_int) -> Object;
    pub(crate) fn PyIter_Send(of: Object, given: Object, into: *mut Object) -> c_int;
    pub(crate) fn PyIter_Check(of: Object) -> c_int;
    pub(crate) fn PyErr_WarnEx(kind: Object, text: *const c_char, back: isize) -> c_int;
    pub(crate) fn PyErr_WriteUnraisable(of: Object);
    pub(crate) fn PyIter_Next(of: Object) -> Object;
    pub(crate) fn PyIndex_Check(of: Object) -> c_int;
    pub(crate) fn PySequence_Contains(of: Object, item: Object) -> c_int;
    pub(crate) fn PySequence_GetItem(of: Object, at: isize) -> Object;
    pub(crate) fn PySequence_Tuple(of: Object) -> Object;
    pub(crate) fn PySlice_New(first: Object, last: Object, step: Object) -> Object;
    pub(crate) fn PySequence_InPlaceConcat(of: Object, items: Object) -> Object;
    pub(crate) fn PyMapping_Items(of: Object) -> Object;
    pub(crate) fn PyObject_Call(of: Object, args: Object, names: Object) -> Object;
    pub(crate) fn PyList_Append(of: Object, item: Object) -> c_int;
    pub(crate) fn PyTuple_New(count: isize) -> Object;
    pub(crate) fn PyTuple_SetItem(of: Object, at: isize, item: Object) -> c_int;
    pub(crate) fn PyList_New(count: isize) -> Object;
    pub(crate) fn PyList_SetItem(of: Object, at: isize, item: Object) -> c_int;
    pub(crate) fn PySet_New(items: Object) -> Object;
    pub(crate) fn PyFrozenSet_New(items: Object) -> Object;
    pub(crate) fn PyDict_New() -> Object;
    pub(crate) fn PyDict_SetItem(of: Object, key: Object, value: Object) -> c_int;
    pub(crate) fn PyDict_Items(of: Object) -> Object;
    pub(crate) fn PyErr_ExceptionMatches(class: Object) -> c_int;
    pub(crate) fn PyErr_Fetch(class: *mut Object, value: *mut Object, trace: *mut Object);
    pub(crate) fn PyErr_NormalizeException(class: *mut Object, value: *mut Object, trace: *mut Object);
    pub(crate) fn PyErr_Restore(class: Object, value: Object, trace: Object);
    pub(crate) fn PyException_SetTraceback(of: Object, trace: Object) -> c_int;
    pub(crate) fn PyException_GetTraceback(of: Object) -> Object;
    pub(crate) fn PyErr_GivenExceptionMatches(error: Object, classes: Object) -> c_int;
    pub(crate) fn PyException_SetCause(of: Object, cause: Object);
    pub(crate) fn PyCallable_Check(of: Object) -> c_int;
    pub(crate) fn PyException_SetContext(of: Object, context: Object);
    pub(crate) fn PyException_GetCause(of: Object) -> Object;
    pub(crate) fn PyException_GetContext(of: Object) -> Object;
    pub(crate) fn PyObject_IsInstance(of: Object, class: Object) -> c_int;
    pub(crate) fn PyNumber_Negative(of: Object) -> Object;
    pub(crate) fn PyNumber_Positive(of: Object) -> Object;
    pub(crate) fn PyNumber_Invert(of: Object) -> Object;
    pub(crate) fn PyNumber_Absolute(of: Object) -> Object;
    pub(crate) fn PyNumber_Long(of: Object) -> Object;
    pub(crate) fn PyNumber_Float(of: Object) -> Object;
    pub(crate) fn PyNumber_Index(of: Object) -> Object;
    pub(crate) fn PyNumber_Add(one: Object, other: Object) -> Object;
    pub(crate) fn PyNumber_Subtract(one: Object, other: Object) -> Object;
    pub(crate) fn PyNumber_Multiply(one: Object, other: Object) -> Object;
    pub(crate) fn PyNumber_MatrixMultiply(one: Object, other: Object) -> Object;
    pub(crate) fn PyNumber_TrueDivide(one: Object, other: Object) -> Object;
    pub(crate) fn PyNumber_FloorDivide(one: Object, other: Object) -> Object;
    pub(crate) fn PyNumber_Remainder(one: Object, other: Object) -> Object;
    pub(crate) fn PyNumber_Lshift(one: Object, other: Object) -> Object;
    pub(crate) fn PyNumber_Rshift(one: Object, other: Object) -> Object;
    pub(crate) fn PyNumber_And(one: Object, other: Object) -> Object;
    pub(crate) fn PyNumber_Or(one: Object, other: Object) -> Object;
    pub(crate) fn PyNumber_Xor(one: Object, other: Object) -> Object;
    pub(crate) fn PyNumber_InPlaceAdd(one: Object, other: Object) -> Object;
    pub(crate) fn PyNumber_InPlaceSubtract(one: Object, other: Object) -> Object;
    pub(crate) fn PyNumber_InPlaceMultiply(one: Object, other: Object) -> Object;
    pub(crate) fn PyNumber_InPlaceMatrixMultiply(one: Object, other: Object) -> Object;
    pub(crate) fn PyNumber_InPlaceTrueDivide(one: Object, other: Object) -> Object;
    pub(crate) fn PyNumber_InPlaceFloorDivide(one: Object, other: Object) -> Object;
    pub(crate) fn PyNumber_InPlaceRemainder(one: Object, other: Object) -> Object;
    pub(crate) fn PyNumber_InPlaceLshift(one: Object, other: Object) -> Object;
    pub(crate) fn PyNumber_InPlaceRshift(one: Object, other: Object) -> Object;
    pub(crate) fn PyNumber_InPlaceAnd(one: Object, other: Object) -> Object;
    pub(crate) fn PyNumber_InPlaceOr(one: Object, other: Object) -> Object;
    pub(crate) fn PyNumber_InPlaceXor(one: Object, other: Object) -> Object;
    pub(crate) fn PyNumber_Power(one: Object, other: Object, by: Object) -> Object;
    pub(crate) static PyExc_AttributeError: Object;
    pub(crate) static PyExc_TypeError: Object;
    pub(crate) static PyExc_ImportError: Object;
    pub(crate) static PyExc_StopIteration: Object;
    pub(crate) static PyExc_RuntimeWarning: Object;
    pub(crate) static PyExc_GeneratorExit: Object;
    pub(crate) static PyExc_BaseException: Object;
    pub(crate) static mut PyType_Type: c_void;
    pub(crate) static mut PyList_Type: c_void;
    pub(crate) static mut PyTuple_Type: c_void;
    pub(crate) static mut PyDict_Type: c_void;
    pub(crate) static mut PySet_Type: c_void;
    pub(crate) static mut PyBytes_Type: c_void;
    pub(crate) static mut PyFrozenSet_Type: c_void;
    pub(crate) static mut PyLong_Type: c_void;
    pub(crate) static mut PyFloat_Type: c_void;
    pub(crate) static mut PyBool_Type: c_void;
    pub(crate) static mut PyUnicode_Type: c_void;
}

pub(crate) struct Owned(pub(crate) Object);

impl Owned {
    pub(crate) fn given(self) -> Object {
        std::mem::ManuallyDrop::new(self).0
    }
}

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

pub(crate) fn is_last(of: Object) -> bool {
    unsafe { (*of.cast::<ObjectHead>()).counted.cast_unsigned() & 0xFFFF_FFFF <= 1 }
}

pub(crate) fn is_a(of: Object, class: Object) -> bool {
    let own = class_of(of);
    own == class || unsafe { PyType_IsSubtype(own, class) != 0 }
}

pub(crate) fn error_taken() -> [Object; 3] {
    let [mut class, mut value, mut trace] = [std::ptr::null_mut(); 3];
    unsafe { PyErr_Fetch(&raw mut class, &raw mut value, &raw mut trace) };
    [class, value, trace]
}

pub(crate) unsafe fn freed(of: Object) {
    unsafe {
        let own = class_of(of);
        let free = PyType_GetSlot(own, TYPE_FREE);
        let free = std::mem::transmute::<Object, unsafe extern "C" fn(Object)>(free);
        free(of);
        Py_DecRef(own);
    }
}

pub(crate) fn class_made<T>(name: &CStr, flags: c_uint, slots: &mut [TypeSlot]) -> Object {
    let size = c_int::try_from(size_of::<T>()).unwrap_or(0);
    let mut spec = TypeSpec { name: name.as_ptr(), size, item: 0, flags, slots: slots.as_mut_ptr() };
    unsafe { PyType_FromSpec(&raw mut spec) }
}
