use types::syntax::diagnostics::{Code, Span, large};
use types::syntax::{self as ast, Compare, ExprKind as Ast, Literal, Name};
use types::{ClassId, ExprId, ExprKind, Type};

use crate::Checked;
use crate::context::FnCx;
use crate::funcs::{Derive, NAMES, NUMBERS};

impl FnCx<'_, '_> {
    pub(crate) fn asks_type(&self, id: ast::ExprId) -> Option<ast::ExprId> {
        match &self.exprs[id].kind {
            Ast::Call(call) if self.is_builtin(call.callee, "type") => match call.args[..] {
                [value] if call.keywords.is_empty() => Some(value),
                _ => None,
            },
            Ast::Attribute(value, name) if &**name == "__class__" => Some(*value),
            _ => None,
        }
    }

    pub(crate) fn type_attribute(
        &mut self,
        value: ast::ExprId,
        name: &Name,
        span: Span,
    ) -> Checked<Option<ExprId>> {
        let made = self.expr(value)?;
        if matches!(&**name, "__name__" | "__qualname__") {
            if self.spot(made).is_some() {
                return self.type_name(made, span).map(Some);
            }
            let (local, read) = self.lent(made);
            let shown = self.type_name(read, span)?;
            let starts = self.starts(local, made);
            return Ok(Some(self.blocked(vec![starts], shown, span)));
        }
        Ok(self.exact_class(made).and_then(|class| self.class_constant(class, name)))
    }

    pub(crate) fn exact_class(&self, made: ExprId) -> Option<ClassId> {
        let of = self.of(made);
        let class = of.class()?;
        let is_open = matches!(of, Type::Class(..)) && self.world.classes[class].is_open;
        (!is_open).then_some(class)
    }

    fn type_name(&mut self, made: ExprId, span: Span) -> Checked<ExprId> {
        let of = self.of(made);
        if let Type::Union(all) = &of {
            let mut whole = self.text_literal("NoneType", span);
            for one in all.iter().filter(|one| **one != Type::None) {
                let is = self.is_member(made, vec![one.clone()], span);
                let seen = self.seen_as(made, one.clone());
                let name = self.type_name(seen, span)?;
                whole = self.add(ExprKind::Choice(is, name, whole), Type::Str, span);
            }
            return Ok(whole);
        }
        let Some(class) = of.class() else {
            let name = match &of {
                Type::None => "NoneType".to_owned(),
                Type::Tuple(_) => "tuple".to_owned(),
                Type::Func(_) => "function".to_owned(),
                other => other.to_string(),
            };
            return Ok(self.text_literal(&name, span));
        };
        if self.exact_class(made).is_some() {
            let decl = self.world.infos[large(class.0)].decl;
            let name = self.world.class_decls[decl].decl.name.clone();
            return Ok(self.text_literal(&name, span));
        }
        let func = self.world.derived(Derive::Name, &self.world.own_type(class));
        self.world.reach(class, &Name::from(NAMES));
        Ok(self.add(ExprKind::Virtual(func, vec![made]), Type::Str, span))
    }

    pub(crate) fn types_compared(
        &mut self,
        first: ast::ExprId,
        rest: &[(Compare, ast::ExprId)],
        span: Span,
    ) -> Checked<Option<ExprId>> {
        let [(op, second)] = rest else {
            return Ok(None);
        };
        let is_not = match op {
            Compare::Is | Compare::Eq => false,
            Compare::IsNot | Compare::NotEq => true,
            _ => return Ok(None),
        };
        let test = match (self.asks_type(first), self.asks_type(*second)) {
            (Some(one), Some(other)) => {
                let (one, other) = (self.expr(one)?, self.expr(other)?);
                let (one, other) = (self.type_number(one, span)?, self.type_number(other, span)?);
                self.add(ExprKind::Compare(Compare::Eq, one, other), Type::Bool, span)
            }
            (Some(value), None) => self.is_exactly(value, *second, span)?,
            (None, Some(value)) => self.is_exactly(value, first, span)?,
            _ => return Ok(None),
        };
        Ok(Some(if is_not { self.not(test, span) } else { test }))
    }

    fn is_exactly(&mut self, value: ast::ExprId, class: ast::ExprId, span: Span) -> Checked<ExprId> {
        let made = self.expr(value)?;
        let wanted = crate::kinds::annotated(self.world, &self.scope.clone(), class)?;
        let of = self.of(made);
        if !matches!(of, Type::Union(_)) {
            return self.has_type(made, &wanted, span);
        }
        let is_wanted = |one: &&Type| **one == wanted || self.world.fits(&wanted, one);
        let all: Vec<&Type> = of.members().iter().filter(is_wanted).collect();
        self.any_member(made, &all, span, |cx, _, _, seen| cx.has_type(seen, &wanted, span))
    }

    fn has_type(&mut self, made: ExprId, wanted: &Type, span: Span) -> Checked<ExprId> {
        let of = self.of(made);
        if let (Some(_), Some(class), None) = (of.class(), wanted.class(), self.exact_class(made)) {
            let number = self.type_number(made, span)?;
            let known = self.literal_int(i64::from(class.0), span);
            return Ok(self.add(ExprKind::Compare(Compare::Eq, number, known), Type::Bool, span));
        }
        let is_same = of == *wanted || (of.class().is_some() && of.class() == wanted.class());
        Ok(self.add(ExprKind::Literal(Literal::Bool(is_same)), Type::Bool, span))
    }

    pub(crate) fn type_number(&mut self, made: ExprId, span: Span) -> Checked<ExprId> {
        let of = self.of(made);
        let Some(class) = of.class() else {
            let text = format!("typethon does not compare the type of {of} with another one");
            return self.fail(Code::UnsupportedSyntax, span, text);
        };
        if self.exact_class(made).is_some() {
            return Ok(self.literal_int(i64::from(class.0), span));
        }
        let func = self.world.derived(Derive::Number, &self.world.own_type(class));
        self.world.reach(class, &Name::from(NUMBERS));
        Ok(self.add(ExprKind::Virtual(func, vec![made]), Type::Int, span))
    }
}
