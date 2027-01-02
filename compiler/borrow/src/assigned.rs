use std::collections::BTreeSet;

use mir::types::syntax::diagnostics::{Code, Diagnostic, Fix, Sources, Span, large, small};
use mir::types::{Hold, LocalId, Mode, Program};
use mir::{
    Assigned, Body, Effect, End, HELD, Inside, MOVED, Paths, Place, Root, StepKind, after, assigned, of_end,
    of_step,
};

type Point = (usize, usize);

struct Use {
    local: LocalId,
    span: Span,
    state: u8,
    at: Point,
    unset: Option<usize>,
}

struct Moved {
    place: Place,
    span: Span,
    at: Point,
}

struct Moves<'a> {
    body: &'a Body,
    program: &'a Program,
    sources: &'a Sources,
    moves: Vec<Moved>,
    uses: Vec<Use>,
    found: Vec<Diagnostic>,
}

pub(crate) fn check(body: &Body, program: &Program, sources: &Sources) -> Vec<Diagnostic> {
    let known = assigned(body, &program.classes, &program.values);
    let mut moves = Moves { body, program, sources, moves: Vec::new(), uses: Vec::new(), found: Vec::new() };
    for at in (0..body.blocks.len()).filter(|at| is_reached(&known, *at)) {
        moves.block(at, &known);
    }
    moves.told()
}

fn is_reached(known: &Assigned, at: usize) -> bool {
    at == 0 || known.starts[at].iter().any(|state| *state != 0)
}

fn parts_held(paths: &Paths, now: &[u8], place: &Place) -> Vec<Place> {
    let is_held = |at: usize| paths.state(now, at) & HELD != 0;
    let whole = paths.exact(place).map(|at| &paths.all[at]);
    let parts =
        whole.filter(|path| path.below.len() == path.count && !path.below.iter().all(|at| is_held(*at)));
    let Some(path) = parts else {
        let is_gone = paths.state_of(now, place).is_some_and(|state| state & HELD == 0);
        return if is_gone { Vec::new() } else { vec![place.clone()] };
    };
    let part = |at: &usize| {
        let fields = paths.all[*at].fields.iter().map(|field| Inside::Field(*field));
        Place { root: place.root, path: fields.collect() }
    };
    path.below.iter().filter(|at| is_held(**at)).map(part).collect()
}

