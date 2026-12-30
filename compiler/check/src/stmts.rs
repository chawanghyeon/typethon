use std::collections::{HashMap, HashSet};

use types::syntax::diagnostics::{Code, Fix, Span, large, small};
use types::syntax::{self as ast, ExprKind as AstKind, Literal, Name, StmtKind as Ast};
use types::{Error, ExprId, ExprKind, FuncId, Function, Local, LocalId, Stmt, StmtKind, Tree, Type};

use crate::evidence::literal_result;
use crate::flow::{each_expr, each_stmt, passes_end};
use crate::signatures::result_fix;
use crate::world::World;
use crate::{Checked, Failed};

const RAISED: [&str; 7] = [
    "ArithmeticError",
    "AssertionError",
    "Exception",
    "OverflowError",
    "RuntimeError",
    "ValueError",
    "ZeroDivisionError",
];

pub(crate) struct FnCx<'w, 'a> {
    pub(crate) world: &'w mut World<'a>,
    pub(crate) id: FuncId,
    pub(crate) unit: usize,
    pub(crate) exprs: &'a ast::Exprs,
    pub(crate) body: &'a [ast::Stmt],
    pub(crate) tree: Tree,
    pub(crate) locals: Vec<Local>,
    pub(crate) names: HashMap<Name, LocalId>,
    pub(crate) stored: HashSet<Name>,
    pub(crate) globals: HashSet<Name>,
    pub(crate) loops: usize,
}

impl<'w, 'a> FnCx<'w, 'a> {
    pub(crate) fn new(world: &'w mut World<'a>, id: FuncId) -> Self {
        let func = &world.funcs[large(id.0)];
        let (unit, body) = (func.unit, func.body);
        let exprs = &world.units[unit].module.exprs;
        let params = func.params.clone().unwrap_or_default();
        let span = func.span;
        let mut cx = Self {
            world,
            id,
            unit,
            exprs,
            body,
            tree: Tree::default(),
            locals: Vec::new(),
            names: HashMap::new(),
            stored: stored(exprs, body),
            globals: HashSet::new(),
            loops: 0,
        };
        if cx.world.funcs[large(id.0)].decl.is_none() {
            let constants = &cx.world.units[unit].found;
            cx.globals = cx.stored.iter().filter(|n| constants.constant(n).is_some()).cloned().collect();
        }
        for param in params {
            let local = cx.local(&param.name, param.kind, span);
            cx.names.insert(param.name, local);
        }
        cx
    }

    pub(crate) fn run(mut self) -> Option<Function> {
        let before = self.world.errors.len();
        let params = self.locals.len();
        self.declare_globals(self.body);
        let body = self.block(self.body);
        let result = self.settled();
        if self.world.errors.len() > before {
            return None;
        }
        Some(Function { id: self.id, locals: self.locals, params, result, tree: self.tree, body })
    }

    fn settled(&mut self) -> Type {
        let ends = passes_end(self.exprs, self.body);
        let func = &mut self.world.funcs[large(self.id.0)];
        let result = func.result.get_or_insert(Type::None).clone();
        if ends && !matches!(result, Type::None | Type::Unknown) {
            let text = format!("`{}` can reach its end without returning a value", func.name);
            let span = func.span;
            self.world.error(Code::InvalidReturnType, span, text);
        }
        result
    }

    pub(crate) fn local(&mut self, name: &Name, kind: Type, span: Span) -> LocalId {
        self.locals.push(Local { name: name.clone(), kind, span });
        LocalId(small(self.locals.len() - 1))
    }

    pub(crate) fn hidden(&mut self, kind: Type, span: Span) -> LocalId {
        self.local(&Name::from(""), kind, span)
    }

    pub(crate) fn fail<T>(&mut self, code: Code, span: Span, text: impl Into<String>) -> Checked<T> {
        self.world.error(code, span, text);
        Err(Failed)
    }

    pub(crate) fn fail_with<T>(
        &mut self,
        code: Code,
        span: Span,
        text: impl Into<String>,
        fix: Fix,
    ) -> Checked<T> {
        self.world.error_with(code, span, text, fix);
        Err(Failed)
    }

    fn block(&mut self, body: &'a [ast::Stmt]) -> Vec<Stmt> {
        let mut out = Vec::new();
        for stmt in body {
            match self.stmt(stmt) {
                Ok(made) => out.extend(made.into_iter().map(|kind| Stmt { kind, span: stmt.span })),
                Err(Failed) => self.lose(stmt),
            }
        }
        out
    }

    fn lose(&mut self, stmt: &'a ast::Stmt) {
        for name in stored(self.exprs, std::slice::from_ref(stmt)) {
            if !self.globals.contains(&name) && !self.names.contains_key(&name) {
                let local = self.local(&name, Type::Unknown, stmt.span);
                self.names.insert(name, local);
            }
        }
    }

