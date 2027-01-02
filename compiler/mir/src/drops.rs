use std::collections::BTreeMap;

use types::syntax::diagnostics::{large, small};
use types::syntax::{Literal, Name};
use types::{Classes, Hold, Local, LocalId, Type, Value as Global};

use crate::state::{Effect, HELD, after, of_end, of_step};
use crate::{Assigned, Block, BlockId, Body, End, Inside, Operand, Place, Step, StepKind, Value, assigned};

struct Drops<'a> {
    classes: &'a Classes,
    globals: &'a [Global],
    assigned: Assigned,
    flags: BTreeMap<usize, LocalId>,
}

pub fn elaborate(mut body: Body, classes: &Classes, globals: &[Global]) -> Body {
    crate::last::hand_over(&mut body, classes, globals);
    crate::unwinding::share(&mut body, classes, globals);
    let assigned = assigned(&body, classes, globals);
    let mut drops = Drops { classes, globals, assigned, flags: BTreeMap::new() };
    for at in 0..body.blocks.len() {
        let steps = drops.block(&mut body, at);
        body.blocks[at].steps = steps;
    }
    if !drops.flags.is_empty() {
        drops.flagged(&mut body);
    }
    body
}

impl Drops<'_> {
    fn block(&mut self, body: &mut Body, at: usize) -> Vec<Step> {
        let mut now = self.assigned.starts[at].clone();
        let mut found: Vec<Vec<u8>> = Vec::new();
        after(&self.assigned.paths, &body.blocks[at], &mut now, &mut |now, (effect, step)| {
            if let Effect::End(_) = effect {
                found.resize(step, Vec::new());
                found.push(now.to_vec());
            }
        });
        let mut out = Vec::new();
        for (step, state) in std::mem::take(&mut body.blocks[at].steps)
            .into_iter()
            .zip(found.into_iter().chain(std::iter::repeat_with(Vec::new)))
        {
            match &step.kind {
                StepKind::Drop(place) if self.is_plain(body, place) => {}
                StepKind::Drop(place) => {
                    let mut kinds = Vec::new();
                    self.dropped(body, place, &state, &mut kinds);
                    out.extend(kinds.into_iter().map(|kind| Step { kind, span: step.span }));
                }
                _ => out.push(step),
            }
        }
        out
    }

    fn is_plain(&self, body: &Body, place: &Place) -> bool {
        place.whole_local().is_some_and(|local| {
            body.hold(local) != Hold::Own || !self.classes.needs_drop(&body.locals[large(local.0)].kind)
        })
    }

    fn dropped(&mut self, body: &mut Body, place: &Place, now: &[u8], out: &mut Vec<StepKind>) {
        let through = place.path.iter().any(|step| !matches!(step, Inside::Field(_)));
        let Some(at) = self.assigned.paths.nearest(place).filter(|_| !through) else {
            return out.push(StepKind::Drop(place.clone()));
        };
        let paths = &self.assigned.paths;
        let is_exact = paths.exact(place) == Some(at);
        let state = if is_exact { paths.state(now, at) } else { now[at] };
        let kind = body.kind(place, self.classes, self.globals);
        let has_end = kind.class().is_some_and(|id| self.classes[id].ends.is_some());
        let has_parts =
            is_exact && if has_end { self.is_opened(now, at) } else { !paths.all[at].below.is_empty() };
        match state {
            HELD => out.push(StepKind::Drop(place.clone())),
            gone if gone & HELD == 0 => {}
            _ if has_parts => self.parts(body, place, now, out),
            _ => {
                let flag = self.flag(body, at);
                out.push(StepKind::DropIf(place.clone(), flag));
            }
        }
    }

    fn is_opened(&self, now: &[u8], at: usize) -> bool {
        let paths = &self.assigned.paths;
        now[at] & HELD == 0 || paths.all[at].below.iter().any(|part| paths.state(now, *part) & HELD == 0)
    }

    fn parts(&mut self, body: &mut Body, place: &Place, now: &[u8], out: &mut Vec<StepKind>) {
        let count = match body.kind(place, self.classes, self.globals) {
            Type::Tuple(all) => all.len(),
            other => other.class().map_or(0, |id| self.classes[id].fields.len()),
        };
        for field in 0..count {
            let part = place.clone().inside(Inside::Field(field));
            if self.classes.needs_drop(&body.kind(&part, self.classes, self.globals)) {
                self.dropped(body, &part, now, out);
            }
        }
    }

    fn flag(&mut self, body: &mut Body, at: usize) -> LocalId {
        *self.flags.entry(at).or_insert_with(|| {
            let span = body.locals[large(self.assigned.paths.all[at].local.0)].span;
            body.locals.push(Local { name: Name::from(""), kind: Type::Bool, span, hold: Hold::Own });
            LocalId(small(body.locals.len() - 1))
        })
    }

    fn turned(&self, effect: &Effect) -> Vec<StepKind> {
        let Some((place, state)) = effect.changes() else {
            return Vec::new();
        };
        let holds = state == HELD;
        let below = self.assigned.paths.exact(place).map_or(Vec::new(), |at| self.assigned.paths.below(at));
        let flags = below.iter().filter_map(|at| self.flags.get(at));
        flags.map(|flag| turn(*flag, holds)).collect()
    }

    fn flagged(&self, body: &mut Body) {
        let count = body.blocks.len();
        let mut edges = Vec::new();
        for block in &mut body.blocks {
            let mut out = Vec::new();
            for step in std::mem::take(&mut block.steps) {
                let mut turns = Vec::new();
                of_step(&step.kind, &mut |effect| turns.extend(self.turned(&effect)));
                let span = step.span;
                out.push(step);
                out.extend(turns.into_iter().map(|kind| Step { kind, span }));
            }
            of_end(&block.end, &mut |effect| {
                out.extend(self.turned(&effect).into_iter().map(|kind| Step { kind, span: block.span }));
            });
            if let End::Call { into: Some(into), next, .. } = &mut block.end {
                let kinds = self.turned(&Effect::Fill(into));
                if !kinds.is_empty() {
                    let steps = kinds.into_iter().map(|kind| Step { kind, span: block.span }).collect();
                    let after = std::mem::replace(next, BlockId(small(count + edges.len())));
                    edges.push(Block { steps, end: End::Goto(after), span: block.span });
                }
            }
            block.steps = out;
        }
        body.blocks.extend(edges);
        let first = &mut body.blocks[0];
        let given = |at: usize| large(self.assigned.paths.all[at].local.0) < body.params.len();
        let kinds = self.flags.iter().map(|(at, flag)| turn(*flag, given(*at)));
        first.steps.splice(0..0, kinds.map(|kind| Step { kind, span: first.span }).collect::<Vec<_>>());
    }
}

fn turn(flag: LocalId, holds: bool) -> StepKind {
    StepKind::Set(Place::local(flag), Value::Use(Operand::Constant(Literal::Bool(holds))))
}
