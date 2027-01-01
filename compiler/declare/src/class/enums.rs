use std::sync::Arc;
use types::syntax::diagnostics::{Code, Fix, large};
use types::syntax::{self as ast, ExprKind as Ast, Literal, Name, Unary};
use types::{ClassId, Type};

use crate::func::funcs::has;
use crate::world::{World, in_program};

#[derive(Clone)]
pub enum Held {
    Known(Literal),
    Written(ast::ExprId),
}

pub struct Members {
    pub all: Vec<(Name, Held)>,
    pub aliases: Vec<(Name, usize)>,
    pub unit: usize,
    stands: Option<Type>,
    passes: bool,
    pub is_bits: bool,
}

impl Members {
    pub fn place(&self, name: &str) -> Option<usize> {
        let alias = self.aliases.iter().find(|(known, _)| **known == *name).map(|(_, at)| *at);
        self.all.iter().position(|(known, _)| **known == *name).or(alias)
    }

    pub fn has_written(&self) -> bool {
        self.all.iter().any(|(_, held)| matches!(held, Held::Written(_)))
    }

    pub fn known(&self) -> impl Iterator<Item = (&Name, &Literal)> {
        self.all.iter().filter_map(|(name, held)| match held {
            Held::Known(value) => Some((name, value)),
            Held::Written(_) => None,
        })
    }

    fn add(&mut self, name: &Name, held: Held, exprs: &ast::Exprs) -> Option<Name> {
        let is_same = |(_, other): &(Name, Held)| match (&held, other) {
            (Held::Known(value), Held::Known(other)) => is_equal(value, other),
            (Held::Written(id), Held::Written(other)) => is_written_equal(exprs, *id, *other),
            _ => false,
        };
        let names = |(known, _): &(Name, Held)| match &held {
            Held::Written(id) => matches!(&exprs[*id].kind, Ast::Name(name) if name == known),
            Held::Known(_) => false,
        };
        let twin = self.all.iter().find(|one| is_same(one)).map(|(known, _)| known.clone());
        match self.all.iter().position(|one| is_same(one) || names(one)) {
            Some(at) => self.aliases.push((name.clone(), at)),
            None => self.all.push((name.clone(), held)),
        }
        twin
    }

    fn next(&self, name: &Name) -> Literal {
        if self.stands == Some(Type::Str) {
            return Literal::Str(name.to_lowercase().into());
        }
        let numbers = self.all.iter().filter_map(|(_, held)| match held {
            Held::Known(Literal::Int(n)) => Some(*n),
            _ => None,
        });
        Literal::Int(numbers.max().unwrap_or(0) + 1)
    }
}

pub fn number(value: &Literal) -> Option<f64> {
    match value {
        Literal::Int(number) => number.to_string().parse().ok(),
        Literal::Bool(is) => Some(f64::from(u8::from(*is))),
        Literal::Float(number) => Some(*number),
        _ => None,
    }
}

fn is_equal(left: &Literal, right: &Literal) -> bool {
    left == right || number(left).is_some_and(|value| number(right) == Some(value))
}

fn is_written_equal(exprs: &ast::Exprs, left: ast::ExprId, right: ast::ExprId) -> bool {
    match (&exprs[left].kind, &exprs[right].kind) {
        (Ast::Literal(left), Ast::Literal(right)) => is_equal(left, right),
        (Ast::Unary(how, left), Ast::Unary(other, right)) => {
            how == other && is_written_equal(exprs, *left, *right)
        }
        (Ast::Tuple(left), Ast::Tuple(right)) => {
            left.len() == right.len()
                && left.iter().zip(right).all(|(left, right)| is_written_equal(exprs, *left, *right))
        }
        _ => false,
    }
}

pub(super) fn is_auto(exprs: &ast::Exprs, id: ast::ExprId) -> bool {
    matches!(&exprs[id].kind, Ast::Call(call) if call.args.is_empty() && has(exprs, &[call.callee], "auto"))
}

pub fn known(exprs: &ast::Exprs, id: ast::ExprId) -> Held {
    match &exprs[id].kind {
        Ast::Literal(value) => Held::Known(value.clone()),
        Ast::Unary(Unary::Neg, inner) => match exprs[*inner].kind {
            Ast::Literal(Literal::Int(n)) => Held::Known(Literal::Int(-n)),
            _ => Held::Written(id),
        },
        _ => Held::Written(id),
    }
}

impl World<'_> {
    pub fn members_of(&self, class: ClassId) -> Option<Arc<Members>> {
        self.infos[large(class.0)].members.clone()
    }

    pub fn is_members(&self, decl_at: usize) -> bool {
        self.lineage(decl_at).iter().any(|at| {
            let decl = &self.class_decls[*at];
            !decl.in_program() && has(&self.units[decl.unit].module.exprs, &decl.decl.decorators, "members")
        })
    }

    fn stood_for(&self, decl_at: usize) -> Option<(Type, bool)> {
        let line = self.lineage(decl_at);
        line.iter().find_map(|at| {
            let decl = &self.class_decls[*at];
            decl.decl.bases.iter().find_map(|base| match &self.units[decl.unit].module.exprs[*base].kind {
                Ast::Name(name) => Type::named(name).map(|of| (of, !decl.in_program())),
                _ => None,
            })
        })
    }

    pub(super) fn note_members(&mut self, class: ClassId, decl_at: usize) {
        if !self.is_members(decl_at) {
            return;
        }
        let stands = self.stood_for(decl_at);
        let passes = stands.as_ref().is_some_and(|(_, passes)| *passes);
        let stands = stands.map(|(of, _)| of);
        let is_bits = self.is_flag(decl_at);
        let bits = if is_bits { self.flag_values(decl_at) } else { Vec::new() };
        let decl = &self.class_decls[decl_at];
        let exprs = &self.units[decl.unit].module.exprs;
        let unit = decl.unit;
        let mut found = Members { all: Vec::new(), aliases: Vec::new(), unit, stands, passes, is_bits };
        let mut twins = Vec::new();
        for (name, value) in bits {
            found.add(&name, Held::Known(Literal::Int(value)), exprs);
        }
        for (name, value, span) in decl.decl.assigned(exprs).filter(|_| !is_bits) {
            if !name.starts_with('_') {
                let held =
                    if is_auto(exprs, value) { Held::Known(found.next(name)) } else { known(exprs, value) };
                twins.extend(found.add(name, held, exprs).map(|twin| (name.clone(), twin, span)));
            }
        }
        for (name, twin, span) in twins.into_iter().filter(|_| in_program(unit)) {
            let text =
                format!("`{name}` has the value of `{twin}`, which CPython makes another name for `{twin}`");
            let fix = Fix::help("give each member its own value");
            self.error_with(Code::InvalidClassDefinition, span, text, fix);
        }
        self.classes.0[large(class.0)].is_shared = true;
        self.infos[large(class.0)].members = Some(Arc::new(found));
    }

    pub fn passes_for(&self, of: &Type) -> Option<Type> {
        let members = self.members_of(of.class()?)?;
        members.stands.clone().filter(|_| members.passes)
    }

    pub fn stands_for(&self, of: &Type) -> Option<Type> {
        self.members_of(of.class()?)?.stands.clone()
    }
}
