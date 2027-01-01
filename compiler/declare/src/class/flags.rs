use types::syntax::diagnostics::{Code, Fix, small};
use types::syntax::{self as ast, Binary, ExprKind as Ast, Literal, Name};

use crate::class::enums::{Members, is_auto};
use crate::func::funcs::has;
use crate::world::{World, in_program};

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
    pub fn is_flag(&self, decl_at: usize) -> bool {
        self.lineage(decl_at).iter().any(|at| {
            let decl = &self.class_decls[*at];
            !decl.in_program() && has(&self.units[decl.unit].module.exprs, &decl.decl.decorators, "bits")
        })
    }

    pub(super) fn flag_values(&mut self, decl_at: usize) -> Vec<(Name, i64)> {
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

impl Members {
    pub fn numbers(&self) -> Vec<(Name, i64)> {
        self.known()
            .filter_map(|(name, value)| match value {
                Literal::Int(number) => Some((name.clone(), *number)),
                _ => None,
            })
            .collect()
    }

    pub fn bit(&self, at: usize) -> i64 {
        match self.known().nth(at) {
            Some((_, Literal::Int(number))) if self.is_bits => *number,
            _ => i64::from(small(at)),
        }
    }
}
