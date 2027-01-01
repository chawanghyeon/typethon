use std::collections::BTreeSet;

use types::syntax::diagnostics::{large, small};
use types::{Classes, Hold, LocalId, Mode, Type, Value as Global};

use crate::state::{Effect, of_end, of_step, operands};
use crate::{Block, Body, End, Operand, Place, Root, StepKind};

type Locals = BTreeSet<LocalId>;

struct Last<'a> {
    classes: &'a Classes,
    globals: &'a [Global],
    owned: Locals,
}

pub(crate) fn hand_over(body: &mut Body, classes: &Classes, globals: &[Global]) {
    let owned = (0..body.locals.len()).filter(|at| is_counted(body, classes, *at));
    let mut last = Last { classes, globals, owned: owned.map(|at| LocalId(small(at))).collect() };
    last.keep_unseen(body);
    if last.owned.is_empty() {
        return;
    }
    let starts = last.starts(body);
    for at in 0..body.blocks.len() {
        let mut now = last.after(body, at, &starts);
        let block = &mut body.blocks[at];
        last.moved(operands_of_end(&mut block.end), &now);
        of_end(&block.end, &mut |effect| last.used(&effect, &mut now));
        for step in block.steps.iter_mut().rev() {
            of_step(&step.kind, &mut |effect| filled(&effect, &mut now));
            last.moved(operands_of_step(&mut step.kind), &now);
            of_step(&step.kind, &mut |effect| last.used(&effect, &mut now));
        }
    }
}

fn is_counted(body: &Body, classes: &Classes, at: usize) -> bool {
    let local = &body.locals[at];
    let is_kept = body.params.get(at).is_none_or(|mode| *mode == Mode::Keep);
    is_kept
        && local.hold == Hold::Own
        && classes.needs_drop(&local.kind)
        && classes.is_shared(&local.kind)
        && !classes.borrows(&local.kind)
}

fn root(place: &Place) -> Option<LocalId> {
    match place.root {
        Root::Local(local) => Some(local),
        Root::Global(_) => None,
    }
}

fn place_of(operand: &Operand) -> Option<&Place> {
    match operand {
        Operand::Constant(_) => None,
        Operand::Copy(place) | Operand::Move(place) | Operand::Peek(place) | Operand::Refer(place, _) => {
            Some(place)
        }
    }
}

fn operands_of_step(kind: &mut StepKind) -> Vec<&mut Operand> {
    match kind {
        StepKind::Set(_, value) => value.operands_mut(),
        _ => Vec::new(),
    }
}

fn operands_of_end(end: &mut End) -> Vec<&mut Operand> {
    match end {
        End::Call { args, .. } => args.iter_mut().collect(),
        End::Yield { value: Some(value), .. } => vec![value],
        _ => Vec::new(),
    }
}

fn filled(effect: &Effect, now: &mut Locals) {
    if let Effect::Fill(place) = effect
        && let Some(local) = place.whole_local()
    {
        now.remove(&local);
    }
}

impl Last<'_> {
    fn is_plain(&self, kind: &Type) -> bool {
        let is_address =
            |one: &Type| matches!(one, Type::Raw(_) | Type::To(_) | Type::Lent(_) | Type::Func(_));
        !self.classes.borrows(kind) && !self.classes.reaches(vec![kind.clone()], is_address)
    }

    fn lose(&mut self, place: &Place) {
        if let Some(local) = root(place) {
            self.owned.remove(&local);
        }
    }

    fn keep_unseen(&mut self, body: &Body) {
        for block in &body.blocks {
            for step in &block.steps {
                if let StepKind::Set(into, value) = &step.kind {
                    let holds = self.holds_none(body, into);
                    operands(value).into_iter().for_each(|of| self.look(body, of, holds));
                }
            }
            if let End::Call { args, into, .. } = &block.end {
                let holds = into.as_ref().is_none_or(|into| self.holds_none(body, into));
                args.iter().for_each(|of| self.look(body, of, holds));
            }
        }
    }

    fn holds_none(&self, body: &Body, into: &Place) -> bool {
        let is_owner = root(into).is_none_or(|local| body.hold(local) == Hold::Own);
        is_owner && self.is_plain(&body.kind(into, self.classes, self.globals))
    }

    fn look(&mut self, body: &Body, operand: &Operand, holds_none: bool) {
        let Some(place) = place_of(operand) else {
            return;
        };
        let is_whole =
            place.whole_local().is_some() && matches!(operand, Operand::Copy(_) | Operand::Move(_));
        if is_whole || holds_none && self.is_plain(&body.kind(place, self.classes, self.globals)) {
            return;
        }
        self.lose(place);
    }

    fn used(&self, effect: &Effect, now: &mut Locals) {
        let (place, counts) = match effect {
            Effect::Read(place) | Effect::Move(place) => (place, true),
            Effect::Fill(place) => (place, !place.path.is_empty()),
            Effect::End(_) => return,
        };
        if let Some(local) = root(place).filter(|local| counts && self.owned.contains(local)) {
            now.insert(local);
        }
    }

    fn after(&self, body: &Body, at: usize, starts: &[Locals]) -> Locals {
        let block = &body.blocks[at];
        let mut now: Locals = block.next().iter().flat_map(|next| &starts[large(next.0)]).copied().collect();
        if let End::Return = block.end {
            now.extend(body.answer);
        }
        now
    }

    fn before(&self, block: &Block, mut now: Locals) -> Locals {
        of_end(&block.end, &mut |effect| self.used(&effect, &mut now));
        for step in block.steps.iter().rev() {
            of_step(&step.kind, &mut |effect| filled(&effect, &mut now));
            of_step(&step.kind, &mut |effect| self.used(&effect, &mut now));
        }
        now
    }

    fn starts(&self, body: &Body) -> Vec<Locals> {
        let mut starts = vec![Locals::new(); body.blocks.len()];
        let mut changed = true;
        while changed {
            changed = false;
            for at in (0..body.blocks.len()).rev() {
                let start = self.before(&body.blocks[at], self.after(body, at, &starts));
                if start.len() > starts[at].len() {
                    starts[at] = start;
                    changed = true;
                }
            }
        }
        starts
    }

    fn moved(&self, mut operands: Vec<&mut Operand>, now: &Locals) {
        let roots: Vec<_> = operands.iter().map(|of| place_of(of).and_then(root)).collect();
        for of in &mut operands {
            if let Operand::Copy(place) = &**of
                && let Some(local) = place.whole_local()
                && self.owned.contains(&local)
                && !now.contains(&local)
                && roots.iter().filter(|root| **root == Some(local)).count() == 1
            {
                **of = Operand::Move(place.clone());
            }
        }
    }
}