pub(crate) fn ends(body: &Body, program: &Program, see: &mut dyn FnMut(Point, &Place)) {
    let known = assigned(body, &program.classes, &program.values);
    for (at, block) in body.blocks.iter().enumerate().filter(|(at, _)| is_reached(&known, *at)) {
        after(&known.paths, block, &mut known.starts[at].clone(), &mut |now, (effect, step)| {
            if let Effect::End(place) = effect {
                parts_held(&known.paths, now, place).iter().for_each(|part| see((at, step), part));
            }
        });
    }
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
            let span = self.body.read_at(place, span);
            if let (Root::Local(local), Some(state)) = (place.root, paths.state_of(now, place))
                && state != HELD
            {
                let fields = place.whole_local().and_then(|_| self.body.locals[large(local.0)].kind.class());
                let count = fields.map_or(0, |class| self.program.classes[class].fields.len());
                let unset = (0..count).find(|field| {
                    let part = Place { root: place.root, path: vec![Inside::Field(*field)] };
                    paths.state_of(now, &part) != Some(HELD)
                });
                self.uses.push(Use { local, span, state, at: (at, step), unset });
            }
            if let Effect::Move(place) = effect {
                self.moves.push(Moved { place: (*place).clone(), span, at: (at, step) });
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
            return self.found.push(self.copied(Code::MoveOutOfBorrow, (place, span), text));
        }
        self.moved_through(place, span);
    }

    fn moved_global(&mut self, at: usize, (place, span): (&Place, Span)) {
        let value = &self.program.values[at].name;
        let text = format!(
            "`{value}` is a module-level value built once before `main()` runs and is read-only, so it cannot be moved out"
        );
        self.found.push(self.copied(Code::ReadonlyGlobal, (place, span), text));
    }

    fn moved_through(&mut self, place: &Place, span: Span) {
        let local = match place.root {
            Root::Local(local) => local,
            Root::Global(at) => return self.moved_global(at, (place, span)),
        };
        let held = &self.body.locals[large(local.0)];
        let is_through = place.path.iter().any(|step| matches!(step, Inside::Deref | Inside::Lent));
        if !is_through && held.hold == Hold::Own {
            return;
        }
        let name = &held.name;
        let is_iterator = name.starts_with('$');
        let is_whole = place.path.iter().all(|step| matches!(step, Inside::Deref | Inside::Lent));
        let kept = if is_whole { self.kept_param(local, (place, span)) } else { None };
        let text = if is_iterator {
            "an iterator kept in a variable owns the items it gives, and these stay in their container"
                .to_owned()
        } else if !is_whole || name.is_empty() {
            "cannot move out of a field or a list element".to_owned()
        } else if self.is_loop_variable(held.span) {
            format!("cannot move out of loop variable `{name}`")
        } else {
            format!("cannot move out of `{name}`; it borrows a field or a list element")
        };
        let error = kept.unwrap_or_else(|| {
            if is_iterator {
                let help = "loop over the container itself, or copy each item, as in `(copy.deepcopy(x) for x in xs)`";
                return Diagnostic::new(Code::MoveOutOfBorrow, span, text).with(Fix::help(help));
            }
            self.copied(Code::MoveOutOfBorrow, (place, span), text)
        });
        self.found.push(error);
    }

    fn kept_param(&self, local: LocalId, (place, span): (&Place, Span)) -> Option<Diagnostic> {
        let (at, name) = (large(local.0), &self.body.locals[large(local.0)].name);
        let owned = self.program.owned.get(&(self.body.id, at)).cloned();
        if self.body.params.get(at)? == &Mode::Change {
            let text = format!("cannot move out of inout parameter `{name}`");
            return Some(match owned {
                Some(fix) => Diagnostic::new(Code::MoveOutOfBorrow, span, text).with(fix),
                None => self.copied(Code::MoveOutOfBorrow, (place, span), text),
            });
        }
        let fix = owned.unwrap_or_else(|| Fix::help("declare it `own[...]`, so the caller hands it over"));
        let text = format!("this keeps `{name}`, which the caller only lends");
        Some(Diagnostic::new(Code::ReadonlyParameter, span, text).with(fix))
    }

    fn is_loop_variable(&self, span: Span) -> bool {
        let before = self.sources.text(Span { start: 0, end: span.start, ..span });
        let line = before.rsplit('\n').next().unwrap_or("");
        line.rsplit_once("for ").is_some_and(|(_, targets)| !targets.contains(" in "))
    }

    fn is_base_made(&self, place: &Place) -> bool {
        let is_hidden =
            matches!(place.root, Root::Local(at) if self.body.locals[large(at.0)].name.is_empty());
        is_hidden && self.program.signatures[large(self.body.id.0)].name.ends_with("__init__")
    }

    fn ends_whole(&self, place: &Place) -> bool {
        if self.is_base_made(place) {
            return false;
        }
        (0..place.path.len()).any(|long| {
            let part = Place { root: place.root, path: place.path[..long].to_vec() };
            let of = self.body.kind(&part, &self.program.classes, &self.program.values);
            let is_part = !matches!(place.path[long], Inside::Deref | Inside::Lent | Inside::Open(_));
            let ends = of.class().and_then(|class| self.program.classes[class].ends);
            is_part && ends.is_some_and(|ends| self.program.signatures[large(ends.0)].span.in_program())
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

    fn copied(&self, code: Code, (place, span): (&Place, Span), text: String) -> Diagnostic {
        let of = self.body.kind(place, &self.program.classes, &self.program.values);
        let shown = self.sources.text(span);
        Diagnostic::new(code, span, text).with(self.program.copied.fix((&of, shown), span, "copy it"))
    }

    fn reaches(&self, moved: &Moved, one: &Use) -> bool {
        let (first, wanted) = (moved.at, one.at);
        let ends = |point: &Point| {
            let block = &self.body.blocks[point.0];
            let mut fills = false;
            let mut see = |effect: Effect| {
                fills |= matches!(effect, Effect::Fill(place) if place.root == moved.place.root
                    && moved.place.path.starts_with(&place.path));
            };
            match block.steps.get(point.1) {
                Some(step) => of_step(&step.kind, &mut see),
                None => of_end(&block.end, &mut see),
            }
            fills
        };
        let mut seen: BTreeSet<Point> = BTreeSet::new();
        let mut waiting = vec![first];
        while let Some(point) = waiting.pop() {
            let block = &self.body.blocks[point.0];
            let next: Vec<Point> = match block.steps.get(point.1) {
                Some(_) => vec![(point.0, point.1 + 1)],
                None => block.next().into_iter().map(|next| (large(next.0), 0)).collect(),
            };
            if next.contains(&wanted) {
                return true;
            }
            waiting.extend(next.into_iter().filter(|point| !ends(point) && seen.insert(*point)));
        }
        false
    }

    fn told_moved(&self, one: &Use) -> Diagnostic {
        let name = &self.body.locals[large(one.local.0)].name;
        let signature = &self.program.signatures[large(self.body.id.0)];
        let is_made = &**name == "self" && signature.name.ends_with("__init__") && one.span == signature.span;
        let text = match is_made {
            true => "`__init__` gives the new object away before it ends, and an object has one owner".into(),
            false => format!("`{name}` is used after it was moved"),
        };
        let told = Diagnostic::new(Code::MovedValue, one.span, text);
        let is_own = |moved: &&Moved| moved.place.root == Root::Local(one.local);
        let Some(moved) = self.moves.iter().filter(is_own).find(|moved| self.reaches(moved, one)) else {
            return told;
        };
        let of = self.body.kind(&moved.place, &self.program.classes, &self.program.values);
        let shown = self.sources.text(moved.span);
        let place =
            if moved.span == one.span { "moved here, in the previous iteration" } else { "moved here" };
        let told = told.noted(moved.span, place);
        if !shown.starts_with(&**name) {
            return told;
        }
        told.with(self.program.copied.fix((&of, shown), moved.span, "keep a copy"))
    }

    fn is_untyped(&self, one: &Use) -> bool {
        let class = self.body.locals[large(one.local.0)].kind.class();
        let fields = class.map(|class| &self.program.classes[class].fields);
        let field = fields.zip(one.unset).and_then(|(fields, at)| fields.get(at));
        field.is_some_and(|field| field.kind.is_unknown())
    }

    fn never_set(&self, one: &Use) -> Option<Diagnostic> {
        let signature = &self.program.signatures[large(self.body.id.0)];
        let (is_start, held) = (signature.name.ends_with("__init__"), &self.body.locals[large(one.local.0)]);
        if !is_start || large(one.local.0) != self.body.params.len() {
            return None;
        }
        let class = held.kind.class()?;
        let field = one.unset.and_then(|at| self.program.classes[class].fields.get(at))?;
        let text = format!("field `self.{}` is not assigned on every path of `__init__`", field.name);
        let whole = self.sources.text(one.span);
        let name = whole.find("__init__").filter(|_| one.span == signature.span);
        let at = name.map_or(one.span, |at| {
            let start = one.span.start + small(at);
            Span { start, end: start + small("__init__".len()), ..one.span }
        });
        Some(Diagnostic::new(Code::UnboundVariable, at, text))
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
            if one.state & MOVED != 0 {
                let told = self.told_moved(&one);
                self.found.push(told);
                continue;
            }
            if self.is_untyped(&one) {
                continue;
            }
            if let Some(told) = self.never_set(&one) {
                self.found.push(told);
                continue;
            }
            let (code, text) = if self.is_deleted(one.local) {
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