    fn stmt(&mut self, stmt: &'a ast::Stmt) -> Checked<Vec<StmtKind>> {
        match &stmt.kind {
            Ast::Assign(..) | Ast::Annotated { .. } | Ast::Augmented(..) => self.store(stmt),
            Ast::If { .. } | Ast::While(..) | Ast::For { .. } => self.branch(stmt),
            Ast::Expr(id) => {
                let is_text = matches!(self.exprs[*id].kind, AstKind::Literal(Literal::Str(_)));
                if is_text { Ok(Vec::new()) } else { Ok(vec![StmtKind::Expr(self.expr(*id)?)]) }
            }
            Ast::Pass => Ok(Vec::new()),
            Ast::Return(value) => self.returned(*value, stmt.span).map(|kind| vec![kind]),
            Ast::Raise(what) => self.raised(*what, stmt.span).map(|kind| vec![kind]),
            Ast::Assert(test, message) => self.asserted(*test, *message).map(|kind| vec![kind]),
            _ => self.other(stmt),
        }
    }

    fn other(&mut self, stmt: &'a ast::Stmt) -> Checked<Vec<StmtKind>> {
        match &stmt.kind {
            Ast::Break if self.loops > 0 => Ok(vec![StmtKind::Break]),
            Ast::Continue if self.loops > 0 => Ok(vec![StmtKind::Continue]),
            Ast::Break => self.fail(Code::InvalidSyntax, stmt.span, "'break' outside loop"),
            Ast::Continue => self.fail(Code::InvalidSyntax, stmt.span, "'continue' not properly in loop"),
            Ast::Function(_) => self.unsupported("a function inside a function", stmt.span),
            Ast::Other(what) => self.unsupported(what, stmt.span),
            _ => Ok(Vec::new()),
        }
    }

    pub(crate) fn unsupported<T>(&mut self, what: &str, span: Span) -> Checked<T> {
        self.fail(Code::UnsupportedSyntax, span, format!("typethon does not have {what} yet"))
    }

    fn declare_globals(&mut self, body: &'a [ast::Stmt]) {
        for stmt in body {
            match &stmt.kind {
                Ast::Global(names) => names.iter().for_each(|name| self.global(name, stmt.span)),
                Ast::If { then, other, .. } => {
                    [then, other].map(|b| self.declare_globals(b)).into_iter().collect()
                }
                Ast::While(_, inside) | Ast::For { inside, .. } => {
                    self.declare_globals(&inside.body);
                    self.declare_globals(&inside.other);
                }
                _ => {}
            }
        }
    }

    fn global(&mut self, name: &Name, span: Span) {
        if self.world.units[self.unit].found.constant(name).is_none() {
            let text =
                format!("`{name}` is not a module value: assign it at the top level, as `{name} = ...`");
            self.world.error(Code::UnsupportedSyntax, span, text);
            let local = self.local(name, Type::Unknown, span);
            self.names.insert(name.clone(), local);
            return;
        }
        self.globals.insert(name.clone());
        let exprs = self.exprs;
        let mut before = false;
        each_expr(exprs, self.body, &mut |id| {
            let expr = &exprs[id];
            before |= expr.span.start < span.start && matches!(&expr.kind, AstKind::Name(n) if n == name);
        });
        if before {
            let text = format!("`{name}` is used before its `global` statement");
            self.world.error_with(Code::UnsupportedSyntax, span, text, Fix::help("move it to the top"));
        }
    }

    fn branch(&mut self, stmt: &'a ast::Stmt) -> Checked<Vec<StmtKind>> {
        match &stmt.kind {
            Ast::If { test, then, other } => {
                let test = self.condition(*test);
                let (then, other) = (self.block(then), self.block(other));
                Ok(vec![StmtKind::If(test?, then, other)])
            }
            Ast::While(test, inside) => {
                let test = self.condition(*test);
                let (body, other) = self.looped(inside);
                Ok(vec![StmtKind::While(test?, body, other)])
            }
            Ast::For { target, items, inside } => {
                let range = self.range(*target, *items);
                if range.is_err() {
                    self.lose(stmt);
                }
                let (mut body, other) = self.looped(inside);
                let (mut out, range) = range?;
                if let Some(kind) = self.counts_in_module(*target, range.target) {
                    body.insert(0, Stmt { kind, span: stmt.span });
                }
                out.push(StmtKind::For(range, body, other));
                Ok(out)
            }
            _ => Err(Failed),
        }
    }

    fn looped(&mut self, inside: &'a ast::Loop) -> (Vec<Stmt>, Vec<Stmt>) {
        self.loops += 1;
        let body = self.block(&inside.body);
        self.loops -= 1;
        (body, self.block(&inside.other))
    }

