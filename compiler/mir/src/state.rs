use std::collections::BTreeSet;

use types::syntax::diagnostics::{large, small};
use types::{Classes, Hold, LocalId, Type, Value as Global};

use crate::{Block, BlockId, Body, End, Inside, Operand, Place, Root, StepKind, Turns, Value};

pub const HELD: u8 = 1;
pub const GONE: u8 = 2;
pub const MOVED: u8 = 4;

pub(crate) type See<'a, 'f> = &'f mut dyn FnMut(&[u8], (&Effect<'a>, usize));

pub enum Effect<'a> {
    Read(&'a Place),
    Move(&'a Place),
    Fill(&'a Place),
    End(&'a Place),
}

pub(crate) type Visit<'a, 'f> = &'f mut dyn FnMut(Effect<'a>);

fn operand<'a>(of: &'a Operand, visit: Visit<'a, '_>) {
    match of {
        Operand::Constant(_) => {}
        Operand::Move(place) => visit(Effect::Move(place)),
        Operand::Copy(place) | Operand::Peek(place) | Operand::Refer(place, _) => visit(Effect::Read(place)),
    }
}

pub fn operands(value: &Value) -> Vec<&Operand> {
    match value {
        Value::Use(of)
        | Value::Unary(_, of)
        | Value::Convert(of)
        | Value::Wrap(_, of)
        | Value::Widen(_, of)
        | Value::Box(_, of) => vec![of],
        Value::Binary(_, left, right) | Value::Compare(_, left, right) => vec![left, right],
        Value::Make(parts) => parts.iter().collect(),
        Value::Is(..) | Value::IsClass(..) | Value::Raised(_) | Value::Take => Vec::new(),
    }
}

pub fn of_step<'a>(kind: &'a StepKind, visit: Visit<'a, '_>) {
    match kind {
        StepKind::Set(into, value) => {
            operands(value).into_iter().for_each(|of| operand(of, visit));
            if let Value::Is(place, _) | Value::IsClass(place, _) = value {
                visit(Effect::Read(place));
            }
            if into.path.first() == Some(&Inside::Deref) {
                visit(Effect::Read(into));
            }
            visit(Effect::Fill(into));
        }
        StepKind::Checked { left, right, .. } => {
            operand(left, visit);
            operand(right, visit);
        }
        StepKind::Drop(place) | StepKind::DropIf(place, _) => visit(Effect::End(place)),
    }
}

pub fn of_end<'a>(end: &'a End, visit: Visit<'a, '_>) {
    match end {
        End::Call { args, .. } => args.iter().for_each(|arg| operand(arg, visit)),
        End::Branch(test, ..) => operand(test, visit),
        End::Yield { value: Some(value), .. } => operand(value, visit),
        End::Raise(error, _) => operand(error, visit),
        _ => {}
    }
}

impl Effect<'_> {
    pub(crate) fn changes(&self) -> Option<(&Place, u8)> {
        let (place, state) = match self {
            Self::Move(place) => (place, MOVED),
            Self::End(place) => (place, GONE),
            Self::Fill(place) => (place, HELD),
            Self::Read(_) => return None,
        };
        let is_plain = |step: &Inside| match step {
            Inside::Field(_) => true,
            Inside::Member(_) => state == MOVED,
            _ => false,
        };
        place.path.iter().all(is_plain).then_some((*place, state))
    }
}

pub struct Path {
    pub local: LocalId,
    pub fields: Vec<usize>,
    pub below: Vec<usize>,
    pub count: usize,
}

pub struct Paths {
    pub all: Vec<Path>,
    whole: Vec<Option<usize>>,
}

fn fields_of(place: &Place) -> impl Iterator<Item = usize> {
    place.path.iter().map_while(|step| match step {
        Inside::Field(at) => Some(*at),
        _ => None,
    })
}

fn count(of: &Type, classes: &Classes) -> usize {
    match of {
        Type::Tuple(all) => all.len(),
        _ => of.class().map_or(usize::MAX, |id| classes[id].fields.len()),
    }
}

impl Paths {
    fn find(body: &Body, classes: &Classes, globals: &[Global]) -> Self {
        let mut paths = Self { all: Vec::new(), whole: vec![None; body.locals.len()] };
        for (at, local) in body.locals.iter().enumerate() {
            if !local.name.is_empty() || classes.needs_drop(&local.kind) {
                let of = if local.hold == Hold::Own { count(&local.kind, classes) } else { usize::MAX };
                paths.add(LocalId(small(at)), Vec::new(), of);
            }
        }
        let mut parts: BTreeSet<(LocalId, Vec<usize>)> = BTreeSet::new();
        for block in &body.blocks {
            let mut keep = |effect: Effect| {
                if let Effect::Move(place) | Effect::Fill(place) = effect
                    && let Root::Local(local) = place.root
                {
                    let fields: Vec<usize> = fields_of(place).collect();
                    parts.extend((1..=fields.len()).map(|long| (local, fields[..long].to_vec())));
                }
            };
            block.steps.iter().for_each(|step| of_step(&step.kind, &mut keep));
            of_end(&block.end, &mut keep);
        }
        let mut parts: Vec<_> = parts.into_iter().collect();
        parts.sort();
        for (local, fields) in parts {
            let place = Place {
                root: Root::Local(local),
                path: fields.iter().map(|at| Inside::Field(*at)).collect(),
            };
            let of = count(&body.kind(&place, classes, globals), classes);
            paths.add(local, fields, of);
        }
        paths
    }

