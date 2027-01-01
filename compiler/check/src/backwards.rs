use types::syntax::diagnostics::{Code, Span};
use types::syntax::{self as ast, Compare, ExprKind as Ast};
use types::{ExprId, ExprKind, StmtKind, Type};

use crate::Checked;
use crate::context::FnCx;
use crate::sources::{Gives, Source};

impl FnCx<'_, '_> {
    pub(crate) fn turned(&mut self, call: &ast::Call, span: Span) -> Checked<Source> {
        let [of] = call.args[..] else {
            return self.fail(Code::InvalidArguments, span, "`reversed` takes one argument");
        };
        if let Some(("range", inner)) = self.known_call(of) {
            let args = inner.args.clone();
            let ends = self.range_ends(&args, span)?.to_vec();
            let list = self.library("range_turned", ends, span)?;
            return self.object_source(list, span);
        }
        let view = self.view_behind(of)?;
        let made = match &view {
            Some((made, _)) => *made,
            None if self.enum_named(of).is_some() => self.iterating(of)?,
            None => self.expr(of)?,
        };
        if let Some(own) = self.method_of(made, "__reversed__") {
            let turned = self.send(own, made, Vec::new(), span)?;
            return self.object_source(turned, span);
        }
        if self.scope.unit == 0 && self.method_of(made, "is_live").is_some() {
            let text = "`reversed` takes a list, a dict, a str or range(...)";
            return self.fail(Code::InvalidArguments, span, text);
        }
        let made = self.turned_items(made, span)?;
        let (local, read) = self.lent(made);
        let (Some(long), Some(item)) = (self.method_of(read, "__len__"), self.method_of(read, "at_spot"))
        else {
            let text = format!("cannot loop over reversed {}", self.of(made));
            return self.fail(Code::InvalidLoop, span, text);
        };
        if self.method_of(read, "spot_before").is_some() {
            let start = self.starts(local, made);
            return self.spots_back(read, view.map(|(_, name)| name), start, span);
        }
        let first = self.send(long, read, Vec::new(), span)?;
        let (at, at_read) = self.kept(first);
        let before = vec![self.starts(local, made), StmtKind::Set(at, first)];
        let test = self.is_spot(at_read, span);
        let still = self.send(long, read, Vec::new(), span)?;
        let still = self.add(ExprKind::Compare(Compare::Less, at_read, still), Type::Bool, span);
        let test = self.add(ExprKind::And(test, still), Type::Bool, span);
        let test = self.stepped(at, -1, test, span);
        let item = self.send(item, read, vec![at_read], span)?;
        Ok(Source::new(before, test, Gives::One(item)))
    }

    fn spots_back(
        &mut self,
        read: ExprId,
        view: Option<ast::Name>,
        start: StmtKind,
        span: Span,
    ) -> Checked<Source> {
        let (at, first, at_read) = self.places(span);
        let size = self.part_of(read, "__len__", Vec::new(), span)?;
        let (known, size_read) = self.kept(size);
        let next = self.asked(read, "spot_before", at_read, span)?;
        let found = self.is_spot(at_read, span);
        let test = self.add(ExprKind::Set(at, next, found), Type::Bool, span);
        let still = self.part_of(read, "same_size", vec![size_read], span)?;
        let test = self.blocked(vec![StmtKind::Expr(still)], test, span);
        let key = self.asked(read, "at_spot", at_read, span)?;
        let value = self.asked(read, "value_at", at_read, span)?;
        let gives = match view.as_deref() {
            None | Some("keys") => Gives::One(key),
            Some("values") => Gives::One(value),
            Some(_) => Gives::Many(vec![Gives::One(key), Gives::One(value)]),
        };
        Ok(Source::new(vec![start, StmtKind::Set(known, size), first], test, gives))
    }

    fn turned_items(&mut self, made: ExprId, span: Span) -> Checked<ExprId> {
        Ok(match self.of(made) {
            Type::Str => self.library("str_letters", vec![made], span)?,
            Type::Tuple(all) => self.tuple_listed(made, &all, span)?,
            of if self.world.is_any(&of) => self.library("any_rows", vec![made], span)?,
            _ => made,
        })
    }

    pub(crate) fn viewed(&self, id: ast::ExprId) -> Option<(ast::ExprId, ast::Name)> {
        let Ast::Call(call) = &self.exprs[id].kind else {
            return None;
        };
        match &self.exprs[call.callee].kind {
            Ast::Attribute(of, name) if call.args.is_empty() => {
                matches!(&**name, "items" | "keys" | "values").then(|| (*of, name.clone()))
            }
            _ => None,
        }
    }

    pub(crate) fn view_behind(&mut self, id: ast::ExprId) -> Checked<Option<(ExprId, ast::Name)>> {
        let Some((of, name)) = self.viewed(id) else {
            return Ok(None);
        };
        let made = self.expr(of)?;
        Ok(self.method_of(made, "value_at").map(|_| (made, name)))
    }
}