    fn returned(&mut self, value: Option<ast::ExprId>, span: Span) -> Checked<StmtKind> {
        let value = value.map(|id| self.expr(id)).transpose()?;
        let got = value.map_or(Type::None, |id| self.tree[id].of.clone());
        let func = &mut self.world.funcs[large(self.id.0)];
        let wanted = func.result.get_or_insert_with(|| got.clone()).clone();
        if wanted == got || wanted.is_unknown() {
            return Ok(StmtKind::Return(value));
        }
        let name = func.name.clone();
        let text = match (value, &wanted) {
            (None, _) => format!("`{name}` must return {wanted}"),
            (_, Type::None) => format!("`{name}` returns None and cannot return a value"),
            _ => format!("`{name}` must return {wanted}, got {got}"),
        };
        self.fail(Code::InvalidReturnType, span, text)
    }

    fn raised(&mut self, what: Option<ast::ExprId>, span: Span) -> Checked<StmtKind> {
        let Some(what) = what else {
            return self.unsupported("a `raise` without an exception", span);
        };
        let (callee, args) = match &self.exprs[what].kind {
            AstKind::Call(call) if call.keywords.is_empty() => (call.callee, call.args.as_slice()),
            _ => (what, &[][..]),
        };
        let AstKind::Name(name) = &self.exprs[callee].kind else {
            return self.unsupported("this form of `raise`", span);
        };
        if !RAISED.contains(&&**name) {
            return self.unsupported(&format!("the exception `{name}`"), self.exprs[callee].span);
        }
        let message = match args {
            [] => Name::from(""),
            [only] => match &self.exprs[*only].kind {
                AstKind::Literal(Literal::Str(text)) => text.clone(),
                _ => return self.unsupported("an exception whose message is not a literal", span),
            },
            _ => return self.unsupported("an exception of several values", span),
        };
        Ok(StmtKind::Raise(Error { name: name.clone(), message }))
    }

    fn asserted(&mut self, test: ast::ExprId, message: Option<ast::ExprId>) -> Checked<StmtKind> {
        let test_made = self.condition(test);
        let text = match message.map(|id| (&self.exprs[id].kind, id)) {
            None => Name::from(""),
            Some((AstKind::Literal(Literal::Str(text)), _)) => text.clone(),
            Some((_, id)) => {
                let span = self.exprs[id].span;
                let made = self.expr(id)?;
                if self.tree[made].of == Type::Str {
                    return self.unsupported("an assert message that is not a literal", span);
                }
                return self.fail(Code::InvalidArgumentType, span, "an assert message must be a str");
            }
        };
        let raise = StmtKind::Raise(Error { name: "AssertionError".into(), message: text });
        let span = self.exprs[test].span;
        Ok(StmtKind::If(test_made?, Vec::new(), vec![Stmt { kind: raise, span }]))
    }

    pub(crate) fn result_of(&mut self, id: FuncId, at: Span) -> Checked<Type> {
        self.world.function(id);
        let func = &self.world.funcs[large(id.0)];
        if let Some(result) = &func.result {
            return if result.is_unknown() { Err(Failed) } else { Ok(result.clone()) };
        }
        let Some(decl) = func.decl.filter(|_| func.params.is_some()) else {
            return Err(Failed);
        };
        let name = &func.name;
        let text = format!(
            "`{name}` is used before a `return` of its own gives its type, so its return type is not known here"
        );
        let shown = literal_result(&self.world.units[func.unit].module.exprs, func.body, false);
        self.world.funcs[large(id.0)].result = Some(Type::Unknown);
        match shown {
            Some(result) => {
                self.fail_with(Code::MissingAnnotation, at, text, result_fix(decl.signature_end, &result))
            }
            None => self.fail_with(Code::MissingAnnotation, at, text, Fix::help("write the type it returns")),
        }
    }

    pub(crate) fn add(&mut self, kind: ExprKind, of: Type, span: Span) -> ExprId {
        self.tree.add(kind, of, span)
    }
}

fn stored(exprs: &ast::Exprs, body: &[ast::Stmt]) -> HashSet<Name> {
    let mut found = HashSet::new();
    each_stmt(body, &mut |stmt| {
        let targets = match &stmt.kind {
            Ast::Assign(targets, _) => targets.clone(),
            Ast::Annotated { target, .. } | Ast::Augmented(target, ..) | Ast::For { target, .. } => {
                vec![*target]
            }
            _ => Vec::new(),
        };
        for target in targets {
            if let AstKind::Name(name) = &exprs[target].kind {
                found.insert(name.clone());
            }
        }
    });
    found
}
