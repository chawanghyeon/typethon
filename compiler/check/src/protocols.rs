use std::collections::BTreeSet;

use types::syntax::diagnostics::{Code, Fix, Span, large, small};
use types::syntax::{Case, ExprKind, Exprs, Literal, Name, Pattern, PatternKind, Stmt, StmtKind};
use types::{ClassId, Mode, Type};

use crate::context::FnCx;
use crate::funcs::{EQUALS, SHOWS, has};
use crate::world::World;
use crate::{Checked, Failed};

pub(crate) const PARTS: [(&str, &[&str]); 8] = [
    ("Iterable", &["__iter__"]),
    ("Iterator", &["__next__"]),
    ("Mapping", &["__getitem__", "__iter__", "__len__"]),
    ("MutableMapping", &["__delitem__", "__getitem__", "__iter__", "__len__", "__setitem__"]),
    ("Sequence", &["__getitem__", "__len__"]),
    ("MutableSequence", &["__delitem__", "__getitem__", "__len__", "__setitem__", "insert"]),
    ("Set", &["__contains__", "__iter__", "__len__"]),
    ("MutableSet", &["__contains__", "__iter__", "__len__", "add", "discard"]),
];

impl World<'_> {
    pub(crate) fn is_protocol(&self, decl: usize) -> bool {
        let class = &self.class_decls[decl];
        let exprs = &self.units[class.unit].module.exprs;
        class.in_program() && has(exprs, &class.decl.bases, "Protocol")
    }

    pub(crate) fn overrider(&self, id: ClassId, name: &str) -> Option<ClassId> {
        let own = self.find_method(id, name);
        let mut all = (0..self.infos.len()).map(|at| ClassId(small(at)));
        all.find(|one| {
            *one != id
                && self.class_decls[self.infos[large(one.0)].decl].in_program()
                && self.classes.is_below(*one, id)
                && self.find_method(*one, name) != own
        })
    }

    pub(crate) fn parts_left(&self, id: ClassId) -> Vec<&'static str> {
        let mut left = Vec::new();
        for at in self.lineage(self.infos[large(id.0)].decl) {
            let home = &self.class_decls[at];
            if !home.in_program() {
                continue;
            }
            let exprs = &self.units[home.unit].module.exprs;
            for base in &home.decl.bases {
                let head = match &exprs[*base].kind {
                    ExprKind::Subscript(head, _) => *head,
                    _ => *base,
                };
                let parts = PARTS.iter().filter(|(name, _)| has(exprs, &[head], name));
                left.extend(parts.flat_map(|(_, parts)| *parts).copied());
            }
        }
        let is_own = |(home, _): (usize, usize)| self.class_decls[home].in_program();
        left.retain(|part| !self.find_method(id, part).is_some_and(is_own));
        left.sort_unstable();
        left.dedup();
        left
    }

    pub(crate) fn abstract_method(&self, id: ClassId) -> Option<Name> {
        for class in self.classes.lines_above(id) {
            let home = &self.class_decls[self.infos[large(class.0)].decl];
            let exprs = &self.units[home.unit].module.exprs;
            for stmt in &home.decl.body {
                if let StmtKind::Function(decl) = &stmt.kind
                    && has(exprs, &decl.decorators, "abstractmethod")
                    && self
                        .find_method(id, &decl.name)
                        .is_some_and(|(found, _)| found == self.infos[large(class.0)].decl)
                {
                    return Some(decl.name.clone());
                }
            }
        }
        None
    }

    pub(crate) fn note_fits(&mut self, id: ClassId) {
        let is_new = self.classes[id].is_protocol;
        for decl in (0..self.class_decls.len()).filter(|_| is_new) {
            if self.class_decls[decl].in_program() && self.class_vars(decl).is_empty() {
                self.class(decl, Vec::new());
            }
        }
        for other in (0..self.infos.len()).map(|at| ClassId(small(at))).filter(|other| *other != id) {
            let mut pairs = Vec::new();
            if is_new {
                pairs.push((other, id));
            }
            if self.classes[other].is_protocol {
                pairs.push((id, other));
            }
            for (class, protocol) in pairs {
                if self.has_members(class, protocol) && !self.classes[class].fits.contains(&protocol) {
                    self.classes.0[large(class.0)].fits.push(protocol);
                }
            }
        }
    }

    fn program_classes(&self) -> impl Iterator<Item = ClassId> + use<> {
        (0..self.infos.len()).map(|at| ClassId(small(at)))
    }

    fn is_kind_of(&self, one: ClassId, above: ClassId) -> bool {
        self.classes.lines_above(one).contains(&above)
    }

    pub(crate) fn is_wholly(&self, one: &Type, wanted: &[Type]) -> bool {
        wanted.iter().any(|class| self.fits(one, class) || (*one == Type::Bool && *class == Type::Int))
    }

    pub(crate) fn may_turn_out(&self, class: &Type, of: &Type) -> bool {
        of.class().is_some() && self.may_be_both(class, of)
    }

    pub(crate) fn may_be_both(&self, one: &Type, of: &Type) -> bool {
        let both = |(a, b): (ClassId, ClassId)| {
            let mut ids = (0..self.infos.len()).map(|at| ClassId(small(at)));
            ids.any(|id| self.classes.is_below(id, a) && self.classes.is_below(id, b))
        };
        self.fits(one, of)
            || one.class().zip(of.class()).is_some_and(|pair| {
                let is_spread = |class| self.classes.is_spread(class);
                (is_spread(pair.0) || is_spread(pair.1)) && both(pair)
            })
    }

    pub(crate) fn is_shown(&self, class: ClassId) -> bool {
        self.infos[large(class.0)].data.is_some_and(|data| data.shows)
            || !self.class_decls[self.infos[large(class.0)].decl].in_program()
            || self.find_method(class, "__repr__").is_some()
    }

    fn check_below(&mut self, class: ClassId, protocol: ClassId, span: Span) {
        let below: Vec<ClassId> = self.program_classes().filter(|id| self.is_kind_of(*id, class)).collect();
        for one in below {
            if one != class
                && let Some(lacks) = self.misfit(one, protocol)
            {
                let [own, wanted] = [one, protocol].map(|id| self.infos[large(id.0)].shown.clone());
                let text = format!("`{own}` cannot stand in for `{wanted}`: {lacks}");
                let help =
                    format!("give `{own}` each method and field that `{wanted}` lists, with the same types");
                self.error_with(Code::SubclassAsBase, span, text, Fix::help(help));
            }
        }
    }

    pub(crate) fn check_stored(&mut self) {
        let mut waiting: Vec<(ClassId, ClassId, Span)> =
            self.stored.iter().map(|((class, protocol), span)| (*class, *protocol, *span)).collect();
        let mut seen = BTreeSet::new();
        while let Some((class, protocol, span)) = waiting.pop() {
            if self.classes[class].is_protocol || !seen.insert((class, protocol)) {
                continue;
            }
            self.check_below(class, protocol, span);
            let further = self.stored.keys().filter(|(from, _)| *from == protocol);
            waiting.extend(further.map(|(_, to)| (class, *to, span)));
            let reaches =
                |wanted: &str| self.virtuals.iter().any(|(of, name, _)| (*of, &**name) == (protocol, wanted));
            let shown = &self.infos[large(class.0)].shown;
            let text = if reaches(SHOWS) && !self.is_shown(class) {
                format!("{shown} has no `__repr__`, so it cannot be printed")
            } else if reaches(EQUALS) && !self.is_comparable(class) {
                format!("unsupported comparison for {shown}")
            } else {
                continue;
            };
            self.error(Code::UnsupportedOperator, span, text);
        }
    }

    fn members(&self, protocol: ClassId) -> BTreeSet<Name> {
        let homes = self.lineage(self.infos[large(protocol.0)].decl);
        homes.into_iter().flat_map(|home| self.class_decls[home].method_names()).collect()
    }

    fn has_method(&self, class: ClassId, protocol: ClassId, name: &str) -> bool {
        self.find_method(class, name).is_some_and(|(home, at)| {
            self.classes[class].is_protocol
                || !self.is_protocol(home)
                || !self.is_left_open(home, at)
                || !self.class_decls[self.infos[large(protocol.0)].decl].in_program()
        })
    }

    fn is_left_open(&self, home: usize, at: usize) -> bool {
        let class = &self.class_decls[home];
        let exprs = &self.units[class.unit].module.exprs;
        matches!(&class.decl.body[at].kind, StmtKind::Function(decl) if is_empty(exprs, &decl.body))
    }

    fn lacks(&self, class: ClassId, protocol: ClassId) -> Option<String> {
        let shown = &self.infos[large(class.0)].shown;
        if let Some(name) = self.members(protocol).iter().find(|name| !self.has_method(class, protocol, name))
        {
            return Some(format!("`{shown}` has no method `{name}`"));
        }
        let own = &self.classes[class].fields;
        self.classes[protocol].fields.iter().find_map(|wanted| {
            let name = &wanted.name;
            match own.iter().find(|field| field.name == *name) {
                None => Some(format!("`{shown}` has no field `{name}`")),
                Some(field) if field.kind != wanted.kind => {
                    Some(format!("its field `{name}` is {}, not {}", field.kind, wanted.kind))
                }
                Some(_) => None,
            }
        })
    }

    fn has_members(&self, class: ClassId, protocol: ClassId) -> bool {
        self.class_decls[self.infos[large(class.0)].decl].in_program()
            && !(self.members(protocol).is_empty() && self.classes[protocol].fields.is_empty())
            && self.lacks(class, protocol).is_none()
    }

    pub(crate) fn misfit(&mut self, class: ClassId, protocol: ClassId) -> Option<String> {
        let lacks = self.lacks(class, protocol);
        lacks.or_else(|| self.members(protocol).iter().find_map(|name| self.differs(class, protocol, name)))
    }

    fn differs(&mut self, class: ClassId, protocol: ClassId, name: &str) -> Option<String> {
        let (wanted, given) = (self.method(protocol, name)?, self.method(class, name)?);
        let [wanted, given] = [(wanted, protocol), (given, class)].map(|(id, of)| {
            let shown = self.infos[large(of.0)].shown.clone();
            let func = self.at_least_checked(id);
            let params: Vec<_> = func.params.iter().flatten().cloned().collect();
            (format!("{shown}.{}", func.name), params, func.result.clone().unwrap_or(Type::None))
        });
        let name = &given.0;
        if given.1.len() != wanted.1.len() {
            return Some(format!("`{name}` takes {} parameters, not {}", given.1.len(), wanted.1.len()));
        }
        for (at, (mine, theirs)) in given.1.iter().zip(&wanted.1).enumerate() {
            let own = &mine.name;
            if at > 0 && mine.kind != theirs.kind {
                return Some(format!("`{name}` takes `{own}` as {}, not {}", mine.kind, theirs.kind));
            }
            if mine.mode != theirs.mode {
                let [mine, theirs] = [mine.mode, theirs.mode].map(contract);
                return Some(format!("`{name}` takes `{own}` {mine}, and `{}` {theirs}", wanted.0));
            }
        }
        (given.2 != wanted.2).then(|| format!("`{name}` returns {}, not {}", given.2, wanted.2))
    }

    pub(crate) fn frozen_below(&self, protocol: ClassId) -> Option<Type> {
        let mut ids = (0..self.infos.len()).map(|at| ClassId(small(at)));
        let is_frozen = |id: &ClassId| {
            self.classes[*id].fits.contains(&protocol)
                && self.infos[large(id.0)].data.is_some_and(|data| data.is_frozen && !data.is_record)
        };
        ids.find(is_frozen).filter(|_| self.classes[protocol].is_protocol).map(|id| self.type_of(id))
    }

    pub(crate) fn no_protocol_beside(&mut self, whole: &Type, span: Span) -> Checked<()> {
        let is_protocol = |one: &&Type| one.class().is_some_and(|class| self.classes[class].is_protocol);
        let classes: Vec<&Type> = whole.members().iter().filter(|one| one.class().is_some()).collect();
        let [first, second, ..] = classes.as_slice() else {
            return Ok(());
        };
        let Some(protocol) = classes.iter().copied().find(is_protocol) else {
            return Ok(());
        };
        let text = format!(
            "a union cannot hold both {first} and {second}: an object of a class that fits `{protocol}` could be held as either"
        );
        let help = format!("annotate `{protocol}`, or list the classes without the protocol");
        self.error_with(Code::InvalidTypeForm, span, text, Fix::help(help));
        Err(Failed)
    }

    pub(crate) fn check_bases(&mut self) {
        for at in 0..self.class_decls.len() {
            let class = &self.class_decls[at];
            if !class.in_program() || self.is_protocol(at) || !self.class_vars(at).is_empty() {
                continue;
            }
            for base in class.decl.bases.clone() {
                let unit = self.class_decls[at].unit;
                let above = self.class_decl(unit, base).filter(|above| self.is_protocol(*above));
                let Some(above) = above.filter(|above| self.class_vars(*above).is_empty()) else {
                    continue;
                };
                let (class, protocol) = (self.class(at, Vec::new()), self.class(above, Vec::new()));
                if self.abstract_method(class).is_none()
                    && let Some(lacks) = self.misfit(class, protocol)
                {
                    let [own, wanted] = [class, protocol].map(|id| self.infos[large(id.0)].shown.clone());
                    let span = self.units[unit].module.exprs[base].span;
                    let text = format!("`{own}` does not fit `{wanted}`: {lacks}");
                    self.error(Code::InvalidClassDefinition, span, text);
                }
            }
        }
    }
}

