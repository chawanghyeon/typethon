use std::collections::{BTreeMap, BTreeSet};

use mir::types::syntax::diagnostics::large;
use mir::types::{ClassId, FuncId, Hold, Mode, Program, Type};
use mir::{Body, Callee, Effect, End, Inside, Operand, Place, Root, Value, of_end, of_step, operands};

use crate::replaced::{Handed, Slot, handed, slots};

type Globals = BTreeSet<usize>;

#[derive(Default)]
struct Summary {
    changes: Globals,
    late: Globals,
    reads: Globals,
    lends: Globals,
    calls: BTreeSet<FuncId>,
    resumes: BTreeSet<FuncId>,
    ends: BTreeSet<FuncId>,
    closes: bool,
    given: BTreeSet<Slot>,
    handed: Vec<Handed>,
}

pub(crate) struct Summaries<'a> {
    program: &'a Program,
    known: BTreeMap<FuncId, Summary>,
    generators: Vec<(FuncId, Type)>,
}

impl<'a> Summaries<'a> {
    pub(crate) fn new(bodies: &[Body], program: &'a Program) -> Self {
        let gives = |body: &Body| body.gives.clone().map(|gives| (body.id, gives));
        let generators = bodies.iter().filter_map(gives).collect();
        let mut made = Self { program, known: BTreeMap::new(), generators };
        let with_body: BTreeSet<FuncId> = bodies.iter().map(|body| body.id).collect();
        for body in bodies {
            let mut summary = made.of_body(body);
            summary.given = slots(body, program, &|id| with_body.contains(&id));
            summary.handed = handed(body, program);
            made.known.insert(body.id, summary);
        }
        made.close();
        made
    }

    fn close(&mut self) {
        let mut changed = true;
        while changed {
            changed = false;
            let ids: Vec<FuncId> = self.known.keys().copied().collect();
            for id in ids {
                let Some(mut own) = self.known.remove(&id) else { continue };
                let long = |own: &Summary| {
                    let globals = own.changes.len() + own.late.len() + own.lends.len() + own.reads.len();
                    globals + own.given.len()
                };
                let before = long(&own);
                let closed = own.closes;
                for called_id in own.calls.iter().copied().map(Some) {
                    let Some(called) = called_id.and_then(|called| self.known.get(&called)) else { continue };
                    own.closes |= called.closes;
                    own.changes.extend(&called.changes);
                    own.late.extend(&called.late);
                    own.lends.extend(&called.lends);
                    own.reads.extend(&called.reads);
                    let is_wide = |slot: &&Slot| !matches!(slot, Slot::Param(_));
                    let is_start = called_id == self.program.starts;
                    own.given.extend(called.given.iter().filter(|slot| !is_start && is_wide(slot)));
                }
                let is_given = |(func, at, _): &&Handed| {
                    self.known.get(func).is_some_and(|known| known.given.contains(&Slot::Param(*at)))
                };
                let slots: Vec<Slot> = own.handed.iter().filter(is_given).map(|(.., slot)| *slot).collect();
                own.given.extend(slots);
                for resumed in own.resumes.iter().filter_map(|resumed| self.known.get(resumed)) {
                    own.late.extend(resumed.changes.iter().chain(&resumed.late));
                }
                for ended in own.ends.iter().filter_map(|ended| self.known.get(ended)) {
                    if ended.closes {
                        own.late.extend(ended.changes.iter().chain(&ended.late));
                    }
                }
                changed |= own.closes != closed;
                changed |= long(&own) > before;
                self.known.insert(id, own);
            }
        }
    }

    fn of_body(&self, body: &Body) -> Summary {
        let mut found = Summary::default();
        for block in &body.blocks {
            if let End::Yield { unwind, .. } = &block.end
                && let End::Call { unwind, .. } = &body.blocks[large(unwind.0)].end
            {
                found.closes |= !matches!(body.blocks[large(unwind.0)].end, End::Resume);
            }
            let mut see = |effect: Effect| match effect {
                Effect::Fill(place) => found.changes.extend(global(body, place)),
                Effect::End(place) => {
                    let of = body.kind(place, &self.program.classes, &self.program.values);
                    found.calls.extend(self.enders(&of));
                }
                Effect::Read(Place { root: Root::Global(at), .. })
                | Effect::Move(Place { root: Root::Global(at), .. }) => {
                    found.reads.insert(*at);
                }
                _ => {}
            };
            block.steps.iter().for_each(|step| of_step(&step.kind, &mut see));
            of_end(&block.end, &mut see);
            for step in &block.steps {
                if let mir::StepKind::Set(_, value @ Value::Use(_)) = &step.kind {
                    found.lends.extend(operands(value).into_iter().filter_map(|of| lent(body, of)));
                }
            }
            if let End::Call { callee, args, .. } = &block.end {
                found.calls.extend(self.called(*callee));
                found.resumes.extend(self.resumed(*callee, &["raw_step", "raw_throw"]));
                found.ends.extend(self.resumed(*callee, &["raw_end"]));
                found.lends.extend(args.iter().filter_map(|arg| lent(body, arg)));
                let is_changed = |arg: &&Operand| matches!(arg, Operand::Refer(_, Mode::Change));
                found.changes.extend(args.iter().filter(is_changed).filter_map(|arg| lent(body, arg)));
            }
        }
        found
    }

    fn resumed(&self, callee: Callee, names: &[&str]) -> Vec<FuncId> {
        let (Callee::Direct(func) | Callee::Virtual(func)) = callee;
        let signature = &self.program.signatures[large(func.0)];
        let given = signature.params.first().map(|param| &param.kind);
        match given {
            Some(Type::Raw(of)) if names.contains(&&*signature.name) => {
                let same = self.generators.iter().filter(|(_, gives)| *gives == **of);
                same.map(|(func, _)| *func).collect()
            }
            _ => Vec::new(),
        }
    }

