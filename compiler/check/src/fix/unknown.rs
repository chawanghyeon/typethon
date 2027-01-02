use types::Type;
use types::syntax::diagnostics::{Code, Edit, Fix, Span, large};
use types::syntax::{self as ast, Name};

use crate::Checked;
use crate::context::FnCx;
use declare::name::names::classes;

pub(crate) const TEXTS: [&str; 3] = ["str", "int", "float"];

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

    pub(crate) fn no_plain_method<T>(
        &mut self,
        home: &Name,
        name: &Name,
        (call, span): (&ast::Call, Span),
    ) -> Checked<T> {
        let text = format!("`{home}` has no function `{name}`");
        if !self.owners(name).contains(&&**home) {
            return self.fail(Code::UnresolvedAttribute, span, text);
        }
        let is_whole = |id: &ast::ExprId| {
            use ast::ExprKind as Ast;
            matches!(
                &self.exprs[*id].kind,
                Ast::Name(_) | Ast::Attribute(..) | Ast::Subscript(..) | Ast::Call(_) | Ast::Text(_)
            ) || matches!(&self.exprs[*id].kind, Ast::Literal(ast::Literal::Str(_)))
        };
        let given = call.args.split_first().filter(|(own, rest)| {
            is_whole(own) && call.keywords.is_empty() && !rest.iter().any(|id| !is_whole(id))
        });
        let how = "it is a method, so call it on the value";
        let Some((own, rest)) = given else {
            return self.fail_with(Code::UnresolvedAttribute, span, text, Fix::help(how));
        };
        let shown = |id: &ast::ExprId| self.world.text(self.scope.unit, *id).to_owned();
        let rest: Vec<String> = rest.iter().map(shown).collect();
        let text_now = format!("{}.{name}({})", shown(own), rest.join(", "));
        let fix = Fix::safe(format!("{how}: `{text_now}`"), vec![Edit { span, text: text_now }]);
        self.fail_with(Code::UnresolvedAttribute, span, text, fix)
    }

    pub(crate) fn no_method<T>(&mut self, of: &Type, name: &Name, span: Span) -> Checked<T> {
        let is_fixed =
            ["bytes", "tuple", "frozenset"].iter().any(|name| self.world.args_as(of, name).is_some());
        if *name == self.world.copied().home && !is_fixed && !self.is_open_type(of) {
            return self.no_copy(of, span);
        }
        let class = self.world.args_as(of, classes::FROZENSET);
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
        } else if let Some(text) = self.told_apart(of, name) {
            (text, self.world.near_member(of, name, span))
        } else if owners.is_empty() || self.is_own_object(of) {
            (format!("unknown method `{name}`"), self.world.near_member(of, name, span))
        } else {
            (format!("`{name}` needs a {}, got {of}", owners.join(" or ")), None)
        };
        let fix = fix.or_else(|| self.typed_holder(of, name, span));
        self.fail_near(Code::UnresolvedAttribute, span, text, fix)
    }

    fn is_own_object(&self, of: &Type) -> bool {
        of.class()
            .is_some_and(|class| self.world.class_decls[self.world.infos[large(class.0)].decl].in_program())
    }

    fn told_apart(&self, of: &Type, name: &Name) -> Option<String> {
        let is_iterator = self.world.iterated(of).is_some() || self.world.waited_items(of).is_some();
        let text = match &**name {
            "send" | "asend" | "throw" | "athrow" if is_iterator => {
                format!("`{name}` hands something to a generator, and here a generator only gives values")
            }
            "keys" | "values" | "items" if self.world.args_as(of, classes::DICT).is_some() => {
                format!("the view that `.{name}()` gives is read where it stands, and not kept as a value")
            }
            _ => return None,
        };
        Some(text)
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