fn contract(mode: Mode) -> &'static str {
    match mode {
        Mode::Read => "as read-only",
        Mode::Change => "as `inout`",
        Mode::Keep => "as `own`",
    }
}

pub(crate) fn is_empty(exprs: &Exprs, body: &[Stmt]) -> bool {
    body.iter().all(|stmt| match &stmt.kind {
        StmtKind::Pass => true,
        StmtKind::Expr(id) => {
            matches!(exprs[*id].kind, ExprKind::Ellipsis | ExprKind::Literal(Literal::Str(_)))
        }
        _ => false,
    })
}

pub(crate) fn is_stub(exprs: &Exprs, body: &[Stmt]) -> bool {
    match body.split_last() {
        Some((Stmt { kind: StmtKind::Raise(..), .. }, above)) => is_empty(exprs, above),
        _ => is_empty(exprs, body),
    }
}

impl FnCx<'_, '_> {
    fn covers(&self, pattern: &Pattern, class: ClassId) -> bool {
        match &pattern.kind {
            PatternKind::Or(all) => all.iter().any(|one| self.covers(one, class)),
            PatternKind::Capture(_, inner) => inner.as_ref().is_none_or(|one| self.covers(one, class)),
            PatternKind::Class { class: named, args, named: fields } => {
                let takes_all = |one: &Pattern| matches!(one.kind, PatternKind::Capture(_, None));
                let decl = self.class_at(*named);
                args.iter().chain(fields.iter().map(|(_, one)| one)).all(takes_all)
                    && self
                        .world
                        .lineage(self.world.infos[large(class.0)].decl)
                        .iter()
                        .any(|one| Some(*one) == decl)
            }
            _ => false,
        }
    }

