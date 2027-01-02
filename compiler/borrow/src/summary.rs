use std::cell::RefCell;
use std::collections::{BTreeMap, BTreeSet};

use mir::types::syntax::diagnostics::{large, small};
use mir::types::{ClassId, Classes, FuncId, Mode, Program, Type, natives};
use mir::{
    Assigned, BlockId, Body, Callee, Effect, End, Operand, Place, Root, Value, assigned, of_end, of_step,
    operands,
};

use crate::assigned::ends;
use crate::replaced::{Handed, Slot, handed, slots};
use crate::traced::{Given, Traced};

const CLOSING: &str = "GeneratorExit";

const LEAVES: [&str; 3] = ["py_", "write_", "flush_output"];
const STAYS: [&str; 2] = ["py_share", "py_end"];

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
    through: BTreeSet<FuncId>,
    given: BTreeSet<Slot>,
    handed: Vec<Handed>,
}

impl Summary {
    fn size(&self) -> usize {
        let globals = [&self.changes, &self.late, &self.lends, &self.reads];
        let count: usize = globals.iter().map(|all| all.len()).sum();
        count + self.given.len() + usize::from(self.closes)
    }
}

pub(crate) struct Summaries<'a> {
    program: &'a Program,
    known: BTreeMap<FuncId, Summary>,
    flows: BTreeMap<FuncId, Assigned>,
    generators: Vec<(FuncId, Type)>,
    enders: RefCell<BTreeMap<ClassId, Vec<FuncId>>>,
    same: BTreeMap<FuncId, Vec<FuncId>>,
}

fn held(of: &Type, into: &mut Vec<ClassId>) {
    match of {
        Type::Tuple(all) | Type::Union(all) => all.iter().for_each(|one| held(one, into)),
        Type::Raw(inner) => held(inner, into),
        _ => into.extend(of.class()),
    }
}

fn same_slot(classes: &Classes) -> BTreeMap<FuncId, Vec<FuncId>> {
    let long = classes.0.iter().map(|class| class.slots.len()).max().unwrap_or(0);
    let mut found: BTreeMap<FuncId, Vec<FuncId>> = BTreeMap::new();
    for slot in 0..long {
        let same = classes.0.iter().filter_map(|class| *class.slots.get(slot)?);
        let mut seen = BTreeSet::new();
        let same: Vec<FuncId> = same.filter(|func| seen.insert(*func)).collect();
        for func in &same {
            found.entry(*func).or_insert_with(|| same.clone());
        }
    }
    found
}

impl<'a> Summaries<'a> {
    pub(crate) fn new(bodies: &[Body], program: &'a Program) -> Self {
        let gives = |body: &Body| body.gives.clone().map(|gives| (body.id, gives));
        let generators = bodies.iter().filter_map(gives).collect();
        let flow = |body: &Body| (body.id, assigned(body, &program.classes, &program.values));
        let flows = bodies.iter().map(flow).collect();
        let (known, enders) = (BTreeMap::new(), RefCell::default());
        let same = same_slot(&program.classes);
        let mut made = Self { program, known, flows, generators, enders, same };
        let with_body: BTreeSet<FuncId> = bodies.iter().map(|body| body.id).collect();
        for body in bodies {
            let mut summary = made.of_body(body);
            summary.given = slots(body, program, &|id| with_body.contains(&id));
            summary.handed = handed(body, program);
            made.known.insert(body.id, summary);
        }
        made.enter_again();
        made.close();
        made
    }

    pub(crate) fn flow(&self, body: &Body) -> &Assigned {
        &self.flows[&body.id]
    }

    fn enter_again(&mut self) {
        let known = &self.program.offered;
        let offered: BTreeSet<FuncId> = known.functions.iter().chain(&known.given).copied().collect();
        if !self.program.offered.to_python {
            return;
        }
        for (at, signature) in self.program.signatures.iter().enumerate() {
            let id = FuncId(small(at));
            let leaves = LEAVES.iter().any(|front| signature.name.starts_with(front))
                && !STAYS.contains(&&*signature.name);
            if leaves && !signature.span.in_program() && !self.known.contains_key(&id) {
                self.known.insert(id, Summary { calls: offered.clone(), ..Summary::default() });
            }
        }
    }

