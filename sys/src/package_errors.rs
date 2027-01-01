use std::ffi::c_void;

use crate::packages::{attribute, given, named, nothing, ran, said, shown_or, tt_py_end, wrong};
use crate::python as py;
use crate::python::{Object, Owned};
use crate::state::{State, Str, Text};

#[unsafe(no_mangle)]
unsafe extern "C" fn tt_py_raised(_: *mut State) -> Object {
    let [mut class, mut value, mut trace] = py::error_taken();
    unsafe {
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
unsafe extern "C" fn tt_py_error_linked(_: *mut State, error: Object, is_cause: bool) -> Object {
    unsafe { if is_cause { py::PyException_GetCause(error) } else { py::PyException_GetContext(error) } }
}

#[unsafe(no_mangle)]
unsafe extern "C" fn tt_py_error_hides(_: *mut State, error: Object) -> bool {
    unsafe { py::PyObject_IsTrue(attribute(error, "__suppress_context__").0) == 1 }
}

#[unsafe(no_mangle)]
unsafe extern "C" fn tt_py_is_group(_: *mut State, error: Object) -> bool {
    unsafe {
        let builtins = Owned(py::PyImport_ImportModule(c"builtins".as_ptr()));
        let group = attribute(builtins.0, "ExceptionGroup");
        !group.0.is_null() && py::is_a(error, group.0)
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

#[unsafe(no_mangle)]
unsafe extern "C" fn tt_py_error_plain(state: *mut State, error: Object) -> Str {
    let text = ran(state, || unsafe {
        let lines = attribute(py::class_of(error), "__mro__");
        let all = (0..py::PyTuple_Size(lines.0)).map(|at| py::PyTuple_GetItem(lines.0, at));
        let builtin = all.into_iter().find(|one| said(&attribute(*one, "__module__")) == "builtins");
        let shows = attribute(builtin.unwrap_or(py::PyExc_BaseException), "__str__");
        said(&Owned(py::PyObject_Vectorcall(shows.0, &raw const error, 1, std::ptr::null_mut())))
    });
    Str::new(unsafe { &mut *state }, &text)
}

#[unsafe(no_mangle)]
unsafe extern "C" fn tt_py_named_error(state: *mut State, name: Text, text: Text, quoted: Text) -> Object {
    ran(state, || unsafe {
        let builtins = Owned(py::PyImport_ImportModule(c"builtins".as_ptr()));
        let found = attribute(builtins.0, name.read());
        py::PyErr_Clear();
        let class = if found.0.is_null() { attribute(builtins.0, "Exception") } else { found };
        py::PyObject_Call(class.0, Owned(args_of(text, quoted)).0, std::ptr::null_mut())
    })
}

unsafe fn args_of(text: Text, quoted: Text) -> Object {
    unsafe {
        if !quoted.read().is_empty() {
            let ast = Owned(py::PyImport_ImportModule(c"ast".as_ptr()));
            let reads = attribute(ast.0, "literal_eval");
            let quoted = named(quoted);
            let args = py::PyObject_Vectorcall(reads.0, &raw const quoted.0, 1, std::ptr::null_mut());
            if !args.is_null() {
                return args;
            }
            py::PyErr_Clear();
        }
        let one = py::PyTuple_New(1);
        py::PyTuple_SetItem(one, 0, named(text).given());
        one
    }
}

#[unsafe(no_mangle)]
unsafe extern "C" fn tt_py_error_args(state: *mut State, text: Text, quoted: Text) -> Object {
    ran(state, || unsafe { args_of(text, quoted) })
}

#[unsafe(no_mangle)]
unsafe extern "C" fn tt_py_chained(_: *mut State, of: Object, other: Object, is_cause: bool) -> i64 {
    unsafe {
        if is_cause {
            py::PyException_SetCause(of, given(other));
        } else if Owned(py::PyException_GetContext(of)).0.is_null() && other != of {
            py::PyException_SetContext(of, given(other));
        }
    }
    0
}

#[unsafe(no_mangle)]
unsafe extern "C" fn tt_py_class_name(state: &mut State, of: Object) -> Str {
    let name = said(&attribute(py::class_of(of), "__name__"));
    Str::new(state, &name)
}

unsafe fn is_error_class(of: Object) -> bool {
    unsafe {
        py::is_a(of, &raw mut py::PyType_Type) && py::PyType_IsSubtype(of, py::PyExc_BaseException) != 0
    }
}

#[unsafe(no_mangle)]
unsafe extern "C" fn tt_py_catches(_: *mut State, error: Object, classes: Object) -> i64 {
    unsafe {
        let is_many = py::is_a(classes, &raw mut py::PyTuple_Type);
        let fits = if is_many {
            (0..py::PyTuple_Size(classes)).all(|at| is_error_class(py::PyTuple_GetItem(classes, at)))
        } else {
            is_error_class(classes)
        };
        if fits {
            return i64::from(py::PyErr_GivenExceptionMatches(error, classes));
        }
        wrong(py::PyExc_TypeError, "catching classes that do not inherit from BaseException is not allowed");
        -1
    }
}

#[unsafe(no_mangle)]
unsafe extern "C" fn tt_py_thrown(state: *mut State, of: Object, cause: Object) -> Object {
    ran(state, || unsafe {
        let is_class = is_error_class(of);
        let made = if is_class {
            Owned(py::PyObject_Vectorcall(of, std::ptr::null(), 0, std::ptr::null_mut()))
        } else {
            Owned(given(of))
        };
        if made.0.is_null() {
            return made.0;
        }
        if !py::is_a(made.0, py::PyExc_BaseException) {
            return wrong(py::PyExc_TypeError, "exceptions must derive from BaseException");
        }
        if !cause.is_null() {
            let cause = if cause == Owned(nothing()).0 { std::ptr::null_mut() } else { given(cause) };
            py::PyException_SetCause(made.0, cause);
        }
        made.given()
    })
}

#[unsafe(no_mangle)]
unsafe extern "C" fn tt_py_enter(state: *mut State, of: Object, waits: bool) -> Object {
    let names = if waits { ["__aenter__", "__aexit__"] } else { ["__enter__", "__exit__"] };
    ran(state, || unsafe {
        let class = py::class_of(of);
        let held = names.map(|name| attribute(class, name));
        py::PyErr_Clear();
        let kind = if waits { "asynchronous context manager" } else { "context manager" };
        let name = said(&attribute(class, "__name__"));
        let text = format!("'{name}' object does not support the {kind} protocol");
        if held[0].0.is_null() {
            return wrong(py::PyExc_TypeError, &text);
        }
        if held[1].0.is_null() {
            return wrong(py::PyExc_TypeError, &format!("{text} (missed {} method)", names[1]));
        }
        let enter = attribute(of, names[0]);
        py::PyObject_Vectorcall(enter.0, std::ptr::null(), 0, std::ptr::null_mut())
    })
}

#[unsafe(no_mangle)]
unsafe extern "C" fn tt_py_exit(state: *mut State, of: Object, error: Object, waits: bool) -> Object {
    ran(state, || unsafe {
        let exit = attribute(of, if waits { "__aexit__" } else { "__exit__" });
        if exit.0.is_null() {
            return exit.0;
        }
        let none = Owned(nothing());
        if error.is_null() {
            let all = [none.0; 3];
            return py::PyObject_Vectorcall(exit.0, all.as_ptr(), 3, std::ptr::null_mut());
        }
        let trace = Owned(py::PyException_GetTraceback(error));
        let trace = if trace.0.is_null() { none } else { trace };
        let all = [py::class_of(error), error, trace.0];
        py::PyObject_Vectorcall(exit.0, all.as_ptr(), 3, std::ptr::null_mut())
    })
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
