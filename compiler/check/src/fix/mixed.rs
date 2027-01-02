use declare::read::flow::each_stmt;
use types::Type;
use types::syntax::diagnostics::{Code, Edit, Fix, Span};
use types::syntax::{Many, StmtKind};

use crate::Checked;
use crate::context::FnCx;

impl FnCx<'_, '_> {
    pub(crate) fn no_one_type<T>(&mut self, one: &Type, other: &Type, span: Span) -> Checked<T> {
        let help = Fix::help("give both sides one type");
        self.no_common(one, other, (span, help))
    }

    fn no_common<T>(&mut self, one: &Type, other: &Type, (span, fix): (Span, Fix)) -> Checked<T> {
        let text = format!("this value may be {one} or {other}, which have no type in common");
        self.fail_with(Code::UnsupportedOperator, span, text, fix)
    }

    pub(crate) fn no_one_item<T>(
        &mut self,
        (one, other): (&Type, &Type),
        (how, key, all): (Many, Option<&Type>, &[Type]),
        span: Span,
    ) -> Checked<T> {
        let fix = self.held_as_any((how, key, all), span);
        let fix = fix.unwrap_or_else(|| Fix::help("give both sides one type"));
        self.no_common(one, other, (span, fix))
    }

    fn held_as_any(&self, (how, key, all): (Many, Option<&Type>, &[Type]), span: Span) -> Option<Fix> {
        if !span.in_program() || !all.iter().all(|one| self.world.goes_into_any(one)) {
            return None;
        }
        let kind = match (how, key) {
            (Many::List, _) => "list[Any]".to_owned(),
            (Many::Dict, Some(key)) => format!("dict[{key}, Any]"),
            _ => return None,
        };
        let mut name = None;
        each_stmt(self.body, &mut |stmt| {
            if let StmtKind::Assign(targets, value) = &stmt.kind
                && let [only] = targets[..]
                && self.exprs[*value].span == span
            {
                name = self.exprs[only].name().map(|name| (name.clone(), self.exprs[only].span));
            }
        });
        let Some((name, at)) = name else {
            let help = format!("keep it in a variable whose type is written, as `NAME: {kind} = ...`");
            return Some(Fix::help(help));
        };
        let mut edits = vec![Edit { span: at.at_end(), text: format!(": {kind}") }];
        if self.world.units[self.scope.unit].found.bound("Any").is_none() {
            edits.extend(self.world.import_edit(self.scope.unit, "from typing import Any"));
        }
        let message = format!("write its type, as `{name}: {kind} = ...`");
        Some(Fix::safe(message, edits))
    }
}
