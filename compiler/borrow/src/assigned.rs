use std::collections::BTreeSet;

use mir::types::syntax::diagnostics::{Code, Diagnostic, Fix, Span, large};
use mir::types::{Hold, LocalId, Mode, Program};
use mir::{Assigned, Body, Effect, End, HELD, Inside, MOVED, Paths, Place, Root, StepKind, after, assigned};

struct Use {
    local: LocalId,
    span: Span,
    state: u8,
}

struct Moves<'a> {
    body: &'a Body,
    program: &'a Program,
    uses: Vec<Use>,
    found: Vec<Diagnostic>,
}

pub(crate) fn check(body: &Body, program: &Program) -> Vec<Diagnostic> {
    let known = assigned(body, &program.classes, &program.values);
    let mut moves = Moves { body, program, uses: Vec::new(), found: Vec::new() };
    for (at, start) in known.starts.iter().enumerate() {
        if at == 0 || start.iter().any(|state| *state != 0) {
            moves.block(at, &known);
        }
    }
    moves.told()
}

impl Moves<'_> {
    fn block(&mut self, at: usize, known: &Assigned) {
        let block = &self.body.blocks[at];
        let mut now = known.starts[at].clone();
        let paths: &Paths = &known.paths;
        after(paths, block, &mut now, &mut |now, (effect, step)| {
            let span = block.steps.get(step).map_or(block.span, |step| step.span);
            let (Effect::Read(place) | Effect::Move(place)) = effect else {
                return;
            };
            if let (Root::Local(local), Some(state)) = (place.root, paths.state_of(now, place))
                && state != HELD
            {
                self.uses.push(Use { local, span, state });
            }
            if let Effect::Move(place) = effect {
                self.moved(place, span);
            }
        });
    }

    fn moved(&mut self, place: &Place, span: Span) {
        let of = self.body.kind(place, &self.program.classes, &self.program.values);
        if self.program.classes.is_shared(&of) {
            return;
        }
        if self.ends_whole(place) {
            let text = "cannot move out of a field or a list element".to_owned();
            return self.found.push(self.copied(Code::MoveOutOfBorrow, span, text));
        }
        self.moved_through(place, span);
    }

    fn moved_through(&mut self, place: &Place, span: Span) {
        let Root::Local(local) = place.root else {
            let Root::Global(at) = place.root else {
                return;
            };
            let (name, value) =
                (&self.program.signatures[large(self.body.id.0)].name, &self.program.values[at].name);
            let text = format!(
                "`{value}` is a module-level value built once before `{name}` runs and is read-only, so it cannot be moved out"
            );
            return self.found.push(self.copied(Code::ReadonlyGlobal, span, text));
        };
        let held = &self.body.locals[large(local.0)];
        let is_through = place.path.iter().any(|step| matches!(step, Inside::Deref | Inside::Lent));
        if !is_through && held.hold == Hold::Own {
            return;
        }
        let name = &held.name;
        let is_param = self.body.params.get(large(local.0)) == Some(&Mode::Read);
        let is_whole = place.path.iter().all(|step| matches!(step, Inside::Deref | Inside::Lent));
        let error = if is_param && is_whole {
            let text = format!("this keeps `{name}`, which the caller only lends");
            let help = Fix::help("declare it `own[...]`, so the caller hands it over");
            Diagnostic::new(Code::ReadonlyParameter, span, text).with(help)
        } else if is_whole && !name.is_empty() {
            let text = format!("cannot move out of `{name}`; it borrows a field or a list element");
            self.copied(Code::MoveOutOfBorrow, span, text)
        } else {
            self.copied(
                Code::MoveOutOfBorrow,
                span,
                "cannot move out of a field or a list element".to_owned(),
            )
        };
        self.found.push(error);
    }

    fn ends_whole(&self, place: &Place) -> bool {
        if matches!(place.root, Root::Local(local) if self.body.locals[large(local.0)].name.is_empty()) {
            return false;
        }
        (0..place.path.len()).any(|long| {
            let part = Place { root: place.root, path: place.path[..long].to_vec() };
            let of = self.body.kind(&part, &self.program.classes, &self.program.values);
            let is_part = !matches!(place.path[long], Inside::Deref | Inside::Lent | Inside::Open(_));
            let ends = of.class().and_then(|class| self.program.classes[class].ends);
            is_part && ends.is_some_and(|ends| self.program.signatures[large(ends.0)].span.file == 0)
        })
    }

    fn is_deleted(&self, local: LocalId) -> bool {
        let is_it = |place: &Place| place.whole_local() == Some(local);
        self.body.blocks.iter().filter(|block| !matches!(block.end, End::Return | End::Resume)).any(|block| {
            let next = block.steps.iter().skip(1).map(Some).chain([None]);
            block.steps.iter().zip(next).any(|(step, next)| {
                let is_set =
                    next.is_some_and(|next| matches!(&next.kind, StepKind::Set(into, _) if is_it(into)));
                matches!(&step.kind, StepKind::Drop(place) if is_it(place)) && !is_set
            })
        })
    }

    fn caught_as(&self, name: &str) -> Option<Span> {
        let steps = self.body.blocks.iter().flat_map(|block| &block.steps);
        let gone = steps.filter(|step| matches!(step.kind, StepKind::Drop(_))).map(|step| step.span);
        let caught: BTreeSet<Span> =
            self.body.locals.iter().filter(|local| *local.name == *name).map(|local| local.span).collect();
        gone.filter(|span| caught.contains(span)).min()
    }

    fn copied(&self, code: Code, span: Span, text: String) -> Diagnostic {
        Diagnostic::new(code, span, text).with(Fix::help("copy it: `copy.deepcopy(...)`"))
    }

    fn told(mut self) -> Vec<Diagnostic> {
        self.uses.sort_by_key(|one| one.span);
        let mut seen = BTreeSet::new();
        for one in std::mem::take(&mut self.uses) {
            let name = &self.body.locals[large(one.local.0)].name;
            let is_guarded = name.is_empty() && one.state & MOVED == 0;
            if is_guarded || !seen.insert(one.local) {
                continue;
            }
            let (code, text) = if one.state & MOVED != 0 {
                (Code::MovedValue, format!("`{name}` is used after it was moved"))
            } else if self.is_deleted(one.local) {
                if let Some(caught) = self.caught_as(name) {
                    let text =
                        format!("`{name}` is used after CPython deleted it on leaving the `except` block");
                    let told = Diagnostic::new(Code::UnboundVariable, one.span, text);
                    self.found.push(told.noted(caught, "deleted here"));
                    continue;
                }
                (Code::UnboundVariable, format!("`{name}` is used after `del` removed it"))
            } else {
                (Code::UnboundVariable, format!("`{name}` is used before it is assigned"))
            };
            self.found.push(Diagnostic::new(code, one.span, text));
        }
        self.found
    }
}
