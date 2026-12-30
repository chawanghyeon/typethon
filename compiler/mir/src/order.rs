use types::syntax::diagnostics::large;
use types::{Hold, Mode};

use crate::build::Builder;
use crate::{BlockId, End, Operand, Place, Step, StepKind, Value};

#[derive(Clone, Copy)]
pub(crate) struct Mark {
    block: BlockId,
    steps: usize,
    blocks: usize,
}

fn read(operand: &Operand) -> Option<(&Place, bool)> {
    match operand {
        Operand::Peek(place) | Operand::Copy(place) => Some((place, false)),
        Operand::Refer(place, Mode::Read) => Some((place, true)),
        _ => None,
    }
}

impl Builder<'_> {
    fn put_at(&mut self, mark: Mark, step: Step) {
        self.blocks[large(mark.block.0)].steps.insert(mark.steps, step);
    }

    pub(crate) fn mark(&self) -> Mark {
        let block = self.here;
        Mark { block, steps: self.blocks[large(block.0)].steps.len(), blocks: self.blocks.len() }
    }

    pub(crate) fn unchanged(&mut self, operand: Operand, mark: Mark) -> Operand {
        let changed = read(&operand).filter(|(place, is_lent)| self.is_changed(place, *is_lent, mark));
        let Some((place, _)) = changed else {
            return operand;
        };
        let (of, span) = (self.kind(place), self.blocks[large(mark.block.0)].span);
        let is_function = of.class().is_some_and(|class| self.classes()[class].is_function);
        let is_copied = self.classes().is_shared(&of) || of.is_register() || is_function;
        let into = self.made(of.clone(), if is_copied { Hold::Own } else { Hold::Ref }, span);
        let from = place.clone();
        let value = if is_copied { Operand::Copy(from) } else { Operand::Refer(from, Mode::Read) };
        let kept = Place::local(into);
        let set = Step { kind: StepKind::Set(kept.clone(), Value::Use(value)), span };
        self.put_at(mark, set);
        if is_copied && self.classes().needs_drop(&of) {
            self.put_at(mark, Step { kind: StepKind::Drop(kept.clone()), span });
            self.temps.push(into);
            self.ended_here.push(into);
        }
        match operand {
            Operand::Peek(_) => Operand::Peek(kept),
            Operand::Copy(_) => Operand::Move(kept),
            _ if is_copied => Operand::Refer(kept, Mode::Read),
            _ => Operand::Refer(kept.inside(crate::Inside::Deref), Mode::Read),
        }
    }

    fn is_changed(&self, place: &Place, is_lent: bool, mark: Mark) -> bool {
        let is_lent = is_lent && !self.classes().is_shared(&self.kind(place));
        let is_around = |into: &Place| {
            let is_below = !is_lent || into.path.len() < place.path.len();
            is_below && into.root == place.root && place.path.starts_with(&into.path)
        };
        let sets = |step: &Step| matches!(&step.kind, StepKind::Set(into, _) if is_around(into));
        let ends = |end: &End| match end {
            End::Call { args, into, .. } => {
                let changes =
                    |arg: &Operand| matches!(arg, Operand::Refer(at, Mode::Change) if is_around(at));
                into.as_ref().is_some_and(is_around) || args.iter().any(changes)
            }
            _ => false,
        };
        let first = &self.blocks[large(mark.block.0)];
        let later = &self.blocks[mark.blocks..];
        first.steps[mark.steps..].iter().any(sets)
            || ends(&first.end)
            || later.iter().any(|block| block.steps.iter().any(sets) || ends(&block.end))
    }
}
