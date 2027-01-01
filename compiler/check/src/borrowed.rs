use types::syntax::diagnostics::{Span, large};
use types::{ExprId, ExprKind, FuncId, LocalId, Mode, Type};

use crate::context::FnCx;
use crate::funcs::has;
use crate::{Checked, Failed};

#[derive(PartialEq)]
enum Root {
    Local(LocalId),
    Global(usize),
}

impl FnCx<'_, '_> {
    fn place_told(&self, made: ExprId) -> Option<(Root, Vec<Option<usize>>)> {
        let (of, step) = match &self.tree[made].kind {
            ExprKind::Global(at) => return Some((Root::Global(*at), Vec::new())),
            ExprKind::Local(local) => match self.origins.get(local).and_then(|all| all.first()) {
                Some(from) if self.locals[large(local.0)].name.is_empty() => return self.place_told(*from),
                _ => return Some((Root::Local(*local), Vec::new())),
            },
            ExprKind::Field(of, at) => (*of, Some(*at)),
            ExprKind::Member(of) | ExprKind::Lend(of) => return self.place_told(*of),
            ExprKind::Call(func, args) if self.world.func(*func).lends => (*args.first()?, None),
            _ => return None,
        };
        let (root, mut path) = self.place_told(of)?;
        path.push(step);
        Some((root, path))
    }

    fn overlaps(&self, one: ExprId, other: ExprId) -> bool {
        let (Some((root, own)), Some((other, path))) = (self.place_told(one), self.place_told(other)) else {
            return false;
        };
        let differs = |(a, b): (&Option<usize>, &Option<usize>)| a.is_some() && b.is_some() && a != b;
        root == other && !own.iter().zip(&path).any(differs)
    }

    fn only_reads_beside(&self, func: FuncId) -> bool {
        let known = self.world.func(func);
        let modes: Vec<Mode> = known.params.iter().flatten().map(|param| param.mode).collect();
        let [Mode::Change, rest @ ..] = modes.as_slice() else {
            return false;
        };
        known.scope.unit > 0 && self.scope.unit == 0 && rest.iter().all(|mode| *mode == Mode::Read)
    }

    pub(crate) fn copied_apart(&mut self, func: FuncId, own: ExprId, arg: ExprId) -> ExprId {
        let of = self.of(arg);
        let is_copied = self.only_reads_beside(func)
            && self.world.classes.needs_drop(&of)
            && self.holds_shared(&of)
            && self.overlaps(own, arg);
        if !is_copied {
            return arg;
        }
        self.add(ExprKind::Copy(arg), of, self.tree[arg].span)
    }

    fn holds_shared(&self, of: &Type) -> bool {
        let args = of.class().map(|class| &self.world.infos[large(class.0)]).filter(|info| {
            ["list", "dict", "set"].iter().any(|name| self.world.library_class(name) == Some(info.decl))
        });
        let holds = args.is_some_and(|info| info.args.iter().all(|one| self.world.classes.is_shared(one)));
        holds || self.world.classes.is_shared(of)
    }

    pub(crate) fn given_out(&mut self, made: ExprId, span: Span) -> Checked<ExprId> {
        if self.scope.unit > 0 || !self.is_new(made) || self.world.classes.borrows(&self.of(made)) {
            return Ok(made);
        }
        match self.method_of(made, "own_items") {
            Some(gives) if self.item_kinds(made).iter().any(|of| !self.world.classes.is_shared(of)) => {
                self.send(gives, made, Vec::new(), span)
            }
            _ => Ok(made),
        }
    }

    fn item_kinds(&self, made: ExprId) -> &[Type] {
        self.of(made).class().map_or(&[], |class| &self.world.infos[large(class.0)].args)
    }

    pub(crate) fn taking(&mut self, func: FuncId, all: &[ExprId]) -> Option<FuncId> {
        let classes = &self.world.classes;
        let is_taken = |one: &ExprId| {
            let of = &self.tree[*one].of;
            classes.is_shared(of) || !classes.borrows(of) && self.is_new(*one)
        };
        let own = *all.first()?;
        if self.scope.unit > 0 || classes.is_shared(&self.of(own)) || !all.iter().all(is_taken) {
            return None;
        }
        let known = self.world.func(func);
        if known.params.as_ref()?.first()?.mode != Mode::Read {
            return None;
        }
        let name = format!("own_{}", known.name);
        self.world.method(self.of(own).class()?, &name)
    }

    pub(crate) fn owned_items(
        &mut self,
        (unit, func): (usize, &types::syntax::Function),
        args: &[Type],
        made: &[Option<ExprId>],
        span: Span,
    ) -> Checked<Option<ExprId>> {
        let exprs = &self.world.units[unit].module.exprs;
        let ([of], [Some(one)]) = (args, made) else {
            return Ok(None);
        };
        if unit == 0 || !self.world.classes.borrows(of) || !has(exprs, &func.decorators, "separates") {
            return Ok(None);
        }
        let Some(owned) = self.method_of(*one, "owned_items") else {
            return Ok(None);
        };
        self.result_of(owned, span).map_err(|_| Failed)?;
        self.send(owned, *one, Vec::new(), span).map(Some)
    }
}
