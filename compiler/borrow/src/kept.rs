use std::collections::BTreeMap;

use mir::types::syntax::diagnostics::{Code, Diagnostic, Fix, Span, large, small};
use mir::types::{LocalId, Mode, Program, Type};
use mir::{Body, End, Inside, Operand, Place, Root, StepKind, Value, operands};

struct Kept<'a> {
    body: &'a Body,
    program: &'a Program,
    lent: BTreeMap<LocalId, LocalId>,
}

pub(crate) fn check(body: &Body, program: &Program) -> Vec<Diagnostic> {
    let is_lent = |at: &usize| {
        let kind = &body.locals[*at].kind;
        body.params[*at] == Mode::Read && program.classes.may_be_closure(kind)
    };
    let lent: BTreeMap<LocalId, LocalId> =
        (0..body.params.len()).filter(is_lent).map(|at| (LocalId(small(at)), LocalId(small(at)))).collect();
    let signature = &program.signatures[large(body.id.0)];
    if lent.is_empty() || signature.is_adapter || !signature.span.in_program() {
        return Vec::new();
    }
    let mut kept = Kept { body, program, lent };
    while kept.follow() {}
    kept.told()
}

impl Kept<'_> {
    fn steps(&self) -> impl Iterator<Item = (&Place, &Value, Span)> {
        let steps = self.body.blocks.iter().flat_map(|block| &block.steps);
        steps.filter_map(|step| match &step.kind {
            StepKind::Set(into, value) => Some((into, value, step.span)),
            _ => None,
        })
    }

    fn follow(&mut self) -> bool {
        let through = self.steps().filter_map(|(into, value, _)| match value {
            Value::Use(Operand::Refer(place, _)) => Some((into.whole_local()?, self.lent_by(place)?)),
            _ => None,
        });
        let found: Vec<(LocalId, LocalId)> = through.collect();
        let count = self.lent.len();
        self.lent.extend(found);
        self.lent.len() > count
    }

    fn lent_by(&self, place: &Place) -> Option<LocalId> {
        let is_whole = place.path.iter().all(|step| match step {
            Inside::Deref | Inside::Lent => true,
            Inside::Member(of) => self.program.classes.may_be_closure(of),
            _ => false,
        });
        match place.root {
            Root::Local(local) if is_whole => self.lent.get(&local).copied(),
            _ => None,
        }
    }

    fn keeps<'o>(&self, operand: &'o Operand, is_stored: bool) -> Option<(LocalId, &'o Place)> {
        let (Operand::Copy(place) | Operand::Move(place) | Operand::Peek(place) | Operand::Refer(place, _)) =
            operand
        else {
            return None;
        };
        let is_kept = match operand {
            Operand::Refer(..) | Operand::Peek(_) => is_stored,
            _ => true,
        };
        self.lent_by(place).filter(|_| is_kept).map(|local| (local, place))
    }

    fn kept_by<'v>(&self, value: &'v Value) -> Option<(LocalId, &'v Place)> {
        let is_stored = match value {
            Value::Widen(of, _) => !matches!(of, Type::Raw(_)),
            _ => false,
        };
        operands(value).into_iter().find_map(|one| self.keeps(one, is_stored))
    }

    fn told(&self) -> Vec<Diagnostic> {
        let mut found: Vec<(LocalId, Span)> = Vec::new();
        for (_, value, span) in self.steps() {
            found.extend(self.kept_by(value).map(|(local, place)| (local, self.body.read_at(place, span))));
        }
        for block in &self.body.blocks {
            let held = match &block.end {
                End::Call { args, .. } => args.iter().find_map(|arg| self.keeps(arg, false)),
                End::Yield { value: Some(value), .. } => self.keeps(value, true),
                _ => None,
            };
            found.extend(held.map(|(local, place)| (local, self.body.read_at(place, block.span))));
        }
        found.sort_by_key(|(_, span)| span.start);
        found.dedup();
        found.into_iter().map(|(local, span)| self.error(local, span)).collect()
    }

    fn error(&self, local: LocalId, span: Span) -> Diagnostic {
        let (at, name) = (large(local.0), &self.body.locals[large(local.0)].name);
        let help = || Fix::help("declare it `own[...]`, so the caller hands it over");
        let fix = self.program.owned.get(&(self.body.id, at)).cloned().unwrap_or_else(help);
        let text = format!("this keeps `{name}`, which the caller only lends");
        Diagnostic::new(Code::ReadonlyParameter, span, text).with(fix)
    }
}
