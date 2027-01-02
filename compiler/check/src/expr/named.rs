use types::syntax::diagnostics::{Code, Fix, Span};
use types::syntax::{self as ast, Name};
use types::{ExprId, ExprKind, StmtKind, Type};

use crate::context::FnCx;
use crate::stmt::stores::Given;
use crate::{Checked, Failed};

pub(crate) const NOTES: &str = "__notes__";

impl FnCx<'_, '_> {
    pub(crate) fn by_name(&mut self, how: &str, call: &ast::Call, span: Span) -> Checked<Option<ExprId>> {
        if !call.keywords.is_empty() {
            return Ok(None);
        }
        if let Some(made) = self.open_by_name(how, &call.args, span)? {
            return Ok(Some(made));
        }
        let name = call.args.get(1).and_then(|id| self.literal_text(*id));
        match (how, name, call.args.as_slice()) {
            ("getattr", Some(name), [of, _]) => self.along(*of, &name, span).map(Some),
            ("getattr", Some(name), [of, _, other]) if name == NOTES => self.notes(*of, *other, span),
            ("hasattr", Some(name), [of, _]) if name == NOTES => {
                let made = self.expr(*of)?;
                self.has_notes(made, span).map(Some)
            }
            ("hasattr", Some(name), [of, _]) if self.surely_has(*of, &name)? => {
                Ok(Some(self.truth_of(true, span)))
            }
            _ => {
                let text = format!(
                    "`{how}` is not supported: the fields of an object are known when the program compiles"
                );
                let fix = Fix::help("read the field, as `x.name`".to_owned());
                self.fail_with(Code::UnsupportedSyntax, span, text, fix)
            }
        }
    }

    fn surely_has(&mut self, of: ast::ExprId, name: &str) -> Checked<bool> {
        if !matches!(self.exprs[of].kind, ast::ExprKind::Name(_) | ast::ExprKind::Attribute(..)) {
            return Ok(false);
        }
        let made = self.expr(of)?;
        let Some(class) = self.of(made).class() else { return Ok(false) };
        let has_field = self.world.classes[class].fields.iter().any(|field| *field.name == *name);
        Ok(has_field || self.world.find_method(class, name).is_some())
    }

    fn along(&mut self, of: ast::ExprId, path: &str, span: Span) -> Checked<ExprId> {
        let mut parts = path.split('.').map(Name::from);
        let mut made = self.attribute(of, &parts.next().unwrap_or_default(), span)?;
        for part in parts {
            made = self.attribute_of(made, &part, span)?;
        }
        Ok(made)
    }

    fn has_notes(&mut self, error: ExprId, span: Span) -> Checked<ExprId> {
        let of = self.of(error);
        if !self.is_error(&of)? {
            let text = "`hasattr` reads the notes of an exception that has a name";
            return self.fail(Code::UnsupportedSyntax, span, text);
        }
        let class = of.class().ok_or(Failed)?;
        let func = self.world.method(class, "_BaseException__has_notes").ok_or(Failed)?;
        self.send(func, error, Vec::new(), span)
    }

    fn notes(&mut self, of: ast::ExprId, other: ast::ExprId, span: Span) -> Checked<Option<ExprId>> {
        let error = self.expr(of)?;
        let test = self.has_notes(error, span)?;
        let error = self.expr(of)?;
        let notes = self.attribute_of(error, &Name::from(NOTES), span)?;
        let of = self.of(notes);
        let other = self.expected(other, Some(&of))?;
        let kind = Type::union([of, self.of(other)]);
        let notes = self.fitted(notes, &kind).ok_or(Failed)?;
        let other = self.fitted(other, &kind).ok_or(Failed)?;
        Ok(Some(self.add(ExprKind::Choice(test, notes, other), kind, span)))
    }

    pub(crate) fn set_by_name(&mut self, id: ast::ExprId, span: Span) -> Checked<Option<Vec<StmtKind>>> {
        let exprs = self.exprs;
        let ast::ExprKind::Call(call) = &exprs[id].kind else {
            return Ok(None);
        };
        let [of, name, value] = call.args[..] else {
            return Ok(None);
        };
        if !self.is_builtin(call.callee, "setattr") || !call.keywords.is_empty() {
            return Ok(None);
        }
        let made = self.expr(of)?;
        let value = Given { made: self.expr(value)?, written: value, at: None };
        if let Some(stored) = self.open_set_by_name((made, name), &value)? {
            return Ok(Some(stored));
        }
        let Some(name) = self.literal_text(name) else {
            return Ok(None);
        };
        let name = Name::from(name);
        let Some(place) = self.field(made, &name, span)? else {
            let text = format!("`{}` has no field `{name}`", self.of(made));
            return self.fail(Code::UnresolvedAttribute, span, text);
        };
        let place = self.not_record(place, made)?;
        self.put_in(place, &name, &value).map(Some)
    }
}