    fn order(&self) -> Vec<FuncId> {
        let (mut found, mut seen) = (Vec::new(), BTreeSet::new());
        for start in self.known.keys() {
            let mut waiting = vec![(*start, false)];
            while let Some((at, is_left)) = waiting.pop() {
                if is_left {
                    found.push(at);
                } else if seen.insert(at) {
                    waiting.push((at, true));
                    let calls = self.known.get(&at).into_iter().flat_map(|one| &one.calls);
                    waiting.extend(calls.filter(|id| self.known.contains_key(id)).map(|id| (*id, false)));
                }
            }
        }
        found
    }

    fn close(&mut self) {
        let order = self.order();
        let mut callers: BTreeMap<FuncId, Vec<usize>> = BTreeMap::new();
        for (at, id) in order.iter().enumerate() {
            let own = &self.known[id];
            for other in [&own.calls, &own.through, &own.resumes, &own.ends].into_iter().flatten() {
                callers.entry(*other).or_default().push(at);
            }
            for (callee, ..) in &own.handed {
                self.called(*callee).into_iter().for_each(|id| callers.entry(id).or_default().push(at));
            }
        }
        let mut waiting: BTreeSet<usize> = (0..order.len()).collect();
        while let Some(at) = waiting.pop_first() {
            let id = order[at];
            let Some(mut own) = self.known.remove(&id) else { continue };
            let before = own.size();
            self.gather(&mut own);
            if own.size() > before {
                waiting.extend(callers.get(&id).into_iter().flatten());
            }
            self.known.insert(id, own);
        }
    }

    fn gather(&self, own: &mut Summary) {
        for id in &own.calls {
            let Some(called) = self.known.get(id) else { continue };
            own.closes |= called.closes;
            own.changes.extend(&called.changes);
            own.late.extend(&called.late);
            if self.hands_out(*id) {
                own.lends.extend(&called.lends);
            }
            own.reads.extend(&called.reads);
            let is_start = Some(*id) == self.program.starts;
            let is_wide = |slot: &&Slot| !is_start && !matches!(slot, Slot::Param(_));
            own.given.extend(called.given.iter().filter(is_wide));
        }
        let lent = own.through.iter().filter_map(|id| self.known.get(id));
        own.changes.extend(lent.flat_map(|one| &one.lends));
        let is_given = |(callee, at, _): &&Handed| {
            let known = self.called(*callee).into_iter().filter_map(|id| self.known.get(&id));
            known.into_iter().any(|one| one.given.contains(&Slot::Param(*at)))
        };
        own.given.extend(own.handed.iter().filter(is_given).map(|(.., slot)| *slot));
        let resumed = own.resumes.iter().filter_map(|id| self.known.get(id));
        let ended = own.ends.iter().filter_map(|id| self.known.get(id)).filter(|one| one.closes);
        own.late.extend(resumed.chain(ended).flat_map(|one| one.changes.iter().chain(&one.late)));
    }

    fn hands_out(&self, id: FuncId) -> bool {
        let signature = &self.program.signatures[large(id.0)];
        signature.yields || signature.lends || self.program.classes.borrows(&signature.result)
    }

