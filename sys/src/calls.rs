use std::ffi::{CStr, CString, c_void};

use crate::frames::{LEFT, Made, begun};
use crate::module::{Function, Read, held_call, held_end, kept_text, outside_run, raise, text_made, text_of};
use crate::packages::{given as shared, let_go, ran};
use crate::python as py;
use crate::python::{Object, Owned};
use crate::state::{State, Text};

pub(crate) struct Takes {
    pub(crate) name: String,
    pub(crate) passing: u64,
    pub(crate) has_default: bool,
}

pub(crate) enum Runs {
    Plain(&'static Function),
    Held(*mut c_void),
    Frames(*mut c_void, bool),
}

struct Export {
    state: *mut State,
    takes: Vec<Takes>,
    runs: Runs,
    shown: CString,
    def: py::MethodDef,
}

struct Given<'a> {
    args: &'a [Object],
    keywords: Vec<(Text, Object)>,
}

struct Placed {
    objects: Vec<Object>,
    gathered: Vec<Owned>,
}

const BY_POSITION: u64 = 0;
const BY_KEYWORD: u64 = 2;
const REST: u64 = 3;
const NAMED: u64 = 4;
const CAPSULE: &CStr = c"typethon.function";

unsafe fn given<'a>(args: *const Object, count: isize, names: Object) -> Read<Given<'a>> {
    let by_place = count.unsigned_abs() & (usize::MAX >> 1);
    let mut keywords = Vec::new();
    unsafe {
        let named = if names.is_null() { 0 } else { py::PyTuple_Size(names) };
        for at in 0..named {
            let name = text_of(py::PyTuple_GetItem(names, at))?;
            keywords.push((name, *args.add(by_place + at.unsigned_abs())));
        }
        let args = if by_place == 0 { &[][..] } else { std::slice::from_raw_parts(args, by_place) };
        Ok(Given { args, keywords })
    }
}

fn plural(count: usize) -> &'static str {
    if count == 1 { "" } else { "s" }
}

impl Takes {
    fn is_placed(&self) -> bool {
        self.passing < BY_KEYWORD
    }

    fn is_gathered(&self) -> bool {
        self.passing >= REST
    }
}

impl Export {
    fn name(&self) -> &str {
        self.shown.to_str().unwrap_or_default()
    }

    fn too_many<T>(&self, count: usize) -> Read<T> {
        let room = self.takes.iter().filter(|one| one.is_placed()).count();
        let least = self.takes.iter().filter(|one| one.is_placed() && !one.has_default).count();
        let were = if count == 1 { "was" } else { "were" };
        let from = if least == room { String::new() } else { format!("from {least} to ") };
        let (name, many) = (self.name(), if least == room { plural(room) } else { "s" });
        raise(
            c"TypeError",
            &format!("{name}() takes {from}{room} positional argument{many} but {count} {were} given"),
        )
    }

    fn named(&self, objects: &mut [Object], given: &Given) -> Read<Owned> {
        let name = self.name();
        let more = Owned(unsafe { py::PyDict_New() });
        let gathers = self.takes.iter().any(|one| one.passing == NAMED);
        for (word, object) in &given.keywords {
            let word = word.read();
            let found = self
                .takes
                .iter()
                .position(|one| one.passing != BY_POSITION && !one.is_gathered() && one.name == word);
            match found {
                None if gathers => unsafe {
                    let key = Owned(text_made(Text { start: word.as_ptr(), long: word.len() }));
                    py::PyDict_SetItem(more.0, key.0, *object);
                },
                None => {
                    let text = format!("{name}() got an unexpected keyword argument '{word}'");
                    return raise(c"TypeError", &text);
                }
                Some(at) if !objects[at].is_null() => {
                    let text = format!("{name}() got multiple values for argument '{word}'");
                    return raise(c"TypeError", &text);
                }
                Some(at) => objects[at] = *object,
            }
        }
        Ok(more)
    }

    fn placed(&self, given: &Given) -> Read<Placed> {
        let room = self.takes.iter().take_while(|one| one.is_placed()).count();
        let (first, rest) = given.args.split_at(room.min(given.args.len()));
        let mut objects = first.to_vec();
        objects.resize(self.takes.len(), std::ptr::null_mut());
        if !rest.is_empty() && self.takes.iter().all(|one| one.passing != REST) {
            return self.too_many(given.args.len());
        }
        let more = self.named(&mut objects, given)?;
        let mut gathered = vec![more];
        for (take, object) in self.takes.iter().zip(&mut objects) {
            match take.passing {
                REST => {
                    gathered.push(Owned(tuple_of(rest)));
                    *object = gathered.last().map_or(std::ptr::null_mut(), |one| one.0);
                }
                NAMED => *object = gathered[0].0,
                _ if object.is_null() && !take.has_default => {
                    let how = if take.passing == BY_KEYWORD { "keyword-only" } else { "positional" };
                    let (name, own) = (self.name(), &take.name);
                    let text = format!("{name}() missing 1 required {how} argument: '{own}'");
                    return raise(c"TypeError", &text);
                }
                _ => {}
            }
        }
        Ok(Placed { objects, gathered })
    }
}

