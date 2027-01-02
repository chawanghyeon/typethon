use std::collections::BTreeSet;
use types::syntax::diagnostics::{Code, Fix, Span};
use types::syntax::{self as ast, ExprKind, Function, Name, Passing, Stmt};

use crate::class::bases::Decl;
use crate::func::funcs::has;
use crate::func::goes::has_yield;
use crate::read::flow::{each_expr, each_stmt};
use crate::world::{PROGRAM, World};

const SETTER: &str =
    "a setter is `@name.setter` on a method of that name, right after the `@property` it sets";

const EAGER: [&str; 18] = [
    "iter",
    "map",
    "filter",
    "zip",
    "enumerate",
    "reversed",
    "range",
    "dict",
    "frozenset",
    "list",
    "set",
    "sorted",
    "tuple",
    "abs",
    "bool",
    "len",
    "repr",
    "str",
];

const FILLS: [&str; 8] = ["add", "append", "extend", "insert", "reverse", "setdefault", "sort", "update"];

const QUIET: [&str; 13] = [
    "get",
    "items",
    "keys",
    "values",
    "split",
    "strip",
    "lower",
    "upper",
    "splitlines",
    "join",
    "replace",
    "startswith",
    "endswith",
];

fn inside_contract(exprs: &ast::Exprs, id: ast::ExprId) -> ast::ExprId {
    let is_contract =
        |of: ast::ExprId| exprs[of].name().is_some_and(|name| ["own", "inout", "borrow"].contains(&&**name));
    match &exprs[id].kind {
        ExprKind::Subscript(form, held) if is_contract(*form) => *held,
        _ => id,
    }
}

impl World<'_> {
    pub fn runs_unseen(&self, unit: usize, body: &[Stmt]) -> bool {
        let exprs = &self.units[unit].module.exprs;
        let mut made = BTreeSet::new();
        let mut is_quiet = true;
        each_stmt(body, &mut |stmt| {
            let (target, value) = match &stmt.kind {
                ast::StmtKind::Assign(all, value) => (all.first(), Some(*value)),
                ast::StmtKind::Annotated { target, value, .. } => (Some(target), *value),
                ast::StmtKind::Return(_) | ast::StmtKind::Expr(_) | ast::StmtKind::If { .. } => return,
                ast::StmtKind::For { .. } | ast::StmtKind::Pass => return,
                _ => (None, None),
            };
            let Some(name) = target.and_then(|id| exprs[*id].name()) else {
                is_quiet = false;
                return;
            };
            let is_table = |id: ast::ExprId| {
                matches!(exprs[id].kind, ExprKind::List(_) | ExprKind::Dict(_) | ExprKind::Set(_))
            };
            if value.is_some_and(is_table) {
                made.insert(name.clone());
            }
        });
        each_expr(exprs, body, &mut |id| {
            if let ExprKind::Call(call) = &exprs[id].kind {
                is_quiet &= match &exprs[call.callee].kind {
                    ExprKind::Name(name) => EAGER.contains(&&**name) || self.is_generator(name),
                    ExprKind::Attribute(of, name) => {
                        let is_own = exprs[*of].name().is_some_and(|name| made.contains(name));
                        QUIET.contains(&&**name) || (is_own && FILLS.contains(&&**name))
                    }
                    _ => false,
                };
            }
        });
        is_quiet
    }

    fn is_generator(&self, name: &str) -> bool {
        let unit = &self.units[PROGRAM];
        let mut all = unit.found.functions.iter().map(|(decl, _)| decl);
        all.any(|decl| *decl.name == *name && has_yield(&unit.module.exprs, &decl.body))
    }
}

fn tests_class(exprs: &ast::Exprs, body: &[Stmt], (param, class): (&Name, &Name)) -> bool {
    let is = |id: ast::ExprId, name: &Name| exprs[id].name() == Some(name);
    let mut found = false;
    each_expr(exprs, body, &mut |id| {
        if let ExprKind::Call(call) = &exprs[id].kind
            && let [value, wanted] = call.args[..]
        {
            let asks = exprs[call.callee].name().is_some_and(|name| **name == *"isinstance");
            found |= asks && is(value, param) && is(wanted, class);
        }
    });
    found
}

fn only_negates(exprs: &ast::Exprs, method: &Function) -> bool {
    let returned = method.body.iter().find_map(|stmt| match stmt.kind {
        ast::StmtKind::Return(value) => value,
        _ => None,
    });
    *method.name == *"__ne__"
        && returned.is_some_and(|id| matches!(exprs[id].kind, ExprKind::Unary(ast::Unary::Not, _)))
}

impl World<'_> {
    pub(crate) fn told_pairs(&mut self, of: &Decl) {
        for (at, stmt) in of.decl.body.iter().enumerate() {
            let ast::StmtKind::Function(method) = &stmt.kind else { continue };
            if !stmt.span.in_program() {
                continue;
            }
            if let Some((param, span)) = self.compared_blindly(of, method, stmt.span) {
                let (name, class) = (&method.name, &of.decl.name);
                let text = format!(
                    "`{name}` compares objects of `{class}`, so it starts by testing the class of `{param}`"
                );
                let help = format!("start with `if not isinstance({param}, {class}): return NotImplemented`");
                self.error_with(Code::InvalidClassDefinition, span, text, Fix::help(help));
            } else if has(of.exprs, &method.decorators, "setter") {
                self.told_setter(of, method, &of.decl.body[..at]);
            }
        }
    }

    fn compared_blindly(&self, of: &Decl, method: &Function, span: Span) -> Option<(Name, Span)> {
        let [_, other] = &method.params[..] else { return None };
        let asks = ["__eq__", "__ne__"].contains(&&*method.name) && other.passing != Passing::Rest;
        let is_open =
            other.annotation.and_then(|id| of.exprs[id].name()).is_some_and(|name| **name == *"object");
        let is_apart = asks && is_open && !tests_class(of.exprs, &method.body, (&other.name, &of.decl.name));
        let is_apart = is_apart && !only_negates(of.exprs, method);
        is_apart.then(|| (other.name.clone(), self.past_decorators(&method.decorators, span)))
    }

    fn told_setter(&mut self, of: &Decl, method: &Function, before: &[Stmt]) {
        let Some(mark) = method.decorators.first() else { return };
        let ExprKind::Attribute(owner, _) = &of.exprs[*mark].kind else { return };
        let getter = before.iter().find_map(|stmt| match &stmt.kind {
            ast::StmtKind::Function(one) => {
                (one.name == method.name && has(of.exprs, &one.decorators, "property")).then_some(one)
            }
            _ => None,
        });
        let Some(getter) =
            getter.filter(|_| method.decorators.len() == 1 && of.exprs[*owner].name() == Some(&method.name))
        else {
            return self.error(Code::InvalidClassDefinition, of.exprs[*mark].span, SETTER);
        };
        let taken = method.params.get(1).and_then(|param| param.annotation);
        let (Some(taken), Some(given)) = (taken, getter.result) else { return };
        let text = |id: ast::ExprId| self.input.sources.text(of.exprs[inside_contract(of.exprs, id)].span);
        let (takes, gives) = (text(taken), text(given));
        if takes != gives {
            let text = format!("the setter takes `{takes}`, but the property gives `{gives}`");
            self.error(Code::InvalidClassDefinition, of.exprs[taken].span, text);
        }
    }
}
