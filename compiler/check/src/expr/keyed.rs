use types::syntax::diagnostics::{Code, Edit, Fix, Span};
use types::syntax::{self as ast, Literal};
use types::{ExprId, ExprKind, StmtKind, Type};

use crate::context::FnCx;
use crate::stmt::sources::{Gives, wrapped};
use crate::{Checked, Failed};
use declare::class::keyed::Keyed;
use declare::name::names::{Helper, functions};
use declare::name::near::near;

impl FnCx<'_, '_> {
    pub(super) fn key_place(&mut self, read: ExprId, keyed: &Keyed, at: usize, span: Span) -> ExprId {
        self.add(ExprKind::Field(read, at), keyed.fields[at].kind.clone(), span)
    }

    pub(super) fn key_named(&mut self, keyed: &Keyed, key: ast::ExprId, whole: Span) -> Checked<usize> {
        let span = self.exprs[key].span;
        let Some(text) = self.literal_text(key) else {
            let text = format!(
                "the keys of `{}` are strings written in the code, as `m[\"name\"]`, so each access names one field",
                keyed.name
            );
            let fix = Fix::help(
                "to visit every key, loop over `m.items()` where all the values share a type, or read each key by name",
            );
            return self.fail_with(Code::InvalidIndex, whole, text, fix);
        };
        match keyed.at(&text) {
            Some(at) => Ok(at),
            None => {
                let known: Vec<String> =
                    keyed.fields.iter().skip(1).map(|one| one.name.to_string()).collect();
                let Some(close) = near(&text, &known, (3, 5)) else {
                    let shown = format!("`{}` has no key `{text}`.", keyed.name);
                    let fix = Fix::help(format!("the keys are {}", keyed.listed()));
                    return self.fail_with(Code::InvalidIndex, span, shown, fix);
                };
                let shown = format!("`{}` has no key `{text}`. Did you mean `{close}`?", keyed.name);
                let fix = self.key_instead(&text, &close, span);
                self.fail_with(Code::InvalidIndex, span, shown, fix)
            }
        }
    }

    fn key_instead(&self, key: &str, close: &str, span: Span) -> Fix {
        let written = self.world.input.sources.text(span);
        if key.starts_with("__") && close.ends_with(key) {
            let text = format!(
                "rename `{key}`: in a class Python reads a name that starts with `__` as a name of that class alone"
            );
            return Fix::help(text);
        }
        let edit = Edit { span, text: written.replacen(key, close, 1) };
        Fix::unsafe_one(format!("use the key `{close}`"), vec![edit])
    }

    pub(super) fn key_read(&mut self, made: ExprId, key: ast::ExprId, span: Span) -> Checked<Option<ExprId>> {
        let Some(keyed) = self.world.keyed(&self.of(made)) else {
            return Ok(None);
        };
        let at = self.key_named(&keyed, key, span)?;
        let place = self.key_place(made, &keyed, at, span);
        let read = self.read(place);
        if keyed.may_lack[at] && self.of(read).members().contains(&Type::None) {
            let name = &keyed.fields[at].name;
            let text = format!("the key `{name}` of `{}` may be missing, so reading it can fail", keyed.name);
            let fix = Fix::help(format!(
                "test `\"{name}\" in` the value first, or read it with `.get(\"{name}\")`"
            ));
            return self.fail_with(Code::InvalidIndex, span, text, fix);
        }
        Ok(Some(self.counted_part(read)))
    }

    pub(super) fn key_copy(&mut self, (read, at): (ExprId, usize), keyed: &Keyed, span: Span) -> ExprId {
        let part = self.key_place(read, keyed, at, span);
        let part = self.add(ExprKind::Copy(part), keyed.fields[at].kind.clone(), span);
        if keyed.may_lack[at] { self.seen_as(part, keyed.known(at)) } else { part }
    }

