use types::Type;
use types::syntax::Name;
use types::syntax::diagnostics::{Code, Fix, Span};

use crate::Checked;
use crate::context::FnCx;

const TEXTS: [&str; 3] = ["str", "int", "float"];
const HOLDERS: [&str; 4] = ["list", "dict", "set", "tuple"];

impl FnCx<'_, '_> {
    pub(crate) fn owners(&self, name: &str) -> Vec<&'static str> {
        let holds = |class: &str| {
            let decl = self.world.library_class(class);
            let found = decl.and_then(|decl| self.world.class_decls[decl].method(name));
            decl.zip(found).is_some_and(|(decl, (at, ..))| self.world.is_open_to(0, (decl, at)))
        };
        let mut found: Vec<&str> = HOLDERS[..1].iter().filter(|class| holds(class)).copied().collect();
        found.extend(TEXTS.iter().filter(|of| self.world.has_library(&format!("{of}_{name}"))));
        found.extend(HOLDERS[1..3].iter().filter(|class| holds(class)));
        found
    }

    pub(crate) fn no_method<T>(&mut self, of: &Type, name: &Name, span: Span) -> Checked<T> {
        let is_fixed =
            ["bytes", "tuple", "frozenset"].iter().any(|name| self.world.args_as(of, name).is_some());
        if *name == self.world.copied().home && !is_fixed && !self.is_open_type(of) {
            return self.no_copy(of, span);
        }
        let class = self.world.args_as(of, "frozenset");
        let owners = self.owners(name);
        let (text, fix) = if let Some(held) = class.as_ref().and_then(|held| held.first())
            && owners.contains(&"set")
        {
            (
                format!("a frozenset has no method `{name}`, as it cannot be changed"),
                Some(Fix::help(format!(
                    "annotate set[{held}] to change it in place, or build a new frozenset"
                ))),
            )
        } else if owners.is_empty() {
            (format!("unknown method `{name}`"), self.world.near_member(of, name, span))
        } else {
            (format!("`{name}` needs a {}, got {of}", owners.join(" or ")), None)
        };
        self.fail_near(Code::UnresolvedAttribute, span, text, fix)
    }

    pub(crate) fn fail_near<T>(
        &mut self,
        code: Code,
        span: Span,
        text: String,
        fix: Option<Fix>,
    ) -> Checked<T> {
        match fix {
            Some(fix) => self.fail_with(code, span, text, fix),
            None => self.fail(code, span, text),
        }
    }
}
