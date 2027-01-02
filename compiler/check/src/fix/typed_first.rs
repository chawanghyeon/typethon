use types::syntax::diagnostics::{Code, Fix, Span};
use types::syntax::{Call, Name};
use types::{ExprId, Type};

use crate::Checked;
use crate::context::FnCx;

fn last_name(source: &str) -> Option<&str> {
    let inside = source.strip_suffix(']').and_then(|text| text.rsplit_once('[')).map(|(_, key)| key);
    let last = inside.unwrap_or_else(|| source.rsplit('.').next().unwrap_or(source));
    let last = last.trim_matches(['"', '\'']);
    let is_name = |text: &str| {
        !text.is_empty()
            && !text.starts_with(|one: char| one.is_ascii_digit())
            && text.chars().all(|one| one.is_alphanumeric() || one == '_')
    };
    Some(last).filter(|text| is_name(text))
}

fn written(source: &str, kind: &str) -> Option<Fix> {
    let source = source.trim();
    let name = last_name(source)?;
    let name = if name == source { format!("its_{name}") } else { name.to_owned() };
    Some(Fix::help(format!(
        "give it a typed variable first, as `{name}: {kind} = {source}`, and use `{name}`"
    )))
}

impl FnCx<'_, '_> {
    pub(crate) fn typed_side(&self, left: ExprId, right: ExprId) -> Option<Fix> {
        let is_any = |id: ExprId| self.world.is_any(&self.of(id));
        let (any, other) = if is_any(left) { (left, right) } else { (right, left) };
        let span = self.tree[any].span;
        if !is_any(any) || !span.in_program() {
            return None;
        }
        let of = self.of(other);
        let kind = match of {
            Type::Int | Type::Float | Type::Str => of.to_string(),
            _ => "TYPE".to_owned(),
        };
        written(self.world.input.sources.text(span), &kind)
    }

    pub(crate) fn typed_holder(&self, of: &Type, name: &Name, span: Span) -> Option<Fix> {
        if !self.world.is_any(of) || !span.in_program() {
            return None;
        }
        let source = self.world.input.sources.text(span).trim_end();
        let source = source.strip_suffix(&**name)?.trim_end().strip_suffix('.')?;
        let owners = self.owners(name);
        let kind = if owners.contains(&"str") { "str" } else { "TYPE" };
        written(source, kind)
    }

    pub(crate) fn no_open_call(&mut self, own: ExprId, name: &Name, call: &Call) -> Checked<ExprId> {
        let (of, span) = (self.of(own), self.exprs[call.callee].span);
        if !self.scope.in_program() || !call.keywords.is_empty() || !self.is_open(own) {
            return self.no_method(&of, name, span);
        }
        let mut params = Vec::new();
        for given in &call.args {
            let made = self.expr(*given)?;
            params.push(self.world.as_written(&self.of(made).to_string()));
        }
        let kind = format!("Callable[[{}], TYPE]", params.join(", "));
        let fix = written(self.world.input.sources.text(span), &kind);
        let text = format!("`{name}` is an `Any` here, and only a function can be called");
        self.fail_near(Code::UnresolvedAttribute, span, text, fix)
    }
}
