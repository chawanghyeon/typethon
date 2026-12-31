use types::syntax::diagnostics::{Code, Fix, Span};
use types::syntax::{self as ast, Name};
use types::{ExprId, ExprKind, Type};

use crate::context::FnCx;
use crate::{Checked, Failed};

const NOTES: &str = "__notes__";

impl FnCx<'_, '_> {
    pub(crate) fn by_name(&mut self, how: &str, call: &ast::Call, span: Span) -> Checked<Option<ExprId>> {
        if !call.keywords.is_empty() {
            return Ok(None);
        }
        let name = call.args.get(1).and_then(|id| self.literal_text(*id));
        match (how, name, call.args.as_slice()) {
            ("getattr", Some(name), [of, _]) => self.attribute(*of, &Name::from(name), span).map(Some),
            ("getattr", Some(name), [of, _, other]) if name == NOTES => self.notes(*of, *other, span),
            ("hasattr", Some(name), [of, _]) if name == NOTES => {
                let made = self.expr(*of)?;
                self.has_notes(made, span).map(Some)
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
}
