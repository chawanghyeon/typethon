use std::collections::{BTreeMap, BTreeSet};

use diagnostics::Span;

use crate::Reader;
use crate::tree::{Class, ExprId, ExprKind, Name, Stmt, StmtKind};

type Places = BTreeSet<(Name, Name)>;

const KINDS: [&str; 8] =
    ["Enum", "IntEnum", "StrEnum", "Flag", "IntFlag", "NamedTuple", "TypedDict", "Protocol"];

struct Stored {
    class: Name,
    name: Name,
    target: ExprId,
    is_own: bool,
}

fn whole(class: &Name, name: &Name) -> Name {
    Name::from(format!("{class}.{name}"))
}

impl Reader<'_> {
    pub(crate) fn share_values(&mut self, body: &mut Vec<Stmt>) {
        let mut stored = Vec::new();
        self.stored_in(body, None, &mut stored);
        let bases: BTreeSet<Name> = body.iter().flat_map(|stmt| self.bases_of(stmt)).collect();
        let own: Places =
            stored.iter().filter(|one| one.is_own).map(|one| (one.class.clone(), one.name.clone())).collect();
        let through = |one: &&Stored| {
            let is_class = self.attribute(one.target).is_some_and(|(of, _)| *of == one.class);
            !one.is_own && (is_class || !bases.contains(&one.class))
        };
        let assigned: Places =
            stored.iter().filter(through).map(|one| (one.class.clone(), one.name.clone())).collect();
        let targets: Vec<(ExprId, Name)> =
            stored.iter().filter(through).map(|one| (one.target, whole(&one.class, &one.name))).collect();
        let mut shared = Places::new();
        let plain = self.plain_classes(body);
        for stmt in std::mem::take(body) {
            let mut stmt = stmt;
            let mut above = Vec::new();
            if let StmtKind::Class(class) = &mut stmt.kind {
                let is_plain = plain.contains(&class.name);
                above = self.taken_from(class, (&assigned, &own, is_plain), &mut shared);
            }
            body.append(&mut above);
            body.push(stmt);
        }
        for (target, name) in targets {
            let is_shared = shared.iter().any(|(class, one)| whole(class, one) == name);
            if is_shared {
                self.exprs.swap(target, ExprKind::Name(name));
            }
        }
        if !shared.is_empty() {
            self.declare(body, &shared);
        }
    }

    fn bases_of(&self, stmt: &Stmt) -> Vec<Name> {
        match &stmt.kind {
            StmtKind::Class(class) => {
                class.bases.iter().filter_map(|id| self.exprs[*id].name().cloned()).collect()
            }
            _ => Vec::new(),
        }
    }

    fn plain_classes(&self, body: &[Stmt]) -> BTreeSet<Name> {
        let mut plain = BTreeSet::new();
        for stmt in body {
            match &stmt.kind {
                StmtKind::Import(import) if import.from.is_some() => {
                    let taken = import.names.iter().filter(|one| !KINDS.contains(&&*one.name));
                    plain.extend(taken.map(|one| one.bound.as_ref().unwrap_or(&one.name).clone()));
                }
                StmtKind::Class(class) if class.bases.iter().all(|id| self.is_plain(*id, &plain)) => {
                    plain.insert(class.name.clone());
                }
                _ => {}
            }
        }
        plain
    }

    fn is_plain(&self, base: ExprId, plain: &BTreeSet<Name>) -> bool {
        match &self.exprs[base].kind {
            ExprKind::Name(name) => plain.contains(name),
            ExprKind::Attribute(_, name) => !KINDS.contains(&&**name),
            ExprKind::Subscript(of, _) => self.is_plain(*of, plain),
            _ => false,
        }
    }

    fn attribute(&self, id: ExprId) -> Option<(&Name, &Name)> {
        match &self.exprs[id].kind {
            ExprKind::Attribute(of, name) => Some((self.exprs[*of].name()?, name)),
            _ => None,
        }
    }

    fn stored_in(&self, body: &[Stmt], class: Option<&Name>, out: &mut Vec<Stored>) {
        for stmt in body {
            let target = match &stmt.kind {
                StmtKind::Assign(targets, _) => targets.first(),
                StmtKind::Augmented(target, ..) | StmtKind::Annotated { target, .. } => Some(target),
                _ => None,
            };
            if let Some(target) = target
                && let Some((of, name)) = self.attribute(*target)
            {
                let home = match (&**of, class) {
                    ("self" | "cls", Some(class)) => class.clone(),
                    _ => of.clone(),
                };
                let is_own = &**of == "self";
                out.push(Stored { class: home, name: name.clone(), target: *target, is_own });
            }
            match &stmt.kind {
                StmtKind::Function(inner) => self.stored_in(&inner.body, class, out),
                StmtKind::Class(inner) => self.stored_in(&inner.body, Some(&inner.name), out),
                _ => stmt.blocks().into_iter().for_each(|block| self.stored_in(block, class, out)),
            }
        }
    }

    fn is_marked(&self, annotation: ExprId, mark: &str) -> bool {
        let of = match &self.exprs[annotation].kind {
            ExprKind::Subscript(of, _) => *of,
            _ => annotation,
        };
        self.exprs[of].name().is_some_and(|name| &**name == mark)
    }

    fn taken_from(
        &mut self,
        class: &mut Class,
        (assigned, own, is_plain): (&Places, &Places, bool),
        shared: &mut Places,
    ) -> Vec<Stmt> {
        let mut above = Vec::new();
        let mut known: BTreeMap<Name, ExprId> = BTreeMap::new();
        let is_data = !class.decorators.is_empty();
        for stmt in &mut class.body {
            let given = given_by(stmt);
            let named = given.and_then(|(target, ..)| self.exprs[target].name().cloned());
            let Some(((target, annotation, value), name)) = given.zip(named) else {
                continue;
            };
            let place = (class.name.clone(), name.clone());
            let is_field = is_data && annotation.is_some_and(|id| !self.is_marked(id, "ClassVar"));
            let is_made = is_plain && !own.contains(&place) && self.is_worked_out(value);
            let is_dunder = name.starts_with("__");
            if is_dunder || is_field || !(is_made || assigned.contains(&place)) {
                known.insert(name, value);
                continue;
            }
            self.beside(value, &known);
            let span = self.exprs[value].span;
            let read = self.exprs.add(ExprKind::Name(whole(&class.name, &name)), span);
            known.insert(name.clone(), read);
            let target = self.exprs.add(ExprKind::Name(whole(&class.name, &name)), self.exprs[target].span);
            let kind = self.told_apart(target, annotation, value);
            above.push(Stmt { kind, span: stmt.span });
            give(stmt, read);
            shared.insert(place);
        }
        above
    }

    fn told_apart(&self, target: ExprId, annotation: Option<ExprId>, value: ExprId) -> StmtKind {
        let is_marked = annotation.is_some_and(|id| self.is_marked(id, "ClassVar"));
        match (annotation, annotation.map(|id| &self.exprs[id].kind)) {
            (_, Some(ExprKind::Subscript(_, inner))) if is_marked => {
                StmtKind::Annotated { target, annotation: *inner, value: Some(value) }
            }
            (Some(annotation), _) if !is_marked => {
                StmtKind::Annotated { target, annotation, value: Some(value) }
            }
            _ => StmtKind::Assign(vec![target], value),
        }
    }

    fn is_worked_out(&self, value: ExprId) -> bool {
        matches!(
            &self.exprs[value].kind,
            ExprKind::List(_)
                | ExprKind::Dict(_)
                | ExprKind::Set(_)
                | ExprKind::Many { .. }
                | ExprKind::Call(_)
        )
    }

    fn beside(&mut self, value: ExprId, known: &BTreeMap<Name, ExprId>) {
        let span: Span = self.exprs[value].span;
        for id in self.exprs.since(0) {
            let one = &self.exprs[id];
            if one.span.start >= span.start
                && one.span.end <= span.end
                && let Some(other) = one.name().and_then(|name| known.get(name))
            {
                let kind = self.exprs[*other].kind.clone();
                self.exprs.swap(id, kind);
            }
        }
    }

    fn declare(&self, body: &mut [Stmt], shared: &Places) {
        for stmt in body {
            match &mut stmt.kind {
                StmtKind::Class(class) => {
                    self.declare(&mut class.body, shared);
                }
                StmtKind::Function(made) => {
                    let names = self.mentioned(made.signature_end, shared);
                    if !names.is_empty() {
                        let span = made.signature_end;
                        made.body.insert(0, Stmt { kind: StmtKind::Global(names), span });
                    }
                }
                _ => {}
            }
        }
    }

    fn mentioned(&self, start: Span, shared: &Places) -> Vec<Name> {
        let Some(range) = self.nesting.reads.get(&start.start) else {
            return Vec::new();
        };
        let mut found = BTreeSet::new();
        for id in self.exprs.since(range.start).take(range.len()) {
            match &self.exprs[id].kind {
                ExprKind::Attribute(of, name) => {
                    let is_other = |class: &Name| {
                        self.exprs[*of].name().is_some_and(|of| of != class && self.nesting.is_class(of))
                    };
                    let homes = shared.iter().filter(|(class, one)| one == name && !is_other(class));
                    found.extend(homes.map(|(class, one)| whole(class, one)));
                }
                ExprKind::Name(name) if name.contains('.') => {
                    let is_it = shared.iter().any(|(class, one)| whole(class, one) == *name);
                    found.extend(is_it.then(|| name.clone()));
                }
                _ => {}
            }
        }
        found.into_iter().collect()
    }
}

fn given_by(stmt: &Stmt) -> Option<(ExprId, Option<ExprId>, ExprId)> {
    match &stmt.kind {
        StmtKind::Assign(targets, value) => match targets[..] {
            [target] => Some((target, None, *value)),
            _ => None,
        },
        StmtKind::Annotated { target, annotation, value } => Some((*target, Some(*annotation), (*value)?)),
        _ => None,
    }
}

fn give(stmt: &mut Stmt, read: ExprId) {
    match &mut stmt.kind {
        StmtKind::Assign(_, value) => *value = read,
        StmtKind::Annotated { value, .. } => *value = Some(read),
        _ => {}
    }
}
