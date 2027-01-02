use types::syntax::diagnostics::{Span, large};
use types::syntax::{self as ast, ExprKind as Ast};
use types::{ExprId, ExprKind, FuncId, Hold, LocalId, Mode, Type};

use crate::context::FnCx;
use crate::stmt::flow::only_called;
use crate::{Checked, Failed};
use declare::func::funcs::has;
use declare::name::names::methods;
use declare::world::in_program;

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

    pub(crate) fn is_in_module(&self, made: ExprId) -> bool {
        self.place_told(made).is_some_and(|(root, _)| matches!(root, Root::Global(_)))
    }

    pub(super) fn only_calls(&self, local: LocalId) -> bool {
        let name = &self.locals[large(local.0)].name;
        !name.is_empty() && only_called(self.exprs, self.body, name)
    }

    pub(super) fn is_lasting(&self, made: ExprId) -> bool {
        let is_part = |of: ExprId| !self.world.classes.is_shared(&self.of(of)) && self.is_lasting(of);
        match &self.tree[made].kind {
            ExprKind::Local(local) => {
                let known = &self.locals[large(local.0)];
                let from = self.origins.get(local).filter(|_| known.name.is_empty());
                from.map_or_else(
                    || {
                        self.modes.get(large(local.0)) == Some(&Mode::Read)
                            && !self.stored.contains(&known.name)
                    },
                    |all| all.iter().all(|one| self.is_lasting(*one)),
                )
            }
            ExprKind::Field(of, _) => is_part(*of),
            ExprKind::Member(of) | ExprKind::Lend(of) => self.is_lasting(*of),
            ExprKind::Call(func, args) => {
                let known = self.world.func(*func);
                let (first, rest) = args.split_first().unzip();
                known.lends
                    && !known.scope.in_program()
                    && first.is_some_and(|first| is_part(*first))
                    && rest.is_none_or(|rest| rest.iter().all(|one| self.of(*one) == Type::Int))
            }
            _ => false,
        }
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
        !known.scope.in_program() && self.scope.in_program() && rest.iter().all(|mode| *mode == Mode::Read)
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
        let args = of.class().map(|class| &self.world.infos[large(class.0)]).filter(
            |info: &&declare::class::classes::ClassInfo| {
                ["list", "dict", "set"].iter().any(|name| self.world.library_class(name) == Some(info.decl))
            },
        );
        let holds = args.is_some_and(|info| info.args.iter().all(|one| self.world.classes.is_shared(one)));
        holds || self.world.classes.is_shared(of)
    }

    pub(crate) fn given_out(&mut self, made: ExprId, span: Span) -> Checked<ExprId> {
        if !self.scope.in_program() || !self.is_new(made) || self.world.classes.borrows(&self.of(made)) {
            return Ok(made);
        }
        match self.method_of(made, methods::OWN_ITEMS) {
            Some(gives) if self.item_kinds(made).iter().any(|of| !self.world.classes.is_shared(of)) => {
                self.send(gives, made, Vec::new(), span)
            }
            _ => Ok(made),
        }
    }

    pub(crate) fn handed_last(&self, id: ast::ExprId) -> Option<LocalId> {
        let Ast::Call(call) = &self.exprs[id].kind else { return None };
        let makes = self.exprs[call.callee]
            .name()
            .is_some_and(|name| matches!(&**name, "dict" | "list" | "set") && self.is_unhidden(name));
        let [only] = call.args.as_slice() else { return None };
        let name = self.exprs[*only].name().filter(|_| makes && call.keywords.is_empty())?;
        let local = *self.names.get(name)?;
        let info = &self.locals[large(local.0)];
        let is_lent = info.hold != Hold::Own || info.kind.lent().is_some();
        let params = self.world.func(self.id).params.as_ref()?;
        let is_read = params.iter().any(|param| param.name == *name && param.mode != Mode::Keep);
        (!is_lent && !is_read).then_some(local)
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
        if !self.scope.in_program() || classes.is_shared(&self.of(own)) || !all.iter().all(is_taken) {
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
        if in_program(unit) || !self.world.classes.borrows(of) || !has(exprs, &func.decorators, "separates") {
            return Ok(None);
        }
        let Some(owned) = self.method_of(*one, methods::OWNED_ITEMS) else {
            return Ok(None);
        };
        self.result_of(owned, span).map_err(|_| Failed)?;
        self.send(owned, *one, Vec::new(), span).map(Some)
    }
}
