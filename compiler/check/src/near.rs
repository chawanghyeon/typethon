use types::syntax::Name;
use types::syntax::diagnostics::{Code, Edit, Fix, Span, large};
use types::{ClassId, Type};

use crate::context::FnCx;
use crate::world::{PROGRAM, World};

const STRICT: &str = "write the type the value has: `Any` for a JSON value, a union such as `int | str`, a class, or a type variable \
of a generic function";
const LOOPS: [&str; 7] = ["iter", "map", "filter", "zip", "enumerate", "reversed", "range"];
const ABSENT: [&str; 22] = [
    "NotImplemented",
    "Ellipsis",
    "eval",
    "exec",
    "vars",
    "dir",
    "globals",
    "locals",
    "compile",
    "complex",
    "delattr",
    "memoryview",
    "breakpoint",
    "id",
    "input",
    "object",
    "type",
    "slice",
    "setattr",
    "super",
    "aiter",
    "anext",
];
const VIEWS: [&str; 3] = ["keys", "values", "items"];
const SCALARS: [&str; 3] = ["str", "int", "float"];
const TYPES: [&str; 7] = ["int", "float", "bool", "str", "bytes", "bytearray", "None"];

fn longest(left: &[char], right: &[char]) -> (usize, usize, usize) {
    let mut best = (0, 0, 0);
    for at in 0..left.len() {
        for with in 0..right.len() {
            let size = left[at..].iter().zip(&right[with..]).take_while(|(one, other)| one == other).count();
            if size > best.2 {
                best = (at, with, size);
            }
        }
    }
    best
}

fn same(left: &[char], right: &[char]) -> usize {
    match longest(left, right) {
        (_, _, 0) => 0,
        (at, with, size) => {
            size + same(&left[..at], &right[..with]) + same(&left[at + size..], &right[with + size..])
        }
    }
}

fn hidden(name: &str) -> Option<&str> {
    let at = name.find("__").filter(|_| !name.ends_with("__"))?;
    name.get(at..)
}

pub(crate) fn near(name: &str, known: &[String], (times, parts): (usize, usize)) -> Option<String> {
    let mut others: Vec<&String> = known.iter().filter(|other| ***other != *name).collect();
    others.sort();
    let private = hidden(name);
    let alike = |other: &&&String| other.starts_with('_') && private.is_some_and(|end| other.ends_with(end));
    if let Some(other) = others.iter().find(alike) {
        return Some((*other).clone());
    }
    let wanted: Vec<char> = name.chars().collect();
    let scored = others.into_iter().map(|other| {
        let letters: Vec<char> = other.chars().collect();
        (2 * same(&letters, &wanted), letters.len() + wanted.len(), other)
    });
    let close = scored.filter(|(both, all, _)| both * parts >= all * times);
    close
        .max_by(|(both, all, name), (more, of, other)| (both * of).cmp(&(more * all)).then(name.cmp(other)))
        .map(|(_, _, other)| other.clone())
}

pub(crate) fn not_kept(name: &str) -> Option<Fix> {
    let text = match name {
        "__traceback__" => {
            "an exception keeps no traceback: the one that nothing catches prints where it was raised"
        }
        "__dict__" => "read the fields by their names, or make a dict of them with `dataclasses.asdict`",
        "__doc__" => "a docstring is not kept: write the text in a class constant",
        _ => return None,
    };
    Some(Fix::help(text))
}

