use types::syntax::diagnostics::{Edit, Fix, Span};
use types::syntax::{ExprKind, Exprs, Name, Stmt, StmtKind};

use crate::read::ahead::{path_to, within};
use crate::read::flow::{each_expr, each_stmt};
use crate::read::given::stored;
use crate::world::{PROGRAM, World};

pub fn named(exprs: &Exprs, body: &[Stmt], name: &Name) -> Vec<Span> {
    let mut found = Vec::new();
    each_expr(exprs, body, &mut |id| {
        found.extend((exprs[id].name() == Some(name)).then_some(exprs[id].span));
    });
    found
}

pub fn called(exprs: &Exprs, body: &[Stmt], name: &Name) -> Vec<Span> {
    let mut found = Vec::new();
    each_expr(exprs, body, &mut |id| {
        if let ExprKind::Call(call) = &exprs[id].kind
            && exprs[call.callee].name() == Some(name)
        {
            found.push(exprs[call.callee].span);
        }
    });
    found
}

fn has_functions(exprs: &Exprs, body: &[Stmt]) -> bool {
    let mut found = false;
    each_stmt(body, &mut |stmt| found |= matches!(stmt.kind, StmtKind::Function(_) | StmtKind::Class(_)));
    each_expr(exprs, body, &mut |id| found |= matches!(exprs[id].kind, ExprKind::Lambda(_)));
    found
}

impl<'a> World<'a> {
    pub fn called_in_place(&self, span: Span) -> Option<Fix> {
        let sources = self.input.sources;
        let ast = self.units[PROGRAM].module;
        let exprs = &ast.exprs;
        let whole = path_to(&ast.body, span.start);
        let path = within(&whole);
        let StmtKind::Function(around) = &path.first()?.parent?.kind else {
            return None;
        };
        let step = path.last()?;
        let StmtKind::Assign(targets, value) = &step.stmt().kind else {
            return None;
        };
        let (ExprKind::Attribute(of, _), [target]) = (&exprs[*value].kind, targets.as_slice()) else {
            return None;
        };
        let (name, receiver) = (exprs[*target].name()?, exprs[*of].name()?);
        let tail = &step.block[step.at + 1..];
        let calls = called(exprs, &around.body, name);
        let is_near = called(exprs, tail, name).len() == calls.len();
        let later = if is_near { tail } else { &around.body[path.first()?.at..] };
        let is_once = named(exprs, &around.body, name).len() == calls.len() + 1;
        let stays = !stored(exprs, later).contains(receiver) && !has_functions(exprs, &around.body);
        if exprs[*value].span != span || calls.is_empty() || !is_once || !stays {
            return None;
        }
        let written = sources.text(span);
        let mut edits = vec![sources.taken_out(step.stmt().span, step.block.len() == 1)];
        edits.extend(calls.into_iter().map(|span| Edit { span, text: written.to_owned() }));
        Some(Fix::unsafe_one(format!("write `{written}(...)` at each call"), edits))
    }
}
