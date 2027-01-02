use ruff_python_ast as py;
use ruff_text_size::Ranged;

use diagnostics::Span;

use crate::Reader;
use crate::exprs::binary;
use crate::tree::{
    Class, Function, Handler, Import, ImportName, Loop, Name, Param, Passing, Stmt, StmtKind, Try, TypeVar,
};

impl Reader<'_> {
    pub(crate) fn block(&mut self, body: &[py::Stmt]) -> Vec<Stmt> {
        let mut out = Vec::new();
        let before = std::mem::take(&mut self.nesting.hoisted);
        for stmt in body {
            let made = self.stmt(stmt);
            out.append(&mut self.nesting.hoisted);
            out.extend(self.generated(&made));
            self.lifted(made, &mut out);
        }
        self.nesting.hoisted = before;
        out
    }

    fn inside(&mut self, body: &[py::Stmt]) -> Vec<Stmt> {
        let outer = std::mem::replace(&mut self.is_inside, true);
        let class = self.nesting.outer.take();
        let made = self.block(body);
        (self.is_inside, self.nesting.outer) = (outer, class);
        made
    }

    fn stmt(&mut self, stmt: &py::Stmt) -> Stmt {
        let kind = match stmt {
            py::Stmt::FunctionDef(s) => self.function(s),
            py::Stmt::Return(s) => StmtKind::Return(s.value.as_ref().map(|v| self.expr(v))),
            py::Stmt::Assign(_) | py::Stmt::AnnAssign(_) | py::Stmt::AugAssign(_) => self.stored(stmt),
            py::Stmt::For(_) | py::Stmt::While(_) | py::Stmt::If(_) => self.branched(stmt),
            py::Stmt::Assert(s) => StmtKind::Assert(self.expr(&s.test), s.msg.as_ref().map(|m| self.expr(m))),
            py::Stmt::Expr(s) => StmtKind::Expr(self.expr(&s.value)),
            py::Stmt::Pass(_) => StmtKind::Pass,
            py::Stmt::Break(_) => StmtKind::Break,
            py::Stmt::Continue(_) => StmtKind::Continue,
            _ => self.larger(stmt),
        };
        Stmt { kind, span: self.span(stmt) }
    }

    fn larger(&mut self, stmt: &py::Stmt) -> StmtKind {
        let names = |names: &[py::Identifier]| names.iter().map(|n| self.name(n.as_str())).collect();
        match stmt {
            py::Stmt::ClassDef(s) => self.class(s),
            py::Stmt::Import(s) => self.imported(None, 0, &s.names),
            py::Stmt::ImportFrom(s) => self.imported(Some(s.module.as_ref()), s.level, &s.names),
            py::Stmt::TypeAlias(s) => self.alias(s),
            py::Stmt::With(s) => self.with(s),
            py::Stmt::Try(s) => self.attempt(s),
            py::Stmt::Match(s) => self.matched(s),
            py::Stmt::Delete(s) => StmtKind::Delete(self.exprs(&s.targets)),
            py::Stmt::Global(s) => StmtKind::Global(names(&s.names)),
            py::Stmt::Nonlocal(s) => StmtKind::Nonlocal(names(&s.names)),
            py::Stmt::Raise(s) => self.raise(s),
            _ => StmtKind::Other("this statement"),
        }
    }

    fn imported(&self, from: Option<Option<&py::Identifier>>, level: u32, names: &[py::Alias]) -> StmtKind {
        let from = from.map(|from| Name::from(from.map_or("", |from| from.as_str())));
        StmtKind::Import(Import { from, level, names: self.names(names) })
    }

    fn matched(&mut self, s: &py::StmtMatch) -> StmtKind {
        let subject = self.expr(&s.subject);
        StmtKind::Match(subject, s.cases.iter().map(|case| self.case(case)).collect())
    }

    fn raise(&mut self, s: &py::StmtRaise) -> StmtKind {
        let error = s.exc.as_ref().map(|e| self.expr(e));
        StmtKind::Raise(error, s.cause.as_ref().map(|e| self.expr(e)))
    }

    fn alias(&mut self, s: &py::StmtTypeAlias) -> StmtKind {
        let value = self.expr(&s.value);
        match &*s.name {
            py::Expr::Name(name) => StmtKind::Alias { name: self.name(name.id.as_str()), value },
            _ => StmtKind::Other("this type alias"),
        }
    }

    fn names(&self, names: &[py::Alias]) -> Vec<ImportName> {
        let read = |a: &py::Alias| ImportName {
            name: self.name(a.name.as_str()),
            bound: a.asname.as_ref().map(|n| self.name(n.as_str())),
            span: self.span(a),
        };
        names.iter().map(read).collect()
    }

    fn class(&mut self, s: &py::StmtClassDef) -> StmtKind {
        let (bases, keywords) = match &s.arguments {
            Some(given) => {
                self.imported.in_bases = true;
                let bases = self.exprs(&given.args);
                self.imported.in_bases = false;
                (bases, self.keywords(&given.keywords))
            }
            None => (Vec::new(), Vec::new()),
        };
        let first = self.exprs.count();
        let own = self.name(s.name.as_str());
        let name = match &self.nesting.outer {
            Some(outer) => Name::from(format!("{outer}.{own}")),
            None => own,
        };
        let made = Class {
            bases,
            keywords,
            decorators: s.decorator_list.iter().map(|d| self.expr(&d.expression)).collect(),
            vars: self.vars(s.type_params.as_deref()),
            body: self.inside_class(s, &name),
            name,
        };
        self.note_class(&made, first);
        StmtKind::Class(made)
    }

    fn inside_class(&mut self, s: &py::StmtClassDef, name: &Name) -> Vec<Stmt> {
        let private = self.private.replace(s.name.trim_start_matches('_').to_owned());
        let outer = self.nesting.outer.replace(name.clone());
        let mut body = self.block(&s.body);
        (self.private, self.nesting.outer) = (private, outer);
        if body.is_empty() {
            body.push(Stmt { kind: StmtKind::Pass, span: self.span(&s.name) });
        }
        body
    }

    pub(crate) fn name(&self, written: &str) -> Name {
        match self.private.as_deref() {
            Some(class) if !class.is_empty() && written.starts_with("__") && !written.ends_with("__") => {
                Name::from(format!("_{class}{written}"))
            }
            _ => Name::from(written),
        }
    }

    fn vars(&mut self, params: Option<&py::TypeParams>) -> Vec<TypeVar> {
        let mut found = Vec::new();
        for param in params.iter().flat_map(|p| p.type_params.iter()) {
            let (bound, default) = match param {
                py::TypeParam::TypeVar(var) => (var.bound.as_ref(), var.default.as_ref()),
                _ => (None, None),
            };
            let [bound, default] = [bound, default].map(|one| one.map(|one| self.expr(one)));
            found.push(TypeVar { name: self.name(param.name().as_str()), bound, default });
        }
        found
    }

    fn with(&mut self, s: &py::StmtWith) -> StmtKind {
        let mut items = Vec::new();
        for item in &s.items {
            let made = self.expr(&item.context_expr);
            items.push((made, item.optional_vars.as_ref().map(|v| self.expr(v))));
        }
        StmtKind::With { items, body: self.block(&s.body), is_async: s.is_async }
    }

    fn attempt(&mut self, s: &py::StmtTry) -> StmtKind {
        let body = self.block(&s.body);
        let mut handlers = Vec::new();
        for py::ExceptHandler::ExceptHandler(handler) in &s.handlers {
            handlers.push(Handler {
                class: handler.type_.as_ref().map(|t| self.expr(t)),
                name: handler.name.as_ref().map(|n| self.name(n.as_str())),
                body: self.block(&handler.body),
                span: self.span(handler),
            });
        }
        let (other, last) = (self.block(&s.orelse), self.block(&s.finalbody));
        StmtKind::Try(Try { body, handlers, other, last, is_group: s.is_star })
    }

    fn stored(&mut self, stmt: &py::Stmt) -> StmtKind {
        match stmt {
            py::Stmt::Assign(s) => {
                let value = self.expr(&s.value);
                StmtKind::Assign(s.targets.iter().map(|t| self.expr(t)).collect(), value)
            }
            py::Stmt::AnnAssign(s) => StmtKind::Annotated {
                target: self.expr(&s.target),
                annotation: self.annotation(&s.annotation),
                value: s.value.as_ref().map(|v| self.expr(v)),
            },
            py::Stmt::AugAssign(s) => {
                StmtKind::Augmented(self.expr(&s.target), binary(s.op), self.expr(&s.value))
            }
            _ => StmtKind::Pass,
        }
    }

    fn branched(&mut self, stmt: &py::Stmt) -> StmtKind {
        match stmt {
            py::Stmt::For(s) => StmtKind::For {
                target: self.expr(&s.target),
                items: self.expr(&s.iter),
                inside: Loop { body: self.block(&s.body), other: self.block(&s.orelse) },
                is_async: s.is_async,
            },
            py::Stmt::While(s) => {
                let test = self.expr(&s.test);
                StmtKind::While(test, Loop { body: self.block(&s.body), other: self.block(&s.orelse) })
            }
            py::Stmt::If(s) => StmtKind::If {
                test: self.expr(&s.test),
                then: self.block(&s.body),
                other: self.otherwise(&s.elif_else_clauses),
            },
            _ => StmtKind::Pass,
        }
    }

    fn otherwise(&mut self, clauses: &[py::ElifElseClause]) -> Vec<Stmt> {
        let Some((first, rest)) = clauses.split_first() else {
            return Vec::new();
        };
        let Some(test) = &first.test else {
            return self.block(&first.body);
        };
        let end = clauses.last().map_or(self.span(first), |last| self.span(last));
        let test = self.expr(test);
        let kind = StmtKind::If { test, then: self.block(&first.body), other: self.otherwise(rest) };
        vec![Stmt { kind, span: self.span(first).to(end) }]
    }

    fn function(&mut self, s: &py::StmtFunctionDef) -> StmtKind {
        let end = s.returns.as_ref().map_or(s.parameters.range().end(), |r| r.range().end()).to_u32();
        let first = self.exprs.count();
        let mut made = Function {
            name: self.name(s.name.as_str()),
            signature_end: Span { file: self.file, start: end, end },
            params: self.params(&s.parameters),
            result: s.returns.as_ref().map(|r| self.annotation(r)),
            body: Vec::new(),
            decorators: s.decorator_list.iter().map(|d| self.expr(&d.expression)).collect(),
            vars: self.vars(s.type_params.as_deref()),
            gives_self: false,
            is_async: s.is_async,
        };
        let start = self.exprs.count();
        made.body = self.inside(&s.body);
        self.body_read(&mut made, start);
        self.updates(&mut made);
        self.exit_unpacked(&mut made, first);
        StmtKind::Function(made)
    }

    pub(crate) fn params(&mut self, all: &py::Parameters) -> Vec<Param> {
        let mut found = Vec::new();
        for (params, passing) in [
            (&all.posonlyargs, Passing::Position),
            (&all.args, Passing::Either),
            (&all.kwonlyargs, Passing::Keyword),
        ] {
            if passing == Passing::Keyword {
                found.extend(all.vararg.as_ref().map(|p| self.param(p, None, Passing::Rest)));
            }
            found.extend(params.iter().map(|p| self.param(&p.parameter, p.default.as_deref(), passing)));
        }
        found.extend(all.kwarg.as_ref().map(|p| self.param(p, None, Passing::Named)));
        found
    }

    fn param(&mut self, p: &py::Parameter, default: Option<&py::Expr>, passing: Passing) -> Param {
        let annotation = p.annotation.as_ref().map(|a| self.annotation(a));
        let default = default.map(|d| self.expr(d));
        let default = default.map(|value| self.made_default(value, annotation));
        Param { name: self.name(p.name.as_str()), span: self.span(p), passing, annotation, default }
    }
}
