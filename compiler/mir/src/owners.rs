use std::collections::{BTreeMap, BTreeSet};

use types::syntax::diagnostics::{large, small};
use types::{ExprId, ExprKind, Hold, Local, LocalId};

use crate::build::Builder;
use crate::webs::{Role, Webs};

#[derive(Default)]
pub(crate) struct Owners {
    whole: BTreeSet<LocalId>,
    parts: Vec<(LocalId, Vec<Role>)>,
}

fn held(known: &Local) -> Local {
    let kind = known.kind.lent().unwrap_or(&known.kind).clone();
    Local { hold: Hold::Own, kind, ..known.clone() }
}

impl Owners {
    pub(crate) fn is_empty(&self) -> bool {
        self.whole.is_empty() && self.parts.is_empty()
    }

    pub(crate) fn apply(self, locals: &mut Vec<Local>, parted: &mut BTreeMap<Role, LocalId>) {
        for local in self.whole {
            let known = &mut locals[large(local.0)];
            *known = held(known);
        }
        for (local, roles) in self.parts {
            let into = LocalId(small(locals.len()));
            let own = held(&locals[large(local.0)]);
            locals.push(own);
            parted.extend(roles.into_iter().map(|role| (role, into)));
        }
    }
}

impl Builder<'_> {
    pub(crate) fn owners(&self, params: usize) -> Owners {
        let Some(webs) = self.webs() else {
            return Owners::default();
        };
        let all = webs.all();
        let mut owned: BTreeSet<usize> =
            all.iter().copied().filter(|web| large(webs.local(*web).0) >= params).collect();
        loop {
            let is_kept = |web: &usize| {
                self.is_plain_owner(webs.local(*web))
                    || webs.gives(*web).all(|id| {
                        self.owns(id, &|id| webs.of.get(&(id, false)).is_some_and(|web| owned.contains(web)))
                    })
            };
            let kept: BTreeSet<usize> = owned.iter().copied().filter(is_kept).collect();
            if kept.len() == owned.len() {
                break;
            }
            owned = kept;
        }
        let is_whole = |local: LocalId| webs.of_local(local).is_subset(&owned);
        let hands_on = |id: ExprId| {
            matches!(self.tree[id].kind, ExprKind::Local(_))
                && webs.read_of(id).is_some_and(|read| webs.is_replaced_next(&self.blocks, read))
        };
        let is_named = |web: &usize| !self.locals[large(webs.local(*web).0)].name.is_empty();
        let taking = owned.iter().copied().filter(|web| is_named(web) && webs.gives(*web).any(hands_on));
        let mut waiting: Vec<usize> = webs.moved.intersection(&owned).copied().chain(taking).collect();
        let mut taken: BTreeSet<usize> = BTreeSet::new();
        while let Some(web) = waiting.pop() {
            if !taken.insert(web) {
                continue;
            }
            webs.gives(web).for_each(|id| self.sources(id, &webs, &mut waiting));
            if is_whole(webs.local(web)) {
                waiting.extend(webs.of_local(webs.local(web)));
            }
        }
        let is_new = |web: &usize| !self.is_plain_owner(webs.local(*web));
        let (whole, parts): (Vec<usize>, Vec<usize>) =
            taken.into_iter().filter(is_new).partition(|web| is_whole(webs.local(*web)));
        Owners {
            whole: whole.into_iter().map(|web| webs.local(web)).collect(),
            parts: parts.into_iter().map(|web| (webs.local(web), webs.roles(web).collect())).collect(),
        }
    }

    fn sources(&self, id: ExprId, webs: &Webs, found: &mut Vec<usize>) {
        match &self.tree[id].kind {
            ExprKind::Local(_) => found.extend(webs.of.get(&(id, false))),
            ExprKind::Choice(_, then, other) => {
                self.sources(*then, webs, found);
                self.sources(*other, webs, found);
            }
            ExprKind::Member(of)
            | ExprKind::Block(_, of)
            | ExprKind::Set(_, _, of)
            | ExprKind::Into(of)
            | ExprKind::Lend(of) => {
                self.sources(*of, webs, found);
            }
            _ => {}
        }
    }

    pub(crate) fn owns(&self, id: ExprId, taken: &dyn Fn(ExprId) -> bool) -> bool {
        match &self.tree[id].kind {
            ExprKind::Local(local) => self.is_plain_owner(self.part(*local, (id, false))) || taken(id),
            ExprKind::Member(of) | ExprKind::Lend(of) => self.owns(*of, taken),
            ExprKind::Choice(_, then, other) => self.owns(*then, taken) && self.owns(*other, taken),
            ExprKind::Block(_, value) | ExprKind::Set(_, _, value) | ExprKind::Into(value) => {
                self.owns(*value, taken)
            }
            ExprKind::Global(_) | ExprKind::Field(..) => false,
            ExprKind::Call(func, _) | ExprKind::Virtual(func, _) if self.lending(*func) => false,
            _ => self.tree[id].of.lent().is_none(),
        }
    }

    pub(crate) fn is_plain_owner(&self, local: LocalId) -> bool {
        let known = &self.locals[large(local.0)];
        known.hold == Hold::Own && known.kind.lent().is_none()
    }

    pub(crate) fn part(&self, local: LocalId, role: Role) -> LocalId {
        self.parted.get(&role).copied().unwrap_or(local)
    }
}
