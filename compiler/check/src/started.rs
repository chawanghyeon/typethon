use types::syntax::diagnostics::{Span, large};
use types::syntax::{self as ast, ExprKind as Ast, Many};
use types::{ExprId, ExprKind, StmtKind};

use crate::Checked;
use crate::context::FnCx;
use declare::awaits::WRAP;

const WRAP_ALL: &str = "__wrap_all__";

impl FnCx<'_, '_> {
    pub(crate) fn started(
        &mut self,
        items: ast::ExprId,
        wraps: Option<usize>,
        runner: ast::ExprId,
    ) -> Checked<ExprId> {
        let span = self.exprs[items].span;
        let is_late = self.works_first(items);
        let step = match &self.exprs[items].kind {
            Ast::Many { how: Many::Each | Many::List, made, over, .. } => {
                self.starting = wraps.map(|wraps| (runner, (!is_late).then_some(wraps)));
                let step = self.inside(over, &[*made], &[]);
                self.starting = None;
                step?
            }
            _ => self.steps_over(items, span)?,
        };
        let list = self.gathered(Many::List, step, None, span)?;
        let wraps = wraps.filter(|_| is_late);
        wraps.map_or(Ok(list), |wraps| self.wrapped_all(wraps, list))
    }

    fn wrapped_all(&mut self, decl: usize, list: ExprId) -> Checked<ExprId> {
        let class = self.of(list).class();
        let item = class.and_then(|class| self.world.infos[large(class.0)].args.first().cloned());
        item.map_or(Ok(list), |item| self.wrapped_by((decl, WRAP_ALL), &item, list))
    }

    fn frame_args(&self, made: ExprId) -> Option<(ExprId, Vec<ExprId>)> {
        let ExprKind::Call(wrap, frame) = &self.tree[made].kind else { return None };
        let frame = *frame.first().filter(|_| &*self.world.func(*wrap).name == WRAP)?;
        match &self.tree[frame].kind {
            ExprKind::Call(_, args) | ExprKind::Virtual(_, args) => Some((frame, args.clone())),
            _ => None,
        }
    }

    fn is_worked_out(&self, made: ExprId) -> bool {
        match &self.tree[made].kind {
            ExprKind::Local(_) | ExprKind::Global(_) | ExprKind::Literal(_) => false,
            ExprKind::Field(of, _) | ExprKind::Member(of) | ExprKind::Refer(of, _) => self.is_worked_out(*of),
            _ => true,
        }
    }

    pub(crate) fn start_together(&mut self, made: &mut [Option<ExprId>], span: Span) {
        let frames: Vec<(ExprId, Vec<ExprId>)> =
            made.iter().flatten().filter_map(|id| self.frame_args(*id)).collect();
        let is_late = |(_, args): &(ExprId, Vec<ExprId>)| args.iter().any(|arg| self.is_worked_out(*arg));
        let Some(last) = frames.iter().rposition(is_late).filter(|at| *at > 0) else {
            return;
        };
        let mut before = Vec::new();
        let started: Vec<ExprId> = frames.iter().take(last + 1).map(|(frame, _)| *frame).collect();
        for id in made.iter_mut().flatten() {
            if self.frame_args(*id).is_some_and(|(frame, _)| started.contains(&frame)) {
                *id = self.sent_first(*id, &mut before);
            }
        }
        if let Some(first) = made.iter_mut().flatten().next() {
            *first = self.blocked(before, *first, span);
        }
    }

    fn sent_first(&mut self, id: ExprId, before: &mut Vec<StmtKind>) -> ExprId {
        let (Some((frame, mut args)), ExprKind::Call(wrap, _)) =
            (self.frame_args(id), self.tree[id].kind.clone())
        else {
            return id;
        };
        for arg in args.iter_mut().filter(|arg| self.is_worked_out(**arg)).collect::<Vec<_>>() {
            let (local, read) = self.kept(*arg);
            before.push(StmtKind::Set(local, *arg));
            *arg = read;
        }
        let (of, span) = (self.of(frame), self.tree[frame].span);
        let sent = match &self.tree[frame].kind {
            ExprKind::Virtual(func, _) => ExprKind::Virtual(*func, args),
            ExprKind::Call(func, _) => ExprKind::Call(*func, args),
            _ => return id,
        };
        let frame = self.add(sent, of, span);
        self.add(ExprKind::Call(wrap, vec![frame]), self.of(id), span)
    }

    pub(crate) fn works_first(&self, items: ast::ExprId) -> bool {
        let ast::ExprKind::Many { made, over, .. } = &self.exprs[items].kind else {
            return false;
        };
        let ast::ExprKind::Call(call) = &self.exprs[*made].kind else {
            return true;
        };
        let is_plain = |id: &ast::ExprId| {
            matches!(self.exprs[*id].kind, ast::ExprKind::Name(_) | ast::ExprKind::Attribute(..))
                || self.is_constant(*id)
        };
        let words = call.keywords.iter().map(|word| word.value);
        !call.args.iter().copied().chain(words).all(|id| is_plain(&id))
            || over.iter().any(|one| one.is_async || !one.tests.is_empty())
    }
}