    fn of_body(&self, body: &Body) -> Summary {
        let mut found = Summary::default();
        let given = Given::new(body);
        let mut traced = Traced::new(body, &given, self.program);
        let mut lent = Traced::new(body, &given, self.program);
        let mut runs = false;
        for block in &body.blocks {
            if let End::Yield { unwind, .. } = &block.end
                && let End::Call { unwind, .. } = &body.blocks[large(unwind.0)].end
            {
                found.closes |= self.runs_on_close(body, *unwind);
            }
            let mut see = |effect: Effect| match effect {
                Effect::Fill(place) => traced.follow(place),
                Effect::End(place) => {
                    runs = runs || !self.ended_by(body, place).is_empty();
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
                    operands(value).into_iter().for_each(|of| lent.lent(of));
                }
            }
            if let End::Call { callee, args, .. } = &block.end {
                found.calls.extend(self.called(*callee));
                found.calls.extend(self.emptied(*callee));
                found.resumes.extend(self.resumed(*callee, &[natives::STEP, natives::THROW]));
                found.ends.extend(self.resumed(*callee, &[natives::END]));
                args.iter().for_each(|arg| lent.lent(arg));
                let is_changed = |arg: &&Operand| matches!(arg, Operand::Refer(_, Mode::Change));
                args.iter().filter(is_changed).for_each(|arg| traced.lent(arg));
            }
        }
        if runs {
            ends(body, self.flow(body), &mut |_, place| found.calls.extend(self.ended_by(body, place)));
        }
        let (changes, through) = traced.found();
        found.changes = changes;
        found.through = through.into_iter().flat_map(|func| self.called(Callee::Virtual(func))).collect();
        found.lends = lent.found().0;
        found
    }

    fn ended_by(&self, body: &Body, place: &Place) -> Vec<FuncId> {
        self.enders(&body.kind(place, &self.program.classes, &self.program.values))
    }

    fn runs_on_close(&self, body: &Body, unwind: BlockId) -> bool {
        let classes = &self.program.classes;
        let closing = classes.0.iter().position(|class| &*class.name == CLOSING);
        let is_caught = |caught: &[ClassId]| {
            closing.is_none_or(|at| caught.iter().any(|one| classes.is_below(ClassId(small(at)), *one)))
        };
        let mut at = unwind;
        loop {
            let block = &body.blocks[large(at.0)];
            let tested = match &block.steps[..] {
                [ends @ .., mir::Step { kind: mir::StepKind::Set(_, Value::Raised(caught)), .. }] => {
                    ends.iter().all(|step| matches!(step.kind, mir::StepKind::Drop(_))) && !is_caught(caught)
                }
                _ => false,
            };
            match block.end {
                End::Resume => return false,
                End::Branch(_, _, other) if tested => at = other,
                _ => return true,
            }
        }
    }

    pub(crate) fn resumed(&self, callee: Callee, names: &[&str]) -> Vec<FuncId> {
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

    fn emptied(&self, callee: Callee) -> Vec<FuncId> {
        let (Callee::Direct(func) | Callee::Virtual(func)) = callee;
        let signature = &self.program.signatures[large(func.0)];
        let given = signature.params.first().filter(|_| &*signature.name == natives::DROP);
        given.map_or_else(Vec::new, |param| self.enders(&param.kind))
    }

    pub(crate) fn closes(&self, called: &[FuncId]) -> bool {
        called.iter().filter_map(|id| self.known.get(id)).any(|summary| summary.closes)
    }

    pub(crate) fn called(&self, callee: Callee) -> Vec<FuncId> {
        match callee {
            Callee::Direct(func) => vec![func],
            Callee::Virtual(func) => self.same.get(&func).cloned().unwrap_or_else(|| vec![func]),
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
        match of {
            Type::Tuple(all) | Type::Union(all) => all.iter().flat_map(|one| self.enders(one)).collect(),
            Type::Raw(inner) => self.enders(inner),
            _ => of.class().map_or_else(Vec::new, |class| {
                let known = self.enders.borrow().get(&class).cloned();
                known.unwrap_or_else(|| {
                    let found = self.class_enders(class);
                    self.enders.borrow_mut().insert(class, found.clone());
                    found
                })
            }),
        }
    }

    fn class_enders(&self, class: ClassId) -> Vec<FuncId> {
        let classes = &self.program.classes;
        let (mut found, mut seen) = (Vec::new(), BTreeSet::new());
        let mut waiting = vec![class];
        while let Some(id) = waiting.pop() {
            let below = (0..classes.0.len()).map(|at| ClassId(small(at)));
            for one in below.filter(|one| classes.is_below(*one, id)) {
                if seen.insert(one) {
                    found.extend(classes[one].ends);
                    classes[one].fields.iter().for_each(|field| held(&field.kind, &mut waiting));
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
