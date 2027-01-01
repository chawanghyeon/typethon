use std::collections::BTreeSet;

use mir::types::syntax::diagnostics::{Code, Diagnostic, Fix};
use mir::types::{Ends, Program, Type};

use crate::summary::Summaries;

struct Endings<'a> {
    program: &'a Program,
    known: &'a Summaries<'a>,
}

impl Endings<'_> {
    fn is_emptied(&self, of: &Type) -> bool {
        self.program.classes.points(of) || matches!(of, Type::Union(_)) && of.members().contains(&Type::None)
    }

    fn touched(&self, of: &Type) -> BTreeSet<usize> {
        self.known.touches(&self.known.enders(of))
    }

    fn parts(&self, of: &Type) -> Vec<Type> {
        match of.class() {
            Some(class) if !self.program.classes.points(of) => {
                self.program.classes[class].fields.iter().map(|field| field.kind.clone()).collect()
            }
            _ => of.members().iter().filter(|one| *one != of).flat_map(|one| self.parts(one)).collect(),
        }
    }

    fn changes(&self, at: usize) -> bool {
        let of = &self.program.values[at].kind;
        self.known.changes(&self.known.enders(of)).contains(&at)
    }

    fn is_broken(&self, at: usize) -> bool {
        let of = &self.program.values[at].kind;
        let parts = self.parts(of);
        let by_parts = parts.iter().filter(|part| *part != of).any(|part| self.touched(part).contains(&at));
        self.changes(at) || by_parts
    }

    fn reader(&self, at: usize, left: &[usize]) -> Option<usize> {
        let reads = |by: &usize| *by != at && self.touched(&self.program.values[*by].kind).contains(&at);
        left.iter().copied().find(reads)
    }

    fn circle(&self, left: &[usize]) -> Vec<usize> {
        let mut seen: Vec<usize> = Vec::new();
        let mut at = left[0];
        while !seen.contains(&at) {
            seen.push(at);
            at = self.reader(at, left).unwrap_or(at);
        }
        let from = seen.iter().position(|one| *one == at).unwrap_or(0);
        seen.split_off(from)
    }

    fn refused(&self, circle: &[usize]) -> Diagnostic {
        let value = &self.program.values[circle[0]];
        let name = &value.name;
        let text = if circle.len() > 1 {
            let shown: Vec<String> =
                circle.iter().map(|at| format!("`{}`", self.program.values[*at].name)).collect();
            format!(
                "when the program ends, none of the module values {} can end first, because the end of another may still read it",
                shown.join(" and ")
            )
        } else {
            let does = if self.changes(circle[0]) { "change" } else { "read" };
            format!(
                "when the program ends, the end of the module value `{name}` runs a `__del__` that may {does} `{name}` itself"
            )
        };
        let help = format!(
            "give `{name}` the type `{} | None`, so that a `__del__` that runs then finds `None`, or keep what `__del__` needs in a field of its object",
            value.kind
        );
        Diagnostic::new(Code::BorrowConflict, value.span, text).with(Fix::help(help))
    }
}

pub(crate) fn order(program: &Program, known: &Summaries) -> (Ends, Vec<Diagnostic>) {
    if program.offered.to_python {
        return (Ends::default(), Vec::new());
    }
    let endings = Endings { program, known };
    let values = &program.values;
    let mut left: Vec<usize> =
        (0..values.len()).rev().filter(|at| program.classes.needs_drop(&values[*at].kind)).collect();
    let reads = left.iter().any(|at| !endings.touched(&values[*at].kind).is_empty());
    let (mut found, mut wrong) = (Vec::new(), Vec::new());
    while !left.is_empty() {
        let free = left.iter().copied().find(|at| endings.reader(*at, &left).is_none());
        let circle = free.map_or_else(|| endings.circle(&left), |at| vec![at]);
        let emptied = |at: &usize| endings.is_emptied(&values[*at].kind);
        let best = circle.iter().copied().min_by_key(|at| (!emptied(at), !endings.is_broken(*at)));
        let Some(at) = best else { break };
        let is_broken = circle.len() > 1 || endings.is_broken(at);
        if is_broken && !emptied(&at) {
            wrong.push(endings.refused(&circle));
        }
        found.push((at, is_broken));
        left.retain(|one| *one != at);
    }
    (Ends { order: found, reads, ..Ends::default() }, wrong)
}
