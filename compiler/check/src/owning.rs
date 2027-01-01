use std::collections::{BTreeMap, BTreeSet};

use types::syntax::diagnostics::{Applies, Edit, Fix, large};
use types::syntax::{self as ast, ExprKind, Name, Passing, StmtKind as Written};
use types::{FuncId, Mode};

use crate::flow::{each_expr, each_stmt};
use crate::setters::ClassDecl;
use crate::world::{PROGRAM, World};

pub(crate) const INOUT: &str = "inout";
pub(crate) const OWN: &str = "own";
const HELD_BY_ANOTHER: &str = "keep its name or its number in a list there, because one owner holds an object; only where every caller is done with the object, declare `self: own[Self]`";
const CHANGING: [&str; 6] = ["__call__", "__iter__", "__next__", "__getitem__", "__setitem__", "__delitem__"];
const LEFT: [&str; 5] = ["__init__", "__del__", "__enter__", "__exit__", "__post_init__"];

fn method<'a>(class: &ClassDecl<'a>, name: &str) -> Option<&'a ast::Function> {
    class.decl.body.iter().find_map(|stmt| match &stmt.kind {
        Written::Function(one) if *one.name == *name => Some(one),
        _ => None,
    })
}

impl<'a> World<'a> {
    fn written_by(&self, func: FuncId) -> Option<Vec<&'a ast::Function>> {
        let known = self.func(func);
        let (decl, Some(home)) = (known.decl?, known.home) else {
            return known.decl.map(|decl| vec![decl]);
        };
        let has = |class: &usize| method(&self.class_decls[*class], &decl.name).is_some();
        let decls = self.declared_with(home, has);
        Some(decls.into_iter().filter_map(|class| method(&self.class_decls[class], &decl.name)).collect())
    }

    pub(crate) fn overriding(&self, home: usize, name: &str) -> Vec<usize> {
        let is_it = |decl: &usize| {
            *decl != home
                && self.lineage(*decl).contains(&home)
                && self.class_decls[*decl].method(name).is_some()
        };
        (0..self.class_decls.len()).filter(is_it).collect()
    }

    fn declared_with(&self, home: usize, has: impl Fn(&usize) -> bool + Copy) -> Vec<usize> {
        let root = self.lineage(home).into_iter().rfind(has).unwrap_or(home);
        let below: Vec<usize> = (0..self.class_decls.len())
            .filter(|class| self.class_decls[*class].in_program() && self.lineage(*class).contains(&root))
            .collect();
        let fitted = self.classes.0.iter().zip(&self.infos).filter(|(_, info)| below.contains(&info.decl));
        let fits = fitted.flat_map(|(class, _)| &class.fits).map(|base| self.infos[large(base.0)].decl);
        let fits: BTreeSet<usize> = fits.filter(|decl| !below.contains(decl) && has(decl)).collect();
        below.into_iter().chain(fits).collect()
    }

    fn is_fixed(name: &str) -> bool {
        let is_special = name.starts_with("__") && name.ends_with("__") && !name.starts_with("__i");
        is_special && !CHANGING.contains(&name) && !LEFT.contains(&name)
    }

    fn no_contract(
        &self,
        decl: &ast::Function,
        param: &ast::Param,
        (how, is_method): (&str, bool),
    ) -> Option<Fix> {
        let (method, name) = (&decl.name, &param.name);
        if is_method && Self::is_fixed(method) {
            return Some(Fix::help(format!(
                "CPython calls `{method}` with objects others hold; work on a copy"
            )));
        }
        if param.passing == Passing::Rest {
            return Some(Fix::help(format!(
                "the call makes `*{name}` for this function alone; keep `copy.deepcopy({name})`"
            )));
        }
        if how == INOUT && param.default.is_some() {
            return Some(Fix::help(
                "an `inout[...]` parameter has no default; take the value from every caller",
            ));
        }
        let is_self = is_method && decl.params.first().is_some_and(|first| first.name == *name);
        (how == OWN && is_self && self.stores_whole(decl, name)).then(|| Fix::help(HELD_BY_ANOTHER))
    }

    fn stores_whole(&self, decl: &ast::Function, name: &Name) -> bool {
        let exprs = &self.units[PROGRAM].module.exprs;
        let is_it = |id: ast::ExprId| exprs[id].name() == Some(name);
        let mut found = false;
        each_stmt(&decl.body, &mut |stmt| {
            if let Written::Assign(targets, value) = &stmt.kind {
                found |= is_it(*value) && targets.iter().any(|id| exprs[*id].name().is_none());
            }
        });
        each_expr(exprs, &decl.body, &mut |id| {
            if let ExprKind::Call(call) = &exprs[id].kind
                && let ExprKind::Attribute(_, method) = &exprs[call.callee].kind
            {
                found |= matches!(&**method, "append" | "add") && call.args.iter().any(|arg| is_it(*arg));
            }
        });
        found
    }

    pub(crate) fn contract(&self, func: FuncId, name: &Name, how: &str) -> Option<Fix> {
        let (known, exprs) = (self.func(func), &self.units[self.func(func).scope.unit].module.exprs);
        let decl = known.decl?;
        let param = decl.params.iter().find(|param| param.name == *name)?;
        let is_none = |id: ast::ExprId| matches!(exprs[id].kind, ExprKind::Literal(ast::Literal::None));
        let how = if how == INOUT && param.default.is_some_and(is_none) { OWN } else { how };
        if let Some(refused) = self.no_contract(decl, param, (how, known.home.is_some())) {
            return Some(refused);
        }
        let written = self.written_by(func)?;
        let params: Vec<&ast::Param> =
            written.iter().filter_map(|one| one.params.iter().find(|param| param.name == *name)).collect();
        let is_bare = params.iter().any(|param| param.annotation.is_none());
        let (mut edits, is_turned) = self.contract_edits(&params, exprs, how);
        let needs = [("typethon", how, true), ("typing", "Self", is_bare)];
        for (module, what, _) in needs.iter().filter(|(_, _, is_needed)| *is_needed) {
            if self.special(known.scope.unit, what).is_none() {
                edits.extend(self.import_edit(known.scope.unit, &format!("from {module} import {what}")));
            }
        }
        let why = if how == OWN { "so the caller hands it over" } else { "so the caller sees the change" };
        let applies = if is_turned { Applies::Unsafe } else { Applies::Safe };
        Some(Fix { message: format!("declare it `{how}[...]`, {why}"), applies, edits })
    }

    fn contract_edits(&self, params: &[&ast::Param], exprs: &ast::Exprs, how: &str) -> (Vec<Edit>, bool) {
        let (mut edits, mut is_turned) = (Vec::new(), false);
        for param in params {
            let Some(annotation) = param.annotation else {
                edits.push(Edit { span: param.span.at_end(), text: format!(": {how}[Self]") });
                continue;
            };
            let span = exprs[annotation].span;
            let written = self.input.sources.text(span);
            if let (Some(inside), OWN) = (written.strip_prefix("inout["), how) {
                is_turned = true;
                edits.push(Edit { span, text: format!("own[{inside}") });
            } else if !written.starts_with("inout[") && !written.starts_with("own[") {
                edits.push(Edit { span, text: format!("{how}[{written}]") });
            }
        }
        (edits, is_turned)
    }

    pub(crate) fn owned_instead(&self) -> BTreeMap<(FuncId, usize), Fix> {
        let mut found = BTreeMap::new();
        for done in &self.done {
            let func = self.func(done.id);
            let params = func.params.iter().flatten().enumerate();
            let lent = params.filter(|(at, param)| {
                let is_self = *at == 0 && func.home.is_some();
                param.mode != Mode::Keep
                    && (!self.classes.is_shared(&param.kind) || self.classes.is_closure(&param.kind))
                    && (param.mode == Mode::Read || !is_self)
            });
            for (at, param) in lent.filter(|_| func.scope.in_program() && !func.is_broken) {
                let fix = self.contract(done.id, &param.name, OWN);
                found.extend(fix.map(|fix| ((done.id, at), fix)));
            }
        }
        found
    }
}
