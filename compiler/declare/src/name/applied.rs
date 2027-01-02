use resolve::Bound;
use types::FuncId;
use types::syntax::diagnostics::{Code, Edit, Fix};
use types::syntax::{self as ast, ExprKind as Ast, Name, StmtKind as Written};

use crate::func::funcs::has;
use crate::world::{PROGRAM, World};

impl World<'_> {
    pub(crate) fn decorator_imports(&mut self) {
        let mut all = Vec::new();
        decorators_of(&self.units[PROGRAM].module.body, &mut all);
        for id in all {
            let exprs = &self.units[PROGRAM].module.exprs;
            let named = match &exprs[id].kind {
                Ast::Call(call) => call.callee,
                _ => id,
            };
            if !self.absent_name(named) {
                self.not_applied(id);
            }
        }
        let body = &self.units[PROGRAM].module.body;
        for stmt in body {
            if let Written::Function(one) = &stmt.kind {
                one.decorators.iter().for_each(|id| self.only_called(one, *id));
            }
        }
        let mut typed = Vec::new();
        typed_decorators(&self.units[PROGRAM].module.body, &mut typed);
        typed.into_iter().for_each(|id| self.not_around(id));
    }

    fn decorating(&self, id: ast::ExprId) -> Option<(usize, Bound)> {
        match &self.units[PROGRAM].module.exprs[id].kind {
            Ast::Name(name) => self.bound(PROGRAM, name),
            Ast::Attribute(of, name) => self.member(self.module_at(PROGRAM, *of)?, name),
            _ => None,
        }
    }

    fn class_around(&self, id: ast::ExprId) -> Option<Name> {
        let callee = match &self.units[PROGRAM].module.exprs[id].kind {
            Ast::Call(call) => call.callee,
            _ => id,
        };
        let (unit, bound) = self.decorating(callee)?;
        let Bound::Class(at) = bound else { return None };
        (unit != PROGRAM).then(|| self.class_decls[self.units[unit].classes + at].decl.name.clone())
    }

    fn not_around(&mut self, id: ast::ExprId) {
        let Some(name) = self.class_around(id) else { return };
        let span = self.units[PROGRAM].module.exprs[id].span;
        let text = format!("`{name}` decorates only a plain function of the top level, as its one decorator");
        let help = "write a plain `def` at the top of the file, without `async`, for the part whose results it keeps";
        self.error_with(Code::UnsupportedSyntax, span, text, Fix::help(help));
    }

    fn not_outside(&mut self, id: ast::ExprId) {
        let unit = &self.units[PROGRAM];
        let exprs = &unit.module.exprs;
        let is_setter = matches!(&exprs[id].kind, Ast::Attribute(_, name) if **name == *"setter");
        let root = ast::root_name(exprs, id).and_then(|name| unit.found.bound(name));
        if is_setter || !matches!(root, Some(Bound::Value(_))) {
            return;
        }
        let (span, text) =
            (exprs[id].span, "a Python package decorates a method, a class or a function inside a function");
        let help = "decorate a function of the top level, or call the decorator on a function";
        self.error_with(Code::UnsupportedSyntax, span, text, Fix::help(help));
    }

    fn not_applied(&mut self, id: ast::ExprId) {
        let unit = &self.units[PROGRAM];
        let exprs = &unit.module.exprs;
        let Some(name) = ast::decorator_name(exprs, id) else {
            return self.not_outside(id);
        };
        let is_mark = match unit.found.bound(name) {
            Some(Bound::From(..) | Bound::Module(_)) => true,
            Some(_) => false,
            None => ["property", "staticmethod", "classmethod"].contains(&&**name),
        };
        if is_mark {
            return;
        }
        let (span, text) = (exprs[id].span, format!("`{name}` decorates a method or a class"));
        let fix =
            Fix::help(format!("decorate a function of the top level, or call `{name}` on the function"));
        self.error_with(Code::UnsupportedSyntax, span, text, fix);
    }

    pub(crate) fn runs_last(&mut self) -> Option<FuncId> {
        let mut units = self.units.iter().enumerate().skip(1);
        let (unit, at) = units.find_map(|(unit, of)| {
            let lasts = |(one, _): &(&ast::Function, _)| has(&of.module.exprs, &one.decorators, "runs_last");
            of.found.functions.iter().position(lasts).map(|at| (unit, at))
        })?;
        let id = self.plain(unit, at).ok()?;
        self.function(id);
        Some(id)
    }

    fn only_called(&mut self, one: &ast::Function, id: ast::ExprId) {
        let Some((unit, Bound::Function(at))) = self.decorating(id) else { return };
        if unit == PROGRAM || self.units[unit].found.functions[at].0.params.is_empty() {
            return;
        }
        let exprs = &self.units[PROGRAM].module.exprs;
        let sources = &self.input.sources;
        let (span, last) = (exprs[id].span, one.body.last().map_or(one.signature_end, |stmt| stmt.span));
        let call = format!("{}({})", sources.text(span), one.name);
        let edits = vec![
            Edit { span: sources.whole_lines(span), text: String::new() },
            Edit { span: last.at_end(), text: format!("\n\n\n{call}") },
        ];
        let text = format!("typethon calls `{}` only where a call is written", sources.text(span));
        let fix = Fix::safe(format!("write `{call}` below the function"), edits);
        self.error_with(Code::UnsupportedSyntax, span, text, fix);
    }
}

fn decorators_of(body: &[ast::Stmt], all: &mut Vec<ast::ExprId>) {
    for stmt in body {
        match &stmt.kind {
            Written::Function(one) => all.extend(&one.decorators),
            Written::Class(one) => {
                all.extend(&one.decorators);
                decorators_of(&one.body, all);
            }
            _ => {}
        }
    }
}

fn typed_decorators(body: &[ast::Stmt], all: &mut Vec<ast::ExprId>) {
    for stmt in body {
        match &stmt.kind {
            Written::Function(one) if one.result.is_some() => all.extend(&one.decorators),
            Written::Class(one) => typed_decorators(&one.body, all),
            _ => {}
        }
    }
}
