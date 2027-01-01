use std::collections::BTreeSet;
use types::syntax::{self as ast, ExprId, ExprKind as Ast, Exprs, Many, Name, StmtKind};
use types::{FuncId, Mode, Type};

use crate::read::flow::{each_expr, each_stmt};
use crate::read::given::names_in;
use crate::world::World;

struct Parts<'a> {
    exprs: &'a Exprs,
    known: BTreeSet<Name>,
}

impl Parts<'_> {
    fn is_part(&self, id: ExprId) -> bool {
        match &self.exprs[id].kind {
            Ast::Name(name) => self.known.contains(name),
            Ast::Attribute(of, _) | Ast::Subscript(of, _) => self.is_part(*of),
            _ => false,
        }
    }

    fn holds_parts(&self, id: ExprId) -> bool {
        match &self.exprs[id].kind {
            Ast::Call(call) => match &self.exprs[call.callee].kind {
                Ast::Name(name) => {
                    let keeps =
                        ["iter", "reversed", "enumerate", "zip", "filter", "sorted"].contains(&&**name);
                    keeps && call.args.iter().any(|arg| self.holds_parts(*arg))
                }
                Ast::Attribute(of, name) => ["values", "items"].contains(&&**name) && self.is_part(*of),
                _ => false,
            },
            Ast::Many { how: Many::Each | Many::List, made, over, .. } => {
                let mut inside = Parts { exprs: self.exprs, known: self.known.clone() };
                for one in over {
                    inside.enter(one.target, one.items);
                }
                inside.is_part(*made)
            }
            _ => self.is_part(id),
        }
    }

    fn enter(&mut self, target: ExprId, items: ExprId) {
        if self.holds_parts(items) {
            names_in(self.exprs, target, &mut self.known);
        }
    }

    fn told(&mut self, body: &[ast::Stmt]) {
        let mut found = Vec::new();
        each_stmt(body, &mut |stmt| match &stmt.kind {
            StmtKind::For { target, items, .. } => found.push((*target, *items, true)),
            StmtKind::Assign(targets, value) => found.push((targets[0], *value, false)),
            _ => {}
        });
        for (target, value, loops) in found {
            if loops {
                self.enter(target, value);
            } else if self.is_part(value) {
                names_in(self.exprs, target, &mut self.known);
            }
        }
    }

    fn lented(&self, world: &World, of: &Type, given: ExprId) -> Type {
        if let (Type::Tuple(all), Ast::Tuple(parts)) = (of, &self.exprs[given].kind)
            && all.len() == parts.len()
        {
            let one = |(of, part): (&Type, &ExprId)| self.lented(world, of, *part);
            return Type::Tuple(all.iter().zip(parts).map(one).collect());
        }
        if self.is_part(given) { world.lented(of) } else { of.clone() }
    }
}

impl World<'_> {
    pub(super) fn yielded_parts(&self, id: FuncId, gives: &Type) -> Type {
        let func = self.func(id);
        if self.classes.is_shared(gives) || !func.scope.in_program() {
            return gives.clone();
        }
        let exprs = &self.units[func.scope.unit].module.exprs;
        let (Some(decl), Some(params)) = (func.decl, &func.params) else {
            return gives.clone();
        };
        let lent = decl.params.iter().zip(params).filter(|(_, known)| known.mode != Mode::Keep);
        let known = lent.map(|(param, _)| param.name.clone()).collect();
        let mut parts = Parts { exprs, known };
        parts.told(func.body);
        let mut found = Vec::new();
        each_expr(exprs, func.body, &mut |id| match exprs[id].kind {
            Ast::Yield(Some(value)) => found.push(parts.lented(self, gives, value)),
            Ast::YieldFrom(items) if parts.holds_parts(items) => found.push(self.lented(gives)),
            Ast::YieldFrom(_) => found.push(gives.clone()),
            _ => {}
        });
        if let (true, [.., ast::Stmt { kind: StmtKind::Return(Some(value)), .. }]) =
            (found.is_empty(), func.body)
        {
            found.push(if parts.holds_parts(*value) { self.lented(gives) } else { gives.clone() });
        }
        match found.split_first() {
            Some((first, rest)) if rest.iter().all(|one| one == first) => first.clone(),
            _ => gives.clone(),
        }
    }
}
