use types::syntax::diagnostics::{Applies, Code, Edit, Fix, Span, large};
use types::syntax::{self as ast, Binary, ExprKind as AstKind, Name, StmtKind as Ast};
use types::{ExprId, ExprKind, LocalId, StmtKind, Type};

use crate::flow::each_expr;
use crate::signatures::{annotated, as_float};
use crate::stmts::FnCx;
use crate::{Checked, Failed};

struct Given {
    made: ExprId,
    written: ast::ExprId,
}

impl<'a> FnCx<'_, 'a> {
    pub(crate) fn store(&mut self, stmt: &'a ast::Stmt) -> Checked<Vec<StmtKind>> {
        match &stmt.kind {
            Ast::Assign(targets, value) => self.assign(targets, *value, stmt.span),
            Ast::Annotated { target, annotation, value } => {
                let kind = annotated(self.world, self.unit, *annotation)?;
                self.declare(*target, kind, *value)
            }
            Ast::Augmented(target, op, value) => self.augmented(*target, *op, *value, stmt.span),
            _ => Err(Failed),
        }
    }

    fn assign(&mut self, targets: &[ast::ExprId], value: ast::ExprId, span: Span) -> Checked<Vec<StmtKind>> {
        let made = self.value(value)?;
        if let [target] = targets {
            return Ok(vec![self.set(*target, &Given { made, written: value })?]);
        }
        let of = self.tree[made].of.clone();
        let kept = self.hidden(of.clone(), span);
        let mut out = vec![StmtKind::Set(kept, made)];
        for target in targets {
            let made = self.add(ExprKind::Local(kept), of.clone(), span);
            out.push(self.set(*target, &Given { made, written: value })?);
        }
        Ok(out)
    }

    pub(crate) fn value(&mut self, id: ast::ExprId) -> Checked<ExprId> {
        let made = self.expr(id)?;
        if self.tree[made].of == Type::None {
            return self.unsupported("a variable that holds None", self.exprs[id].span);
        }
        Ok(made)
    }

    pub(crate) fn name_of(&mut self, target: ast::ExprId) -> Checked<&'a Name> {
        let exprs = self.exprs;
        match &exprs[target].kind {
            AstKind::Name(name) => Ok(name),
            _ => self.unsupported("this target of an assignment", exprs[target].span),
        }
    }

    fn set(&mut self, target: ast::ExprId, given: &Given) -> Checked<StmtKind> {
        let name = self.name_of(target)?;
        let got = self.tree[given.made].of.clone();
        if self.globals.contains(name) {
            let (at, wanted) = self.module_value(name).ok_or(Failed)?;
            self.fits(name, &wanted, given)?;
            if wanted == Type::Str && !self.world.input.is_program {
                let what = "a str of the module that a function gives another value, in a module of Python,";
                return self.unsupported(what, self.exprs[target].span);
            }
            return Ok(StmtKind::SetGlobal(at, given.made));
        }
        let local = match self.names.get(name) {
            Some(local) => {
                let wanted = self.locals[large(local.0)].kind.clone();
                let local = *local;
                self.fits(name, &wanted, given)?;
                local
            }
            None => self.bind(name, got, target),
        };
        Ok(StmtKind::Set(local, given.made))
    }

    pub(crate) fn bind(&mut self, name: &Name, kind: Type, target: ast::ExprId) -> LocalId {
        let local = self.local(name, kind, self.exprs[target].span);
        self.names.insert(name.clone(), local);
        local
    }

    fn fits(&mut self, name: &Name, wanted: &Type, given: &Given) -> Checked<()> {
        let got = self.tree[given.made].of.clone();
        if *wanted == got {
            return Ok(());
        }
        if wanted.is_unknown() {
            return Err(Failed);
        }
        let fix = match (wanted, &got) {
            (Type::Int, Type::Float) => self.started_as_float(name),
            (Type::Float, Type::Int) => as_float(self.world, self.unit, given.written),
            _ => self.renamed(name, &got, given.written),
        };
        let span = self.exprs[given.written].span;
        let text = format!("cannot assign {got} to `{name}` of type {wanted}");
        match fix {
            Some(fix) => self.fail_with(Code::InvalidAssignment, span, text, fix),
            None => self.fail(Code::InvalidAssignment, span, text),
        }
    }

    fn renamed(&self, name: &Name, got: &Type, written: ast::ExprId) -> Option<Fix> {
        let from = self.exprs[written].span.start;
        let at =
            self.body.iter().position(|s| matches!(s.kind, Ast::Assign(_, value) if value == written))?;
        let stmt = &self.body[at];
        let new = format!("{name}_{got}");
        let mut spans = Vec::new();
        let mut taken = false;
        each_expr(self.exprs, &self.body[at..], &mut |id| {
            let expr = &self.exprs[id];
            if let AstKind::Name(n) = &expr.kind {
                taken |= **n == *new;
                if n == name {
                    spans.push(expr.span);
                }
            }
        });
        let own_value = spans.iter().any(|s| s.start >= from && s.end <= stmt.span.end);
        if taken || own_value || self.names.contains_key(new.as_str()) {
            return None;
        }
        let edits = spans.into_iter().map(|span| Edit { span, text: new.clone() }).collect();
        Some(Fix::safe(format!("a variable keeps one type; name the new value `{new}`"), edits))
    }

    fn started_as_float(&self, name: &Name) -> Option<Fix> {
        let mut start = None;
        for stmt in self.body {
            if let Ast::Assign(targets, value) = &stmt.kind
                && let [target] = targets.as_slice()
                && matches!(&self.exprs[*target].kind, AstKind::Name(n) if n == name)
            {
                start = start.or(Some(*value));
            }
        }
        let mut fix = as_float(self.world, self.unit, start?)?;
        fix.message = fix.message.replace("make it a float", "start it as a float");
        fix.applies = Applies::Unsafe;
        Some(fix)
    }

    fn declare(
        &mut self,
        target: ast::ExprId,
        kind: Type,
        value: Option<ast::ExprId>,
    ) -> Checked<Vec<StmtKind>> {
        let name = self.name_of(target)?;
        if self.names.contains_key(name) || self.globals.contains(name) {
            let text = format!("`{name}` already has a type");
            let fix = Fix::help("write the type where the variable is first assigned");
            return self.fail_with(Code::InvalidAssignment, self.exprs[target].span, text, fix);
        }
        let made = value.map(|id| self.expr(id).map(|made| (id, made))).transpose();
        let local = self.bind(name, kind.clone(), target);
        let Some((written, made)) = made? else {
            return Ok(Vec::new());
        };
        let got = self.tree[made].of.clone();
        if got == kind {
            return Ok(vec![StmtKind::Set(local, made)]);
        }
        let text = format!("cannot assign {got} to `{name}` of type {kind}");
        let other = Fix::help(format!("annotate `{name}: {got}`, or give it a value of type {kind}"));
        let as_float = if kind == Type::Float { as_float(self.world, self.unit, written) } else { None };
        self.fail_with(Code::InvalidAssignment, self.exprs[written].span, text, as_float.unwrap_or(other))
    }

    fn augmented(
        &mut self,
        to: ast::ExprId,
        op: Binary,
        by: ast::ExprId,
        span: Span,
    ) -> Checked<Vec<StmtKind>> {
        let name = self.name_of(to)?;
        let left = self.expr(to)?;
        let right = self.expr(by)?;
        let made = self.combined(op, left, right, span)?;
        let (wanted, got) = (self.tree[left].of.clone(), self.tree[made].of.clone());
        if wanted != got {
            let text = format!("this would change the type from {wanted} to {got}");
            let fix =
                self.started_as_float(name).unwrap_or(Fix::help("give the new value a name of its own"));
            return self.fail_with(Code::InvalidAssignment, span, text, fix);
        }
        Ok(vec![self.set(to, &Given { made, written: by })?])
    }

    pub(crate) fn module_value(&self, name: &str) -> Option<(usize, Type)> {
        let found = &self.world.units[self.unit].found;
        let at = found.constant(name)?;
        Some((at, crate::signatures::literal_type(&found.constants[at].value)))
    }
}
