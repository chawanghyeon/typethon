use types::syntax::diagnostics::{Code, Fix, Span, small};
use types::syntax::{self as ast, Binary, ExprKind as Ast, Literal, Many, Name};
use types::{ClassId, ExprId, ExprKind, Type};

use crate::context::FnCx;
use crate::displays::Step;
use crate::enums::{Members, is_auto};
use crate::funcs::has;
use crate::world::World;
use crate::world::in_program;
use crate::{Checked, Failed};

const MOST: i64 = 1 << 62;

fn is_single(value: i64) -> bool {
    value > 0 && value & (value - 1) == 0
}

fn valued(exprs: &ast::Exprs, id: ast::ExprId, known: &[(Name, i64)]) -> Result<i64, ast::ExprId> {
    let found = match &exprs[id].kind {
        Ast::Literal(Literal::Int(number)) => Some(*number),
        Ast::Name(name) => known.iter().find(|(one, _)| one == name).map(|(_, value)| *value),
        Ast::Binary(how, left, right) => {
            let (left, right) = (valued(exprs, *left, known)?, valued(exprs, *right, known)?);
            match how {
                Binary::BitOr => Some(left | right),
                Binary::BitAnd => Some(left & right),
                Binary::BitXor => Some(left ^ right),
                _ => None,
            }
        }
        _ if is_auto(exprs, id) => {
            let last = known.iter().map(|(_, value)| *value).max();
            Some(last.map_or(1, |last| 1 << (64 - last.leading_zeros())))
        }
        _ => None,
    };
    found.filter(|value| (0..MOST).contains(value)).ok_or(id)
}

impl World<'_> {
    pub(crate) fn is_flag(&self, decl_at: usize) -> bool {
        self.lineage(decl_at).iter().any(|at| {
            let decl = &self.class_decls[*at];
            !decl.in_program() && has(&self.units[decl.unit].module.exprs, &decl.decl.decorators, "bits")
        })
    }

    pub(crate) fn flag_values(&mut self, decl_at: usize) -> Vec<(Name, i64)> {
        let (unit, decl) = (self.class_decls[decl_at].unit, self.class_decls[decl_at].decl);
        let exprs = &self.units[unit].module.exprs;
        let mut known: Vec<(Name, i64)> = Vec::new();
        for (name, value, _) in decl.assigned(exprs) {
            match valued(exprs, value, &known) {
                Ok(value) => known.push((name.clone(), value)),
                Err(at) => {
                    let text = "the value of a flag is an int, `auto()`, an earlier member, or `|`, `&` and `^` of them";
                    self.error(Code::InvalidClassDefinition, exprs[at].span, text);
                    return known;
                }
            }
        }
        let all = known.iter().fold(0, |mask, (_, value)| mask | value);
        let single =
            known.iter().filter(|(_, value)| is_single(*value)).fold(0, |mask, (_, value)| mask | value);
        if in_program(unit) && (all != single || single == 0) {
            let text = "every bit of a flag value is the value of a member with that one bit";
            let fix = Fix::help("add a member for each single bit that a combined member uses");
            let (_, span) = self.units[unit].found.classes[decl_at - self.units[unit].classes];
            let span = self.past_decorators(&decl.decorators, span);
            self.error_with(Code::InvalidClassDefinition, span, text, fix);
        }
        known
    }
}

impl FnCx<'_, '_> {
    pub(crate) fn bits_of(&mut self, of: ExprId, value: ExprId, span: Span) -> Checked<ExprId> {
        let made = self.of(of);
        self.fitted(value, &Type::Int).ok_or(Failed)?;
        Ok(self.add(ExprKind::Make(vec![value]), made, span))
    }

    pub(crate) fn members_shown(&mut self, of: ExprId, span: Span) -> Checked<ExprId> {
        let class = self.of(of).class().ok_or(Failed)?;
        let members = self.world.members_of(class).ok_or(Failed)?;
        let mut steps = Vec::new();
        for (name, value) in members.numbers() {
            let sides = vec![self.text_literal(&name, span), self.literal_int(value, span)];
            let of = Type::Tuple([Type::Str, Type::Int].into());
            steps.push(Step::of(self.add(ExprKind::Make(sides), of, span)));
        }
        self.filled(Many::List, steps, Vec::new(), span)
    }

    pub(crate) fn no_bits(&mut self, class: ClassId, span: Span) -> ExprId {
        let zero = self.literal_int(0, span);
        self.add(ExprKind::Make(vec![zero]), self.world.own_type(class), span)
    }

    pub(crate) fn flag_made(&mut self, class: ClassId, by: ast::ExprId, span: Span) -> Checked<ExprId> {
        let made = self.expr(by)?;
        if self.of(made) == self.world.own_type(class) {
            return Ok(made);
        }
        if self.of(made) != Type::Int {
            let text = format!("`{}` takes int, got {}", self.world.classes[class].name, self.of(made));
            return self.fail(Code::InvalidArgumentType, self.exprs[by].span, text);
        }
        let none = self.no_bits(class, span);
        self.part_of(none, "made", vec![made], span)
    }
}

impl Members {
    fn numbers(&self) -> Vec<(Name, i64)> {
        self.known()
            .filter_map(|(name, value)| match value {
                Literal::Int(number) => Some((name.clone(), *number)),
                _ => None,
            })
            .collect()
    }

    pub(crate) fn bit(&self, at: usize) -> i64 {
        match self.known().nth(at) {
            Some((_, Literal::Int(number))) if self.is_bits => *number,
            _ => i64::from(small(at)),
        }
    }
}
