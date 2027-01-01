use types::syntax::diagnostics::{Code, Edit, Fix, Span};
use types::syntax::{self as ast, Case, ExprKind as Ast, Name, Pattern, PatternKind, StmtKind as Written};

use crate::Checked;
use crate::context::FnCx;

const NEVER: &str = "assert_never";

const MISPLACED: &str = "`assert_never(x)` stands alone in the last `case _:` of a `match`, where the compiler checks that the cases \
before it cover every value";

const ELSEWHERE: &str = "write the tests as a `match` that ends in it, or raise where it stands";

fn captured(pattern: &Pattern) -> Option<Option<&Name>> {
    match &pattern.kind {
        PatternKind::Capture(name, None) => Some(name.as_ref()),
        PatternKind::Capture(name, Some(inner)) => captured(inner).map(|_| name.as_ref()),
        _ => None,
    }
}

impl<'a> FnCx<'_, 'a> {
    fn never_given(&self, id: ast::ExprId) -> Option<ast::ExprId> {
        let Ast::Call(call) = &self.exprs[id].kind else {
            return None;
        };
        let name = self.exprs[call.callee].name()?;
        let is_it =
            !self.is_variable(name) && self.world.special(self.scope.unit, name).as_deref() == Some(NEVER);
        match (call.args.as_slice(), call.keywords.as_slice()) {
            ([only], []) if is_it => Some(*only),
            _ => None,
        }
    }

    pub(crate) fn without_never(&self, subject: ast::ExprId, cases: &'a [Case]) -> &'a [Case] {
        let Some((last, others)) = cases.split_last().filter(|(_, others)| !others.is_empty()) else {
            return cases;
        };
        let given = match last.body.as_slice() {
            [only] if last.guard.is_none() => match &only.kind {
                Written::Expr(id) => self.never_given(*id),
                _ => None,
            },
            _ => None,
        };
        let Some((given, name)) = given.zip(captured(&last.pattern)) else {
            return cases;
        };
        let text = |id: ast::ExprId| self.world.text(self.scope.unit, id);
        let is_named = name.is_some() && self.exprs[given].name() == name;
        if is_named || text(given) == text(subject) { others } else { cases }
    }

    pub(crate) fn misplaced_never(&mut self, id: ast::ExprId, span: Span) -> Checked<()> {
        let Some(given) = self.never_given(id) else {
            return Ok(());
        };
        let shown = self.world.text(self.scope.unit, given);
        let text =
            format!("raise AssertionError(f\"Expected code to be unreachable, but got: {{{shown}!r}}\")");
        let fix = Fix::unsafe_one(ELSEWHERE, vec![Edit { span, text }]);
        self.fail_with(Code::UnsupportedSyntax, span, MISPLACED, fix)
    }
}
