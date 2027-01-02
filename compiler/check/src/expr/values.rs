use resolve::{Load, ModuleValue};
use types::syntax::diagnostics::{Code, Fix, Span, small};
use types::syntax::{self as ast, Name};
use types::{ExprKind, FuncId, Hold, LocalId, Stmt, StmtKind, Type};

use crate::context::FnCx;
use crate::{Checked, Failed};
use declare::func::funcs::{Func, Scope};
use declare::func::signatures::told_mismatch;
use declare::world::PROGRAM;

impl<'a> FnCx<'_, 'a> {
    pub(crate) fn module_values(&mut self) -> Vec<Stmt> {
        let mut out = Vec::new();
        for unit in 1..self.world.units.len() {
            let first = self.world.units[unit].values;
            let count = self.world.units[unit].found.values.len();
            (first..first + count).for_each(|at| out.extend(self.value_loaded(at)));
        }
        let span = self.world.input.program.span.at_start();
        out.extend(self.errors_offered(span).into_iter().map(|kind| Stmt { kind, span }));
        let loads = std::mem::take(&mut self.world.units[PROGRAM].found.loads);
        for load in &loads {
            match load {
                Load::Value(at) => {
                    out.extend(self.value_loaded(*at));
                    out.extend(self.value_offered(*at));
                }
                Load::Run(stmt, gives) => {
                    let made = self.run_loaded(stmt, gives);
                    let found = made.unwrap_or_default().into_iter();
                    out.extend(found.map(|kind| Stmt { kind, span: stmt.span }));
                }
            }
        }
        self.world.units[PROGRAM].found.loads = loads;
        self.world.loading = None;
        out.extend(self.exports_sent());
        out
    }

    fn value_loaded(&mut self, at: usize) -> Option<Stmt> {
        let value = &self.world.values[at];
        let unit = &self.world.units[value.unit];
        let written: &ModuleValue = &unit.found.values[value.at];
        let literal = written.start.as_ref().map(declare::func::signatures::literal_type);
        if literal.is_some() && value.kind == literal {
            return None;
        }
        self.until = at;
        self.scope.unit = value.unit;
        self.exprs = &unit.module.exprs;
        let span = self.exprs[written.written].span;
        self.world.loading = Some((span, Some(written.name.clone())));
        if let Ok(kind) = self.module_value_made(at) {
            return Some(Stmt { kind, span });
        }
        self.world.values[at].kind.get_or_insert(Type::Unknown);
        None
    }

    fn run_loaded(&mut self, stmt: &'a ast::Stmt, gives: &[usize]) -> Checked<Vec<StmtKind>> {
        self.world.loading = Some((stmt.span, None));
        self.scope.unit = 0;
        let mut func = Func::new(Scope::default(), "<module>".into(), stmt.span);
        func.body = std::slice::from_ref(stmt);
        func.symbol = format!("module.run{}", stmt.span.start).into();
        func.loads = gives.iter().map(|at| self.world.value_name(*at)).collect();
        let id = FuncId(small(self.world.funcs.len()));
        self.world.funcs.push(func);
        self.world.function(id);
        let result = self.world.func(id).result.clone().unwrap_or(Type::Unknown);
        let kinds = match &result {
            Type::Tuple(all) if all.len() == gives.len() => all.to_vec(),
            _ => vec![Type::Unknown; gives.len()],
        };
        for (at, kind) in gives.iter().zip(&kinds) {
            self.world.values[*at].kind = Some(kind.clone());
        }
        if kinds.iter().any(Type::is_unknown) {
            return Err(Failed);
        }
        let call = self.add(ExprKind::Call(id, Vec::new()), result, stmt.span);
        if gives.is_empty() {
            return Ok(vec![StmtKind::Expr(call)]);
        }
        let (local, read) = self.kept(call);
        let mut out = vec![StmtKind::Set(local, call)];
        for (part, (at, kind)) in gives.iter().zip(kinds).enumerate() {
            let place = self.add(ExprKind::Global(*at), kind.clone(), stmt.span);
            let value = self.add(ExprKind::Field(read, part), kind, stmt.span);
            out.push(StmtKind::Store(place, value));
        }
        Ok(out)
    }

    pub(crate) fn loaded(&mut self) -> Option<Stmt> {
        let func = self.world.func(self.id);
        let (names, span) = (func.loads.clone(), func.span);
        if &*func.name == "<module>" && func.scope.in_program() {
            self.no_lasting_locals(&names);
        }
        if names.is_empty() || !self.reached {
            return None;
        }
        let read = |cx: &mut Self, name: &Name| {
            let local: LocalId = cx.names.get(name).copied()?;
            Some(cx.local_read(local, span))
        };
        let parts = names.iter().map(|name| read(self, name)).collect::<Option<Vec<_>>>()?;
        let kinds: Vec<Type> = parts.iter().map(|part| self.of(*part)).collect();
        let result = Type::Tuple(kinds.into());
        self.world.func_mut(self.id).result = Some(result.clone());
        self.reached = false;
        let made = self.add(ExprKind::Make(parts), result, span);
        Some(Stmt { kind: StmtKind::Return(Some(made)), span })
    }

    fn no_lasting_locals(&mut self, given: &[Name]) {
        let lasts = |at: &usize| {
            let local = &self.locals[*at];
            let is_own = local.hold == Hold::Own && !local.name.is_empty() && !given.contains(&local.name);
            is_own && self.seen_to_end(LocalId(small(*at)))
        };
        let found: Vec<(Name, Span)> = (0..self.locals.len())
            .filter(lasts)
            .map(|at| (self.locals[at].name.clone(), self.locals[at].span))
            .collect();
        for (name, span) in found {
            let text =
                format!("`{name}` ends with this statement, but CPython keeps it until the program ends");
            let help = Fix::help(format!("give `{name}` its value in a function"));
            self.world.error_with(Code::InvalidTopLevel, span, text, help);
        }
    }

    fn module_value_made(&mut self, at: usize) -> Checked<StmtKind> {
        let value = &self.world.values[at];
        let written = &self.world.units[value.unit].found.values[value.at];
        let (id, name, kind) = (written.written, written.name.clone(), value.kind.clone());
        if kind.as_ref().is_some_and(Type::is_unknown) {
            return Err(Failed);
        }
        let is_open = self.world.takes_items(value.unit, written.annotation);
        let is_ordered = self.world.takes_order(value.unit, written.annotation);
        let made = if is_open {
            self.items_for(id, kind.as_ref(), is_ordered)
        } else {
            self.expected(id, kind.as_ref())
        }?;
        let got = self.slot(made);
        if kind.is_none() && self.is_open_type(&got) && self.scope.in_program() {
            self.world.open_value(at, Vec::new());
            return Err(Failed);
        }
        let kind = kind.unwrap_or(got.clone());
        self.world.values[at].kind = Some(kind.clone());
        let span: Span = self.exprs[id].span;
        let Some(made) = self.fitted(made, &kind) else {
            if let Some(failed) = self.not_a_part(&self.told_of(made), &kind, span) {
                return Err(failed);
            }
            let text = told_mismatch(&name, &kind, &got);
            return self.fail(Code::InvalidAssignment, span, text);
        };
        let place = self.add(ExprKind::Global(at), kind, span);
        Ok(StmtKind::Store(place, made))
    }
}