impl World<'_> {
    pub(crate) fn last_word_as(&self, span: Span, old: &str, new: &str, told: String) -> Fix {
        let text = self.input.sources.text(span);
        let old = if text.ends_with(old) { old } else { hidden(old).unwrap_or(old) };
        let start = text.strip_suffix(old).and_then(|before| u32::try_from(before.len()).ok());
        match start.filter(|_| span.in_program()) {
            Some(start) => {
                let edit = Edit { span: Span { start: span.start + start, ..span }, text: new.to_owned() };
                Fix::unsafe_one(told, vec![edit])
            }
            None => Fix::help(told),
        }
    }

    pub(crate) fn near_fix(&self, span: Span, name: &str, known: &[String]) -> Option<Fix> {
        let new = near(name, known, (4, 5))?;
        Some(self.last_word_as(span, name, &new, format!("did you mean `{new}`?")))
    }

    pub(crate) fn near_type(&self, span: Span, name: &str) -> Option<Fix> {
        let classes =
            self.class_decls.iter().filter(|class| class.in_program() || !class.decl.name.contains('_'));
        let known = classes.map(|class| class.decl.name.to_string());
        self.near_fix(span, name, &known.chain(TYPES.map(str::to_owned)).collect::<Vec<_>>())
    }

    pub(crate) fn unknown_type(&mut self, name: &Name, span: Span) {
        if &**name == "object" && span.in_program() {
            let mut edits = vec![Edit { span, text: "Any".to_owned() }];
            if self.units[PROGRAM].found.bound("Any").is_none() {
                edits.extend(self.import_edit(0, "from typing import Any"));
            }
            let text = "`object` stands for every type, and typethon types each value strictly";
            return self.error_with(Code::InvalidTypeForm, span, text, Fix::unsafe_one(STRICT, edits));
        }
        let fix = match &**name {
            "callable" => Some(Fix::help("write what it takes and gives, as `Callable[[int], str]`")),
            _ => self.near_type(span, name),
        };
        let text = format!("unknown type `{name}`");
        match fix {
            Some(fix) => self.error_with(Code::InvalidTypeForm, span, text, fix),
            None => self.error(Code::InvalidTypeForm, span, text),
        }
    }

    fn members_named(&self, class: ClassId) -> Vec<String> {
        let decl = self.infos[large(class.0)].decl;
        let methods = self.lineage(decl).into_iter().flat_map(|one| self.class_decls[one].method_names());
        let fields = self.classes[class].fields.iter().map(|field| field.name.to_string());
        methods.map(|name| name.to_string()).chain(fields).collect()
    }

    pub(crate) fn near_member(&self, of: &Type, name: &str, span: Span) -> Option<Fix> {
        if VIEWS.contains(&name) && self.args_as(of, "dict").is_some() {
            return Some(Fix::help("it is looped over, or made a `list(...)` or a `set(...)` first"));
        }
        if let Some(fix) = not_kept(name) {
            return Some(fix);
        }
        let known = match of.class() {
            Some(class) => self.members_named(class),
            None => {
                let shown = of.to_string();
                let start = SCALARS.iter().find(|one| **one == shown).map(|one| format!("{one}_"))?;
                self.library
                    .keys()
                    .filter_map(|known| known.strip_prefix(&start).map(str::to_owned))
                    .collect()
            }
        };
        self.near_fix(span, name, &known)
    }
}

impl FnCx<'_, '_> {
    pub(crate) fn key_written(&self, of: &Type, name: &Name, span: Span) -> Option<Fix> {
        let held = self.world.args_as(of, "dict")?;
        let sources = self.world.input.sources;
        let owner = sources.text(span).strip_suffix(&**name)?.trim_end().strip_suffix('.')?;
        let before = sources.text(Span { start: 0, end: span.start, ..span });
        let line = before.rsplit('\n').next().unwrap_or("");
        let quote = if line.matches('"').count() % 2 == 1 { '\'' } else { '"' };
        let text = format!("{owner}[{quote}{name}{quote}]");
        let told = format!("it is a key: `{text}`");
        (held.first() == Some(&Type::Str)).then(|| Fix::unsafe_one(told, vec![Edit { span, text }]))
    }

    fn of_receiver(&self, name: &str, span: Span) -> Option<Fix> {
        let func = self.world.func(self.id);
        let own = func.decl.and_then(|decl| decl.params.first()).filter(|_| &*func.name != "__init__")?;
        let class = func.scope.own.as_ref().and_then(Type::class)?;
        let is_part = self.world.members_named(class).iter().any(|one| one == name);
        let new = format!("{}.{name}", own.name);
        is_part.then(|| self.world.last_word_as(span, name, &new, format!("write `{new}`")))
    }

    pub(crate) fn told_unknown(&self, name: &Name, span: Span) -> (String, Option<Fix>) {
        if LOOPS.contains(&&**name) {
            let text =
                format!("`{name}(...)` is looped over, or kept in a variable of its own, and nowhere else");
            return (text, Some(Fix::help("make a list of its items first: `list(...)`")));
        }
        if let Some((_, text, help)) = crate::refusals::LEFT_OUT.iter().find(|(word, ..)| *word == &**name) {
            return ((*text).to_owned(), Some(Fix::help(*help)));
        }
        if ABSENT.contains(&&**name) {
            return (format!("typethon does not have the builtin `{name}` here"), None);
        }
        (format!("`{name}` is not defined"), self.near_name(name, span))
    }

    fn near_name(&self, name: &Name, span: Span) -> Option<Fix> {
        let locals = self.locals.iter().map(|local| &local.name).chain(&self.stored);
        let found = &self.world.units[self.scope.unit].found;
        let shared = self.world.library.keys().filter(|known| !known.contains('_'));
        let known = locals.chain(found.names()).chain(shared).filter(|one| !one.is_empty());
        let mut known: Vec<String> = known.map(ToString::to_string).collect();
        known.extend(crate::builtins::names().map(str::to_owned));
        self.of_receiver(name, span).or_else(|| self.world.near_fix(span, name, &known))
    }
}
