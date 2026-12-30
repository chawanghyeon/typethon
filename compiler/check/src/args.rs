use types::syntax::diagnostics::{Code, Span, large};
use types::syntax::{self as ast, Name, Passing};
use types::{ExprId, ExprKind, FuncId, ParamType, Type};

use crate::signatures::as_float;
use crate::stmts::FnCx;
use crate::{Checked, Failed};

type Written = Vec<(usize, ast::ExprId)>;

impl FnCx<'_, '_> {
    pub(crate) fn invoke(&mut self, id: FuncId, call: &ast::Call, span: Span) -> Checked<ExprId> {
        let func = &self.world.funcs[large(id.0)];
        let name = func.name.clone();
        let params = func.params.clone();
        let declared: Vec<(Name, Passing, bool)> = func.decl.map_or(Vec::new(), |decl| {
            decl.params.iter().map(|p| (p.name.clone(), p.passing, p.default.is_some())).collect()
        });
        let written = self.placed(&name, &declared, call, span)?;
        let mut made = Vec::new();
        for (number, (at, given)) in written.iter().enumerate() {
            let value = self.expr(*given)?;
            let got = self.tree[value].of.clone();
            self.world.funcs[large(id.0)].passed[*at].push(got);
            if let Some(param) = params.as_ref().and_then(|params| params.get(*at)) {
                self.takes(&name, param, (number, *given), value)?;
            }
            made.push((*at, value));
        }
        let params = params.ok_or(Failed)?;
        let result = self.result_of(id, span)?;
        self.ordered(id, &params, made, (result, span))
    }

    fn takes(
        &mut self,
        name: &Name,
        param: &ParamType,
        at: (usize, ast::ExprId),
        value: ExprId,
    ) -> Checked<()> {
        let got = self.tree[value].of.clone();
        if got == param.kind {
            return Ok(());
        }
        let text = format!("argument {} of `{name}` must be {}, got {got}", at.0 + 1, param.kind);
        let fix = if param.kind == Type::Float { as_float(self.world, self.unit, at.1) } else { None };
        let span = self.exprs[at.1].span;
        match fix {
            Some(fix) => self.fail_with(Code::InvalidArgumentType, span, text, fix),
            None => self.fail(Code::InvalidArgumentType, span, text),
        }
    }

    fn placed(
        &mut self,
        name: &Name,
        params: &[(Name, Passing, bool)],
        call: &ast::Call,
        span: Span,
    ) -> Checked<Written> {
        let by_place = params.iter().filter(|p| p.1 != Passing::Keyword).count();
        if call.args.len() > by_place {
            let text = format!("`{name}` takes {by_place} argument(s), got {}", call.args.len());
            return self.fail(Code::InvalidArguments, span, text);
        }
        let mut written: Written = call.args.iter().copied().enumerate().collect();
        for keyword in &call.keywords {
            let at = self.keyword(name, params, keyword)?;
            if written.iter().any(|(taken, _)| *taken == at) {
                let text = format!("`{name}` got two values for `{}`", params[at].0);
                return self.fail(Code::InvalidArguments, self.exprs[keyword.value].span, text);
            }
            written.push((at, keyword.value));
        }
        for (at, (param, _, has_default)) in params.iter().enumerate() {
            if !has_default && !written.iter().any(|(taken, _)| *taken == at) {
                return self.fail(
                    Code::InvalidArguments,
                    span,
                    format!("`{name}` is missing argument `{param}`"),
                );
            }
        }
        Ok(written)
    }

    fn keyword(
        &mut self,
        name: &Name,
        params: &[(Name, Passing, bool)],
        given: &ast::Keyword,
    ) -> Checked<usize> {
        let span = self.exprs[given.value].span;
        let Some(word) = &given.name else {
            return self.unsupported("`**` in a call", span);
        };
        match params.iter().position(|p| p.0 == *word) {
            Some(at) if params[at].1 == Passing::Position => {
                let text = format!("`{name}` takes `{word}` by position only");
                self.fail(Code::InvalidArguments, span, text)
            }
            Some(at) => Ok(at),
            None => self.fail(Code::InvalidArguments, span, format!("`{name}` has no parameter `{word}`")),
        }
    }

    fn ordered(
        &mut self,
        id: FuncId,
        params: &[ParamType],
        made: Vec<(usize, ExprId)>,
        (result, span): (Type, Span),
    ) -> Checked<ExprId> {
        let in_order = made.windows(2).all(|pair| matches!(pair, [a, b] if a.0 < b.0));
        let mut kept = Vec::new();
        let mut given: Vec<Option<ExprId>> = vec![None; params.len()];
        for (at, value) in made {
            given[at] = Some(if in_order {
                value
            } else {
                let (local, read) = self.kept(value);
                kept.push((local, value));
                read
            });
        }
        let mut args = Vec::new();
        for (param, value) in params.iter().zip(given) {
            args.push(match (value, &param.default) {
                (Some(value), _) => value,
                (None, Some(default)) => self.literal(default, span)?,
                (None, None) => return Err(Failed),
            });
        }
        let call = self.add(ExprKind::Call(id, args), result.clone(), span);
        Ok(kept.into_iter().rev().fold(call, |inner, (local, value)| {
            self.add(ExprKind::Set(local, value, inner), result.clone(), span)
        }))
    }
}