fn tuple_of(all: &[Object]) -> Object {
    unsafe {
        let made = py::PyTuple_New(all.len().cast_signed());
        for (at, one) in all.iter().enumerate() {
            py::PyTuple_SetItem(made, at.cast_signed(), shared(*one));
        }
        made
    }
}

unsafe extern "C" fn called(own: Object, args: *const Object, count: isize, names: Object) -> Object {
    unsafe {
        let export = &*py::PyCapsule_GetPointer(own, CAPSULE.as_ptr()).cast::<Export>();
        let Ok(placed) = given(args, count, names).and_then(|given| export.placed(&given)) else {
            return std::ptr::null_mut();
        };
        let answer = match export.runs {
            Runs::Plain(function) => function.run(export.state, &placed.objects),
            Runs::Held(held) => held_call(export.state, held, placed.objects.as_ptr()),
            Runs::Frames(make, waits) => begun(
                export.state,
                Made { owner: own, name: &export.shown, waits },
                (make, placed.objects.as_ptr()),
            ),
        };
        drop(placed.gathered);
        let_go(export.state);
        answer
    }
}

unsafe extern "C" fn ended(capsule: Object) {
    unsafe {
        let export = Box::from_raw(py::PyCapsule_GetPointer(capsule, CAPSULE.as_ptr()).cast::<Export>());
        match export.runs {
            Runs::Plain(_) => {}
            Runs::Held(held) => held_end(export.state, held),
            Runs::Frames(make, _) => {
                let _ = outside_run(export.state, LEFT, &[make]);
                let_go(export.state);
            }
        }
    }
}

pub(crate) unsafe fn given_out(state: *mut State, name: &str, takes: Vec<Takes>, runs: Runs) -> Object {
    unsafe {
        let shown = CString::new(name).unwrap_or_default();
        let def = py::MethodDef {
            name: shown.as_ptr(),
            called: Some(called),
            flags: py::FAST_WITH_KEYWORDS,
            doc: std::ptr::null(),
        };
        let held = Box::into_raw(Box::new(Export { state, takes, runs, shown, def }));
        let own = Owned(py::PyCapsule_New(held.cast(), CAPSULE.as_ptr(), Some(ended)));
        let home = Owned(py::PyObject_GetAttrString((*state).module, c"__name__".as_ptr()));
        py::PyCMethod_New(&raw mut (*held).def, own.0, home.0, std::ptr::null_mut())
    }
}

pub(crate) fn read_takes<'a>(about: Text) -> (&'a str, Vec<Takes>) {
    let mut lines = about.read().split('\n');
    (lines.next().unwrap_or_default(), lines.map(read_take).collect())
}

fn read_take(line: &str) -> Takes {
    let digit = |at: usize| u64::from(line.as_bytes()[at] - b'0');
    Takes { name: line[2..].to_owned(), passing: digit(0), has_default: digit(1) != 0 }
}

#[unsafe(no_mangle)]
unsafe extern "C" fn tt_py_function(state: *mut State, about: Text, held: *mut c_void) -> Object {
    let (name, takes) = read_takes(about);
    ran(state, || unsafe { given_out(state, name, takes, Runs::Held(held)) })
}

#[unsafe(no_mangle)]
unsafe extern "C" fn tt_py_argument(_: *mut State, args: *const Object, at: usize) -> Object {
    unsafe {
        let of = *args.add(at);
        if of.is_null() { of } else { shared(of) }
    }
}

#[unsafe(no_mangle)]
unsafe extern "C" fn tt_py_offer(state: *mut State, name: Text, of: Object) -> i64 {
    unsafe { py::PyObject_SetAttrString((*state).module, kept_text(name), of).into() }
}

#[unsafe(no_mangle)]
unsafe extern "C" fn tt_py_home(state: *mut State, is_hidden: bool) -> Object {
    unsafe {
        let at = usize::from(is_hidden);
        if (&(*state).homes)[at].is_null() {
            let made = py::PyDict_New();
            let (module, key) = ((*state).module, c"__name__".as_ptr());
            let name = Owned(py::PyObject_GetAttrString(module, key));
            let key = Owned(text_made(Text { start: key.cast(), long: 8 }));
            py::PyDict_SetItem(made, key.0, name.0);
            (&mut (*state).homes)[at] = made;
        }
        shared((&(*state).homes)[at])
    }
}
