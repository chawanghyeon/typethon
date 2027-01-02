mod again;
mod assigned;
mod conflicts;
mod early;
mod endings;
mod held;
mod kept;
mod live;
mod loans;
mod names;
mod replaced;
mod shallow;
mod summary;
mod tasks;
mod tested;
mod traced;
mod waiting;

use mir::Body;
use mir::types::syntax::diagnostics::{Code, Diagnostic, Fix, Sources, Span, large};
use mir::types::{Ends, Program, Signature};

pub use mir;

pub fn check(bodies: &[Body], program: &Program, sources: &Sources) -> (Ends, Vec<Diagnostic>) {
    let known = summary::Summaries::new(bodies, program);
    let tasks = tasks::Tasks::new(bodies, &known, program);
    let (mut order, mut found) = endings::order(program, &known);
    let mut seen = std::collections::BTreeSet::new();
    for body in bodies {
        let mut wrong = assigned::check(body, known.flow(body), (program, sources));
        if wrong.is_empty() {
            found.extend(loans::check(body, program, (&known, &tasks, sources)));
        }
        let signature = &program.signatures[large(body.id.0)];
        if signature.is_adapter && program.offered.to_python {
            wrong.drain(..).take(1).for_each(|_| found.push(not_given(signature)));
        }
        found.extend(wrong);
        found.extend(kept::check(body, program));
        found.extend(tested::check(body, program, (&known, &tasks)));
        found.extend(again::check(body, program, &known));
    }
    let (waits, early) = early::check(bodies, program, &known);
    order.early = waits;
    found.extend(early);
    found.retain(|one| {
        let is_conflict = one.code == Code::BorrowConflict;
        seen.insert((one.span, if is_conflict { String::new() } else { one.message.clone() }))
    });
    let told: Vec<(Span, String)> = found.iter().map(|one| (one.span, one.message.clone())).collect();
    found.retain(|one| !told.iter().any(|(span, text)| *text == one.message && is_within(*span, one.span)));
    (order, found)
}

fn not_given(signature: &Signature) -> Diagnostic {
    let name = &signature.name;
    let text = format!("Python cannot be given `{name}` yet, because of a type it takes or gives");
    let help = format!("start its name with `_`, or keep `{name}` inside the module");
    Diagnostic::new(Code::InvalidExport, signature.span, text).with(Fix::help(help))
}

fn is_within(one: Span, other: Span) -> bool {
    one != other && one.file == other.file && other.start <= one.start && one.end <= other.end
}
