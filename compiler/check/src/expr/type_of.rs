use types::syntax::diagnostics::{Code, Fix, Span, home_part, large};
use types::syntax::{self as ast, Compare, ExprKind as Ast, Literal, Name};
use types::{ClassId, ExprId, ExprKind, Type};

use crate::Checked;
use crate::context::FnCx;
use crate::stmt::narrow::Sides;
use crate::stmt::tests::Tested;
use declare::class::setters::CLASS_PART;
use declare::func::funcs::{Derive, FRONTS, NAMES, NUMBERS};
use declare::name::names::functions;

const FRONT: &str = "<class '";

impl FnCx<'_, '_> {
    pub(crate) fn class_of_type_test(
        &mut self,
        of: ast::ExprId,
        call: &ast::Call,
        span: Span,
    ) -> Checked<Option<ExprId>> {
        let Some(value) = self.asks_type(of) else { return Ok(None) };
        let args = [value].into_iter().chain(call.args[1..].iter().copied()).collect();
        let call = ast::Call { callee: call.callee, args, keywords: Vec::new() };
        self.class_test(&call, span).map(|(test, _)| Some(test))
    }

    pub(crate) fn asks_type(&mut self, id: ast::ExprId) -> Option<ast::ExprId> {
        match &self.exprs[id].kind {
            Ast::Call(call) if self.is_builtin(call.callee, "type") => match call.args[..] {
                [value] if call.keywords.is_empty() => Some(value),
                _ => None,
            },
            Ast::Attribute(value, name) if &**name == "__class__" => Some(*value),
            Ast::Attribute(of, name) if self.is_class_part(*of, name) => {
                self.classes_asked.insert(*of);
                Some(id)
            }
            _ => None,
        }
    }

    fn is_class_part(&mut self, of: ast::ExprId, name: &Name) -> bool {
        if !self.world.class_parts.contains(name) {
            return false;
        }
        let Some(class) = self.quiet_type(of).class() else {
            return false;
        };
        let func = self.world.method(class, name).map(|func| self.world.func(func));
        func.is_some_and(|func| func.has(&self.world.units[func.scope.unit].module.exprs, CLASS_PART))
    }

    pub(super) fn only_asked<T>(&mut self, of: ast::ExprId, name: &Name, span: Span) -> Checked<Option<T>> {
        if self.classes_asked.contains(&of) || !self.is_class_part(of, name) {
            return Ok(None);
        }
        let text = format!("`{name}` is a class, and typethon keeps no class in a variable");
        let fix =
            Fix::help(format!("use it where it stands, as `issubclass(x.{name}, C)` or `x.{name}.__name__`"));
        self.fail_with(Code::UnsupportedSyntax, span, text, fix)
    }

    pub(super) fn type_attribute(
        &mut self,
        value: ast::ExprId,
        name: &Name,
        span: Span,
    ) -> Checked<Option<ExprId>> {
        let made = self.expr(value)?;
        if self.is_package(&self.of(made)) {
            let op = self.literal_int(10, span);
            let class = self.library(functions::PACKAGE_ONE, vec![op, made], span)?;
            return self.package_attribute(class, name, span).map(Some);
        }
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
        if let ExprKind::Into(inner) = self.tree[made].kind
            && self.of(made).class().is_some()
        {
            return self.exact_class(inner);
        }
        let of = self.of(made);
        let class = of.class()?;
        let is_open = matches!(of, Type::Class(..)) && self.world.classes[class].is_open;
        (!is_open).then_some(class)
    }

