use types::syntax::ExprId as AstId;
use types::syntax::ExprKind as Ast;
use types::syntax::diagnostics::{Edit, Fix, Span};

use crate::context::FnCx;

impl FnCx<'_, '_> {
    pub(crate) fn copied_spread(&self, span: Span) -> Option<Fix> {
        let whole = self.exprs.iter().find(|expr| {
            expr.span == span && matches!(expr.kind, Ast::List(_) | Ast::Set(_) | Ast::Dict(_))
        })?;
        let parts: Vec<(AstId, bool)> = match &whole.kind {
            Ast::List(all) | Ast::Set(all) => all.iter().map(|id| self.spread_part(*id)).collect(),
            Ast::Dict(all) => all.iter().map(|(key, value)| (*value, key.is_none())).collect(),
            _ => return None,
        };
        let is_kept =
            |id: AstId| matches!(self.exprs[id].kind, Ast::Name(_) | Ast::Attribute(..) | Ast::Subscript(..));
        let copied = self.world.copied();
        let edit = |(id, is_spread): &(AstId, bool)| {
            if !is_spread && !is_kept(*id) {
                return None;
            }
            let (span, text) = (self.exprs[*id].span, self.world.text(self.scope.unit, *id));
            let is_view = text.ends_with(".values()");
            let text = if is_view { format!("list({text})") } else { text.to_owned() };
            Some(Edit { span, text: format!("{}({text})", copied.call) })
        };
        let mut edits: Vec<Edit> = parts.iter().filter_map(edit).collect();
        let is_partly = !edits.is_empty() && edits.len() < parts.len();
        edits.extend(copied.import.clone());
        is_partly.then(|| Fix::unsafe_one("copy each item it keeps", edits))
    }

    fn spread_part(&self, id: AstId) -> (AstId, bool) {
        match self.exprs[id].kind {
            Ast::Star(of) => (of, true),
            _ => (id, false),
        }
    }
}
