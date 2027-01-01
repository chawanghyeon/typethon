use types::Type;
use types::syntax::Name;
use types::syntax::diagnostics::{Edit, Fix, Span};

use crate::context::FnCx;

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
        if let Some((_, text, help)) =
            crate::fix::refusals::LEFT_OUT.iter().find(|(word, ..)| *word == &**name)
        {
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
        known.extend(crate::call::builtins::names().map(str::to_owned));
        self.of_receiver(name, span).or_else(|| self.world.near_fix(span, name, &known))
    }
}