    pub(crate) fn expr_shown(&mut self, id: ast::ExprId) -> Checked<ExprId> {
        let Some(value) = self.asks_type(id) else {
            return self.or_shown(id);
        };
        let span = self.exprs[id].span;
        let made = self.expr(value)?;
        let made = self.any_behind(made);
        self.by_member(made, span, |cx, one| {
            let front = match cx.of(one).class() {
                Some(class) if cx.exact_class(one).is_none() => cx.told_by_object((class, FRONTS), one, span),
                class => {
                    let front = class.map_or_else(|| FRONT.to_owned(), |class| cx.front_of(class));
                    cx.text_literal(&front, span)
                }
            };
            let name = cx.type_name(one, span)?;
            let end = cx.text_literal("'>", span);
            let shown = cx.library(functions::STR_ADD, vec![front, name], span)?;
            cx.library(functions::STR_ADD, vec![shown, end], span)
        })
    }

    pub(crate) fn type_name(&mut self, made: ExprId, span: Span) -> Checked<ExprId> {
        let made = self.any_behind(made);
        let of = self.of(made);
        if self.world.is_any(&of) {
            return self.library(functions::ANY_KIND, vec![made], span);
        }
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
            let name = plain_name(&of);
            return Ok(self.text_literal(&name, span));
        };
        if self.scope.in_program() && !self.world.input.is_program && self.is_error(&of)? {
            return self.library(functions::ERROR_NAME, vec![made], span);
        }
        if self.exact_class(made).is_some() {
            let decl = self.world.infos[large(class.0)].decl;
            let name = self.world.python_name(decl);
            return Ok(self.text_literal(&name, span));
        }
        if self.world.func_type(&of).is_some() {
            return Ok(self.text_literal("function", span));
        }
        Ok(self.running_name(class, made, span))
    }

    pub(super) fn front_of(&self, class: ClassId) -> String {
        let decl = &self.world.class_decls[self.world.infos[large(class.0)].decl];
        if decl.in_program() { format!("{FRONT}{}.", home_part(&decl.decl.name)) } else { FRONT.to_owned() }
    }

    pub(crate) fn running_name(&mut self, class: ClassId, made: ExprId, span: Span) -> ExprId {
        self.told_by_object((class, NAMES), made, span)
    }

    fn told_by_object(&mut self, (class, what): (ClassId, &str), made: ExprId, span: Span) -> ExprId {
        let how = if what == NAMES { Derive::Name } else { Derive::Front };
        let func = self.world.derived(how, &self.world.own_type(class));
        self.world.reach(class, what, Vec::new(), None);
        self.add(ExprKind::Virtual(func, vec![made]), Type::Str, span)
    }

    pub(crate) fn static_name(&self, of: &Type) -> String {
        let Some(class) = of.class() else { return plain_name(of) };
        let decl = self.world.infos[large(class.0)].decl;
        let name = self.world.python_name(decl);
        let decl = &self.world.class_decls[decl];
        if decl.in_program() { format!("{}.{name}", home_part(&decl.decl.name)) } else { name.to_string() }
    }

    fn type_among(&mut self, first: ast::ExprId, second: ast::ExprId, span: Span) -> Checked<Option<ExprId>> {
        let (Some(value), Ast::Tuple(all) | Ast::List(all) | Ast::Set(all)) =
            (self.asks_type(first), &self.exprs[second].kind)
        else {
            return Ok(None);
        };
        let mut whole = self.truth_of(false, span);
        for class in all {
            let one = self.is_exactly(value, *class, span)?;
            whole = self.add(ExprKind::Or(whole, one), Type::Bool, span);
        }
        Ok(Some(whole))
    }

    pub(super) fn types_compared(
        &mut self,
        first: ast::ExprId,
        rest: &[(Compare, ast::ExprId)],
        span: Span,
    ) -> Checked<Option<ExprId>> {
        let [(op, second)] = rest else {
            return Ok(None);
        };
        if let Compare::In | Compare::NotIn = op {
            let found = self.type_among(first, *second, span)?;
            return Ok(found.map(|one| if *op == Compare::NotIn { self.not(one, span) } else { one }));
        }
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
            (Some(value), None) => {
                let made = self.is_exactly(value, *second, span)?;
                self.exactly_told((first, value), *second, is_not)?;
                made
            }
            (None, Some(value)) => self.is_exactly(value, first, span)?,
            _ => return Ok(None),
        };
        Ok(Some(if is_not { self.not(test, span) } else { test }))
    }

    pub(crate) fn type_test(
        &mut self,
        first: ast::ExprId,
        rest: &[(Compare, ast::ExprId)],
        span: Span,
    ) -> Checked<Option<Tested>> {
        let ([(op, class)], Some(value)) = (rest, self.asks_type(first)) else {
            return Ok(None);
        };
        let is_it = matches!(op, Compare::Is | Compare::Eq);
        if !is_it && !matches!(op, Compare::IsNot | Compare::NotEq) || self.asks_type(*class).is_some() {
            return Ok(None);
        }
        let Some(test) = self.types_compared(first, rest, span)? else {
            return Ok(None);
        };
        let made = self.expr(value)?;
        let made = self.any_behind(made);
        let of = self.of(made);
        let wanted = self.classes_tested(*class, &of)?;
        let (Some(spot), [wanted]) = (self.tested_spot(made), wanted.as_slice()) else {
            return Ok(Some((test, Sides::default())));
        };
        let yes = vec![(spot.clone(), wanted.clone())];
        let is_plain = wanted.class().is_none() && matches!(of, Type::Union(_));
        let no = if is_plain { vec![(spot, of.without(|one| one == wanted))] } else { Vec::new() };
        Ok(Some((test, if is_it { (yes, no) } else { (no, yes) })))
    }

    fn is_exactly(&mut self, value: ast::ExprId, class: ast::ExprId, span: Span) -> Checked<ExprId> {
        let made = self.expr(value)?;
        let made = self.any_behind(made);
        let of = self.of(made);
        let Some(wanted) = self.classes_tested(class, &of)?.pop() else {
            return Ok(self.truth_of(false, span));
        };
        if self.world.is_any(&of) {
            let name = self.text_literal(wanted.to_string().split('[').next().unwrap_or_default(), span);
            return self.library(functions::ANY_IS_KIND, vec![made, name], span);
        }
        if !matches!(of, Type::Union(_)) {
            return self.has_type(made, &wanted, span);
        }
        let is_wanted = |one: &&Type| **one == wanted || self.world.fits(&wanted, one);
        let all: Vec<&Type> = of.members().iter().filter(is_wanted).collect();
        self.any_member(made, &all, span, |cx, _, _, seen| cx.has_type(seen, &wanted, span))
    }

    fn exactly_told(
        &mut self,
        at: (ast::ExprId, ast::ExprId),
        class: ast::ExprId,
        is_not: bool,
    ) -> Checked<()> {
        let made = self.expr(at.1)?;
        let made = self.any_behind(made);
        let wanted = self.classes_tested(class, &self.of(made))?;
        self.one_answer(at, made, (&wanted, true, is_not))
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

    pub(super) fn type_number(&mut self, made: ExprId, span: Span) -> Checked<ExprId> {
        let of = self.of(made);
        let Some(class) = of.class() else {
            let text = format!("the type of this value is always {of}, so the comparison has one answer");
            let fix = Fix::help("leave the comparison out");
            return self.fail_with(Code::UnsupportedSyntax, span, text, fix);
        };
        if self.exact_class(made).is_some() {
            return Ok(self.literal_int(i64::from(class.0), span));
        }
        let func = self.world.derived(Derive::Number, &self.world.own_type(class));
        self.world.reach(class, NUMBERS, Vec::new(), None);
        Ok(self.add(ExprKind::Virtual(func, vec![made]), Type::Int, span))
    }
}

fn plain_name(of: &Type) -> String {
    match of {
        Type::None => "NoneType".to_owned(),
        Type::Tuple(_) => "tuple".to_owned(),
        Type::Func(_) => "function".to_owned(),
        other => other.to_string(),
    }
}
