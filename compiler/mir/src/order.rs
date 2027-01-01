use types::syntax::diagnostics::large;
use types::{HELD, Hold, Mode, Type};

use crate::build::Builder;
use crate::{BlockId, Callee, End, Inside, Operand, Place, Root, Step, StepKind, Value, operands};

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

fn is_around(into: &Place, place: &Place, is_lent: bool) -> bool {
    let is_below = !is_lent || into.path.len() < place.path.len();
    is_below && into.root == place.root && place.path.starts_with(&into.path)
}

impl Builder<'_> {
    fn put_at(&mut self, mark: Mark, step: Step) {
        self.blocks[large(mark.block.0)].steps.insert(mark.steps, step);
    }

    pub(crate) fn mark(&self) -> Mark {
        let block = self.here;
        Mark { block, steps: self.blocks[large(block.0)].steps.len(), blocks: self.blocks.len() }
    }

    pub(crate) fn held_first(&mut self, mut place: Place, mark: Mark) -> Place {
        let of = self.kind(&place);
        let is_global = matches!(place, Place { root: Root::Global(_), ref path } if path.is_empty());
        let is_number = of.is_register() && (is_global || of != Type::Str);
        let last = place.path.iter().rposition(|step| matches!(step, Inside::Field(_)));
        let rest = match last {
            Some(last) if is_number => place.path.split_off(last),
            None if is_number => return place,
            _ => Vec::new(),
        };
        let mut held = self.held_whole(place, mark);
        held.path.extend(rest);
        held
    }

    fn held_whole(&mut self, place: Place, mark: Mark) -> Place {
        if place.whole_local().is_some_and(|local| self.locals[large(local.0)].name.is_empty())
            || !self.may_replace(&place, mark)
        {
            return place;
        }
        let (of, span) = (self.kind(&place), self.blocks[large(mark.block.0)].span);
        let into = self.made(of, Hold::Ref, span);
        self.locals[large(into.0)].name = HELD.into();
        let kept = Place::local(into);
        let value = Value::Use(Operand::Refer(place, Mode::Change));
        self.put_at(mark, Step { kind: StepKind::Set(kept.clone(), value), span });
        kept.inside(Inside::Deref)
    }

    fn may_give(&self, callee: Callee, place: &Place) -> bool {
        let (Callee::Direct(func) | Callee::Virtual(func)) = callee;
        let Some(gives) = &self.program.signatures[large(func.0)].gives else {
            return true;
        };
        let (mut so_far, mut names) = (Place { root: place.root, path: Vec::new() }, Vec::new());
        if let Root::Global(at) = place.root {
            names.push(&self.program.values[at].name);
        }
        for step in &place.path {
            let fields = self.kind(&so_far).class().map_or(&[][..], |class| &self.classes()[class].fields);
            if let Inside::Field(at) = step {
                let Some(field) = fields.get(*at) else { return true };
                names.push(&field.name);
            }
            so_far.path.push(step.clone());
        }
        names.into_iter().any(|name| gives.contains(name))
    }

    fn may_replace(&self, place: &Place, mark: Mark) -> bool {
        let is_global = matches!(place.root, Root::Global(_));
        let is_around = |at: &Place| at.root == place.root && place.path.starts_with(&at.path);
        let is_changed = |of: &Operand| matches!(of, Operand::Refer(at, Mode::Change) if is_around(at));
        let sets = |step: &Step| match &step.kind {
            StepKind::Set(into, value) => is_around(into) || operands(value).into_iter().any(is_changed),
            _ => false,
        };
        let ends = |end: &End| match end {
            End::Call { callee, args, .. } => {
                (is_global || args.iter().any(is_changed)) && self.may_give(*callee, place)
            }
            End::Yield { .. } => is_global,
            _ => false,
        };
        self.any_since(mark, sets, ends)
    }

    fn any_since(&self, mark: Mark, step: impl Fn(&Step) -> bool, end: impl Fn(&End) -> bool) -> bool {
        let first = &self.blocks[large(mark.block.0)];
        let later = &self.blocks[mark.blocks..];
        first.steps[mark.steps..].iter().any(&step)
            || (end(&first.end) && !later.is_empty())
            || later.iter().any(|block| block.steps.iter().any(&step) || end(&block.end))
    }

    pub(crate) fn unchanged(&mut self, operand: Operand, mark: Mark) -> Operand {
        match operand {
            Operand::Refer(place, Mode::Change) => Operand::Refer(self.held_first(place, mark), Mode::Change),
            other => self.read_first(other, mark),
        }
    }

    fn read_first(&mut self, operand: Operand, mark: Mark) -> Operand {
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
            _ => Operand::Refer(kept.inside(Inside::Deref), Mode::Read),
        }
    }

    fn is_changed(&self, place: &Place, is_lent: bool, mark: Mark) -> bool {
        let is_lent = is_lent && !self.classes().is_shared(&self.kind(place));
        let sets =
            |step: &Step| matches!(&step.kind, StepKind::Set(into, _) if is_around(into, place, is_lent));
        let ends = |end: &End| match end {
            End::Call { .. } => self.is_changed_by(end, place, is_lent),
            End::Yield { .. } => matches!(place.root, Root::Global(_)),
            _ => false,
        };
        self.any_since(mark, sets, ends)
    }

    fn is_changed_by(&self, end: &End, place: &Place, is_lent: bool) -> bool {
        let End::Call { callee, args, into, .. } = end else {
            return false;
        };
        let changes =
            |arg: &Operand| matches!(arg, Operand::Refer(at, Mode::Change) if is_around(at, place, is_lent));
        let is_passed = args.iter().any(changes);
        let is_reached = is_passed || matches!(place.root, Root::Global(_));
        into.as_ref().is_some_and(|into| is_around(into, place, is_lent))
            || is_passed && !is_lent
            || is_reached && self.may_give(*callee, place)
    }
}