    fn add(&mut self, local: LocalId, fields: Vec<usize>, count: usize) {
        let at = self.all.len();
        if let Some((_, above)) = fields.split_last() {
            let whole = self.whole(local);
            let parent =
                whole.and_then(|whole| above.iter().try_fold(whole, |at, step| self.part(at, *step)));
            let Some(parent) = parent else {
                return;
            };
            self.all[parent].below.push(at);
        } else {
            self.whole[large(local.0)] = Some(at);
        }
        self.all.push(Path { local, fields, below: Vec::new(), count });
    }

    fn whole(&self, local: LocalId) -> Option<usize> {
        self.whole.get(large(local.0)).copied().flatten()
    }

    fn part(&self, at: usize, field: usize) -> Option<usize> {
        self.all[at].below.iter().copied().find(|below| self.all[*below].fields.last() == Some(&field))
    }

    pub fn exact(&self, place: &Place) -> Option<usize> {
        let Root::Local(local) = place.root else {
            return None;
        };
        fields_of(place).try_fold(self.whole(local)?, |at, field| self.part(at, field))
    }

    pub(crate) fn nearest(&self, place: &Place) -> Option<usize> {
        let Root::Local(local) = place.root else {
            return None;
        };
        let whole = self.whole(local)?;
        let deeper = |at: &mut usize, field: usize| {
            *at = self.part(*at, field)?;
            Some(*at)
        };
        Some(fields_of(place).scan(whole, deeper).last().unwrap_or(whole))
    }

    pub fn below(&self, at: usize) -> Vec<usize> {
        let mut found = vec![at];
        let mut next = 0;
        while let Some(at) = found.get(next).copied() {
            found.extend(&self.all[at].below);
            next += 1;
        }
        found
    }

    pub fn state(&self, now: &[u8], at: usize) -> u8 {
        let path = &self.all[at];
        let own = if path.count > 0 && path.below.len() == path.count { 0 } else { now[at] };
        let state = path.below.iter().fold(own, |state, below| state | self.state(now, *below));
        if state == 0 { HELD } else { state }
    }

    pub fn state_of(&self, now: &[u8], place: &Place) -> Option<u8> {
        if let Some(at) = self.exact(place) {
            return Some(self.state(now, at));
        }
        let state = now[self.nearest(place)?];
        Some(if state == 0 { HELD } else { state })
    }

    fn fill(&self, now: &mut [u8], at: usize, state: u8) {
        now[at] = state;
        self.all[at].below.iter().for_each(|below| self.fill(now, *below, state));
    }

    fn apply(&self, now: &mut [u8], effect: &Effect) {
        let Some((place, state)) = effect.changes() else {
            return;
        };
        if let Some(at) = self.exact(place) {
            self.fill(now, at, state);
        }
    }
}

pub struct Assigned {
    pub paths: Paths,
    pub starts: Vec<Vec<u8>>,
}

pub fn assigned(body: &Body, classes: &Classes, globals: &[Global]) -> Assigned {
    let paths = Paths::find(body, classes, globals);
    let mut starts = vec![vec![0; paths.all.len()]; body.blocks.len()];
    let given = |path: &Path| large(path.local.0) < body.params.len();
    if let Some(first) = starts.first_mut() {
        *first = paths.all.iter().map(|path| if given(path) { HELD } else { GONE }).collect();
    }
    let mut waiting = Turns::start(body);
    let mut reached: BTreeSet<BlockId> = BTreeSet::from([BlockId(0)]);
    while let Some(at) = waiting.first() {
        let block = &body.blocks[large(at.0)];
        let mut now = starts[large(at.0)].clone();
        after(&paths, block, &mut now, &mut |_, _| {});
        for next in block.next() {
            let now = filled(&paths, block, next, &now);
            if joined(&mut starts[large(next.0)], &now) || reached.insert(next) {
                waiting.push(next);
            }
        }
    }
    Assigned { paths, starts }
}

fn filled(paths: &Paths, block: &Block, next: BlockId, now: &[u8]) -> Vec<u8> {
    let mut now = now.to_vec();
    if let End::Call { into: Some(into), next: goes, .. } = &block.end
        && *goes == next
    {
        paths.apply(&mut now, &Effect::Fill(into));
    }
    now
}

fn joined(start: &mut [u8], now: &[u8]) -> bool {
    let mut grew = false;
    for (known, new) in start.iter_mut().zip(now) {
        grew |= *known | new != *known;
        *known |= new;
    }
    grew
}

pub fn after<'a>(paths: &Paths, block: &'a Block, now: &mut [u8], see: See<'a, '_>) {
    for (at, step) in block.steps.iter().enumerate() {
        of_step(&step.kind, &mut |effect| {
            see(now, (&effect, at));
            paths.apply(now, &effect);
        });
    }
    of_end(&block.end, &mut |effect| {
        see(now, (&effect, block.steps.len()));
        paths.apply(now, &effect);
    });
}