    pub(crate) fn classes_left(&self, cases: &[Case], of: ClassId) -> Option<Vec<String>> {
        let world = &self.world;
        let ids = (0..world.infos.len()).map(|at| ClassId(small(at)));
        let is_made = |id: &ClassId| {
            world.classes.is_below(*id, of)
                && !world.classes[*id].is_protocol
                && world.abstract_method(*id).is_none()
        };
        let made: Vec<ClassId> = ids.filter(is_made).collect();
        let is_left =
            |id: &ClassId| !cases.iter().any(|case| case.guard.is_none() && self.covers(&case.pattern, *id));
        (!made.is_empty() && !made.iter().any(is_left)).then(Vec::new)
    }

    pub(crate) fn not_fitting(&mut self, (got, wanted): (&Type, &Type), span: Span) -> Option<Failed> {
        let (class, protocol) = (got.class()?, wanted.class()?);
        if !self.world.classes[protocol].is_protocol {
            return None;
        }
        if self.world.func_type(got).is_some() {
            let text = format!("only an object fits the protocol `{wanted}`, and this is a function");
            let help = Fix::help(format!("write `{got}` as the type of the place, in place of `{wanted}`"));
            return self.fail_with::<()>(Code::InvalidArgumentType, span, text, help).err();
        }
        let lacks = self.world.misfit(class, protocol)?;
        let text = format!("`{got}` does not fit the protocol `{wanted}`: {lacks}");
        self.fail::<()>(Code::InvalidArgumentType, span, text).err()
    }

    pub(crate) fn stands_for_protocol(&mut self, got: &Type, wanted: &Type, span: Span) -> bool {
        let (Some(class), Some(protocol)) = (got.class(), wanted.class()) else {
            return true;
        };
        if !self.world.classes[protocol].is_protocol || class == protocol {
            return true;
        }
        let is_same = self.world.misfit(class, protocol).is_none();
        if is_same {
            self.world.stored.entry((class, protocol)).or_insert(span);
        }
        is_same
    }
}
