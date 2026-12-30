use types::syntax::diagnostics::{Code, Edit, Fix, Span, large};
use types::syntax::{self as ast, Name};
use types::{ExprId, ExprKind, LocalId, Mode};

use crate::context::FnCx;
use crate::{Checked, Failed};

impl FnCx<'_, '_> {
    pub(crate) fn changeable(&mut self, place: ExprId) -> Checked<()> {
        let span = self.tree[place].span;
        let (mut at, mut seen) = (place, Vec::new());
        loop {
            at = match self.tree[at].kind {
                ExprKind::Field(of, _) => {
                    self.not_frozen(at, of)?;
                    of
                }
                ExprKind::Member(of) if matches!(self.tree[of].of, types::Type::Lent(_)) => {
                    return self.changes_lent(of, span);
                }
                ExprKind::Member(of) => of,
                ExprKind::Global(value) => return self.changes_value(value, span),
                ExprKind::Local(local) => match self.origins.get(&local) {
                    Some(_) if seen.contains(&local) => return Ok(()),
                    Some(from) => {
                        seen.push(local);
                        *from
                    }
                    None => return self.changes_local(local, span),
                },
                _ => return Ok(()),
            };
        }
    }

    fn changes_value(&mut self, at: usize, span: Span) -> Checked<()> {
        let name = self.world.value_name(at);
        let func = self.world.func(self.id);
        if self.globals.contains(&name) || func.scope.unit > 0 || func.decl.is_none() {
            return Ok(());
        }
        let text = format!("`{}` changes the module value `{name}`", func.name);
        let title = format!("declare `global {name}` in it");
        let fix = match self.body.first() {
            Some(first) => {
                let before = Span { start: 0, end: first.span.start, ..first.span };
                let before = self.world.input.sources.text(before);
                let indent = before.rsplit('\n').next().unwrap_or("");
                let edit = Edit { span: first.span.at_start(), text: format!("global {name}\n{indent}") };
                Fix::safe(title, vec![edit])
            }
            None => Fix::help(title),
        };
        self.fail_with(Code::ReadonlyGlobal, span, text, fix)
    }

    fn not_frozen(&mut self, place: ExprId, of: ExprId) -> Checked<()> {
        match self.data_of(&self.of(of)) {
            Some((data, class)) if data.is_frozen && !data.is_record => {
                let span = self.tree[place].span;
                let shown = self.world.input.sources.text(span);
                let text = format!("cannot change `{shown}`: `{class}` is a frozen dataclass");
                let fix = Fix::help(format!("build a new `{class}` with the changed value"));
                self.fail_with(Code::InvalidAssignment, span, text, fix)
            }
            _ => Ok(()),
        }
    }

    fn changes_local(&mut self, local: LocalId, span: Span) -> Checked<()> {
        let is_read = self.modes.get(large(local.0)) == Some(&Mode::Read);
        if !is_read {
            return Ok(());
        }
        let name = self.locals[large(local.0)].name.clone();
        if self.world.classes.is_shared(&self.locals[large(local.0)].kind) {
            return Ok(());
        }
        if self.changes_captured(large(local.0)) {
            return Err(Failed);
        }
        let text = format!("cannot change read-only parameter `{name}`");
        match self.declared_as(&name, "inout") {
            Some(fix) => self.fail_with(Code::ReadonlyParameter, span, text, fix),
            None => Err(Failed),
        }
    }

    fn declared_as(&self, name: &Name, how: &str) -> Option<Fix> {
        let func = self.world.func(self.id);
        let param = func.decl?.params.iter().find(|param| param.name == *name)?;
        let why = "so the caller sees the change";
        let written = match param.annotation {
            Some(id) => self.world.text(self.scope.unit, id).to_owned(),
            None => "Self".to_owned(),
        };
        let mut edits = match param.annotation {
            Some(id) => {
                vec![Edit { span: self.exprs[id].span, text: format!("{how}[{written}]") }]
            }
            None => vec![Edit { span: param.span.at_end(), text: format!(": {how}[{written}]") }],
        };
        edits.extend(self.imported("typethon", how));
        if param.annotation.is_none() {
            edits.extend(self.imported("typing", "Self"));
        }
        Some(Fix::safe(format!("declare it `{how}[...]`, {why}"), edits))
    }

    fn imported(&self, module: &str, name: &str) -> Option<Edit> {
        let unit = &self.world.units[self.scope.unit];
        if self.world.special(self.scope.unit, name).is_some() {
            return None;
        }
        let body = &unit.module.body;
        let is_text = |stmt: &ast::Stmt| {
            matches!(&stmt.kind, ast::StmtKind::Expr(id)
            if matches!(unit.module.exprs[*id].kind, ast::ExprKind::Literal(ast::Literal::Str(_))))
        };
        let first = body.iter().find(|stmt| !is_text(stmt))?;
        Some(Edit { span: first.span.at_start(), text: format!("from {module} import {name}\n") })
    }
}