    pub(crate) fn key_kept(&mut self, made: ExprId, out: &mut Vec<StmtKind>) -> ExprId {
        if self.spot(made).is_some() {
            return made;
        }
        let (local, read) = self.lent(made);
        out.push(self.starts(local, made));
        read
    }

    fn key_order(
        &mut self,
        read: ExprId,
        (how, key): (Helper, &str),
        keyed: &Keyed,
        span: Span,
    ) -> Checked<StmtKind> {
        let (order, before) = (self.key_place(read, keyed, 0, span), self.key_place(read, keyed, 0, span));
        let key = self.text_literal(key, span);
        let now = self.library(how, vec![before, key], span)?;
        Ok(StmtKind::Store(order, now))
    }

    pub(super) fn key_put(
        &mut self,
        (read, at): (ExprId, usize),
        value: ExprId,
        keyed: &Keyed,
        span: Span,
    ) -> Checked<Vec<StmtKind>> {
        let place = self.key_place(read, keyed, at, span);
        let known = self.read(place);
        let is_new = keyed.may_lack[at] && self.of(known).members().contains(&Type::None);
        let mut out = Vec::new();
        self.now_holds(place, value);
        out.push(StmtKind::Store(place, value));
        if is_new {
            out.push(self.key_order(read, (functions::KEY_NOTED, &keyed.fields[at].name), keyed, span)?);
        }
        Ok(out)
    }

    pub(super) fn key_removed(
        &mut self,
        (read, at): (ExprId, usize),
        keyed: &Keyed,
        span: Span,
    ) -> Checked<(ExprId, Vec<StmtKind>)> {
        let name = &keyed.fields[at].name;
        if !keyed.may_lack[at] {
            let text = format!("the key `{name}` of `{}` is required and cannot be removed", keyed.name);
            let fix = Fix::help(format!("write `NotRequired[...]` for `{name}`"));
            return self.fail_with(Code::InvalidIndex, span, text, fix);
        }
        self.changeable(read)?;
        let place = self.key_place(read, keyed, at, span);
        let of = self.of(place);
        let none = self.literal(&Literal::None, span)?;
        let none = self.fitted(none, &of).ok_or(Failed)?;
        let take = self.world.library_for(functions::EXCHANGED, vec![of.clone()])?;
        self.result_of(take, span)?;
        let taken = self.add(ExprKind::Call(take, vec![place, none]), of, span);
        let (local, old) = self.kept(taken);
        self.changed(place);
        let out = vec![
            StmtKind::Set(local, taken),
            self.key_order(read, (functions::KEY_DROPPED, name), keyed, span)?,
        ];
        Ok((old, out))
    }

    pub(crate) fn key_told(&mut self, made: ExprId, how: Helper, span: Span) -> Checked<Option<ExprId>> {
        let Some(keyed) = self.world.keyed(&self.of(made)) else {
            return Ok(None);
        };
        let order = self.key_place(made, &keyed, 0, span);
        self.library(how, vec![order], span).map(Some)
    }

    pub(super) fn each_key(
        &mut self,
        read: ExprId,
        keyed: &Keyed,
        span: Span,
        mut does: impl FnMut(&mut Self, usize) -> Checked<Vec<StmtKind>>,
    ) -> Checked<Vec<StmtKind>> {
        let keys = self.key_told(read, functions::KEY_LIST, span)?.ok_or(Failed)?;
        let mut source = self.object_source(keys, span)?;
        let Gives::One(item) = source.taken() else {
            return Err(Failed);
        };
        let (local, key) = self.kept(item);
        let mut body = vec![StmtKind::Set(local, item)];
        for at in 1..keyed.fields.len() {
            let name = self.text_literal(&keyed.fields[at].name, span);
            let is = self.compared(ast::Compare::Eq, key, name, span)?;
            let then = does(self, at)?.into_iter().map(|kind| types::Stmt { kind, span }).collect();
            body.push(StmtKind::If(is, then, Vec::new()));
        }
        Ok(wrapped(source.around(Vec::new()), body, span))
    }
}