    pub(crate) fn closes(&self, called: &[FuncId]) -> bool {
        called.iter().filter_map(|id| self.known.get(id)).any(|summary| summary.closes)
    }

    pub(crate) fn called(&self, callee: Callee) -> Vec<FuncId> {
        match callee {
            Callee::Direct(func) => vec![func],
            Callee::Virtual(func) => {
                let classes = &self.program.classes.0;
                let mut slots =
                    classes.iter().map(|class| class.slots.iter().position(|one| *one == Some(func)));
                let slot = slots.find_map(|slot| slot);
                let all = classes.iter().filter_map(|class| *class.slots.get(slot?)?);
                all.chain([func]).collect()
            }
        }
    }

    pub(crate) fn makes_iterator(&self, callee: Callee) -> bool {
        let (Callee::Direct(func) | Callee::Virtual(func)) = callee;
        self.program.signatures[large(func.0)].yields
    }

    pub(crate) fn reached(&self, from: Vec<FuncId>) -> BTreeSet<FuncId> {
        let mut seen: BTreeSet<FuncId> = from.iter().copied().collect();
        let mut waiting = from;
        while let Some(at) = waiting.pop() {
            for called in self.known.get(&at).iter().flat_map(|known| &known.calls) {
                if seen.insert(*called) {
                    waiting.push(*called);
                }
            }
        }
        seen
    }

    pub(crate) fn reaches(&self, from: FuncId, wanted: FuncId) -> bool {
        let mut seen: BTreeSet<FuncId> = BTreeSet::new();
        let mut waiting = vec![from];
        while let Some(at) = waiting.pop() {
            for called in self.known.get(&at).iter().flat_map(|known| &known.calls) {
                if *called == wanted {
                    return true;
                }
                if seen.insert(*called) {
                    waiting.push(*called);
                }
            }
        }
        false
    }

    pub(crate) fn enders(&self, of: &Type) -> Vec<FuncId> {
        let mut found = Vec::new();
        let mut seen: BTreeSet<ClassId> = BTreeSet::new();
        let mut waiting = vec![of.clone()];
        while let Some(of) = waiting.pop() {
            match &of {
                Type::Tuple(all) | Type::Union(all) => waiting.extend(all.iter().cloned()),
                Type::Raw(inner) => waiting.push((**inner).clone()),
                _ => {
                    let classes = &self.program.classes;
                    let Some(id) = of.class() else { continue };
                    let below =
                        (0..classes.0.len()).map(|at| ClassId(mir::types::syntax::diagnostics::small(at)));
                    for one in below.filter(|one| classes.is_below(*one, id)) {
                        if seen.insert(one) {
                            found.extend(classes[one].ends);
                            waiting.extend(classes[one].fields.iter().map(|field| field.kind.clone()));
                        }
                    }
                }
            }
        }
        found
    }

    pub(crate) fn changes(&self, called: &[FuncId]) -> Globals {
        called
            .iter()
            .filter_map(|id| self.known.get(id))
            .flat_map(|one| one.changes.iter().copied())
            .collect()
    }

    pub(crate) fn given_new(&self, called: &[FuncId]) -> BTreeSet<Slot> {
        let known = called.iter().filter_map(|id| self.known.get(id));
        known.flat_map(|one| one.given.iter().copied()).collect()
    }

    pub(crate) fn all_given(&self) -> BTreeSet<Slot> {
        let runs = self.known.iter().filter(|(id, _)| Some(**id) != self.program.starts);
        runs.flat_map(|(_, one)| one.given.iter().copied()).collect()
    }

    pub(crate) fn may_change(&self, called: &[FuncId]) -> Globals {
        let known = called.iter().filter_map(|id| self.known.get(id));
        known.flat_map(|one| one.changes.iter().chain(&one.late).copied()).collect()
    }

    pub(crate) fn late(&self, called: &[FuncId]) -> Globals {
        let known = called.iter().filter_map(|id| self.known.get(id));
        known.flat_map(|one| one.late.iter().copied()).collect()
    }

    pub(crate) fn has_bodies(&self, called: &[FuncId]) -> bool {
        called.iter().all(|id| self.known.contains_key(id))
    }

    pub(crate) fn all_changes(&self) -> Globals {
        let runs = self.known.iter().filter(|(id, _)| Some(**id) != self.program.starts);
        runs.flat_map(|(_, one)| one.changes.iter().copied()).collect()
    }

    pub(crate) fn touches(&self, called: &[FuncId]) -> Globals {
        let known = called.iter().filter_map(|id| self.known.get(id));
        known.flat_map(|one| one.changes.iter().chain(&one.reads).copied()).collect()
    }

    pub(crate) fn lends(&self, called: &[FuncId]) -> Globals {
        called.iter().filter_map(|id| self.known.get(id)).flat_map(|one| one.lends.iter().copied()).collect()
    }
}

fn global(body: &Body, place: &Place) -> Option<usize> {
    let mut from = body.origin(place);
    for _ in 0..body.locals.len() {
        let Root::Local(local) = from.root else { break };
        if body.hold(local) != Hold::Ref || from.path.first() != Some(&Inside::Deref) {
            return None;
        }
        from = body.lent_from(local)?;
    }
    match from.root {
        Root::Global(at) => Some(at),
        Root::Local(_) => None,
    }
}

fn lent(body: &Body, operand: &Operand) -> Option<usize> {
    match operand {
        Operand::Refer(place, _) => global(body, place),
        _ => None,
    }
}
