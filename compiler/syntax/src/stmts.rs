use ruff_python_ast as py;
use ruff_text_size::Ranged;

use diagnostics::Span;

use crate::Reader;
use crate::exprs::binary;
use crate::tree::{Function, Loop, Name, Param, Passing, Stmt, StmtKind};

impl Reader {
    pub(crate) fn block(&mut self, body: &[py::Stmt]) -> Vec<Stmt> {
        body.iter().map(|s| self.stmt(s)).collect()
    }

    fn stmt(&mut self, stmt: &py::Stmt) -> Stmt {
        let kind = match stmt {
            py::Stmt::FunctionDef(s) => self.function(s),
            py::Stmt::Return(s) => StmtKind::Return(s.value.as_ref().map(|v| self.expr(v))),
            py::Stmt::Assign(_) | py::Stmt::AnnAssign(_) | py::Stmt::AugAssign(_) => self.stored(stmt),
            py::Stmt::For(_) | py::Stmt::While(_) | py::Stmt::If(_) => self.branched(stmt),
            py::Stmt::Assert(s) => StmtKind::Assert(self.expr(&s.test), s.msg.as_ref().map(|m| self.expr(m))),
            py::Stmt::Global(s) => StmtKind::Global(s.names.iter().map(|n| Name::from(n.as_str())).collect()),
            py::Stmt::Raise(s) if s.cause.is_none() => StmtKind::Raise(s.exc.as_ref().map(|e| self.expr(e))),
            py::Stmt::Expr(s) => StmtKind::Expr(self.expr(&s.value)),
            py::Stmt::Pass(_) => StmtKind::Pass,
            py::Stmt::Break(_) => StmtKind::Break,
            py::Stmt::Continue(_) => StmtKind::Continue,
            _ => StmtKind::Other("this statement"),
        };
        Stmt { kind, span: self.span(stmt) }
    }

    fn stored(&mut self, stmt: &py::Stmt) -> StmtKind {
        match stmt {
            py::Stmt::Assign(s) => {
                let value = self.expr(&s.value);
                StmtKind::Assign(s.targets.iter().map(|t| self.expr(t)).collect(), value)
            }
            py::Stmt::AnnAssign(s) => StmtKind::Annotated {
                target: self.expr(&s.target),
                annotation: self.expr(&s.annotation),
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
            py::Stmt::For(s) if !s.is_async => StmtKind::For {
                target: self.expr(&s.target),
                items: self.expr(&s.iter),
                inside: Loop { body: self.block(&s.body), other: self.block(&s.orelse) },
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
            _ => StmtKind::Other("`async for`"),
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
        if s.is_async || !s.decorator_list.is_empty() || s.type_params.is_some() {
            return StmtKind::Other("this form of `def`");
        }
        if s.parameters.vararg.is_some() || s.parameters.kwarg.is_some() {
            return StmtKind::Other("`*args` and `**kwargs`");
        }
        let mut params = self.params(&s.parameters.posonlyargs, Passing::Position);
        params.extend(self.params(&s.parameters.args, Passing::Either));
        params.extend(self.params(&s.parameters.kwonlyargs, Passing::Keyword));
        let end = s.returns.as_ref().map_or(s.parameters.range().end(), |r| r.range().end()).to_u32();
        StmtKind::Function(Function {
            name: Name::from(s.name.as_str()),
            signature_end: Span { file: self.file, start: end, end },
            params,
            result: s.returns.as_ref().map(|r| self.expr(r)),
            body: self.block(&s.body),
        })
    }

    fn params(&mut self, params: &[py::ParameterWithDefault], passing: Passing) -> Vec<Param> {
        params
            .iter()
            .map(|p| Param {
                name: Name::from(p.parameter.name.as_str()),
                span: self.span(&p.parameter),
                passing,
                annotation: p.parameter.annotation.as_ref().map(|a| self.expr(a)),
                default: p.default.as_ref().map(|d| self.expr(d)),
            })
            .collect()
    }
}
