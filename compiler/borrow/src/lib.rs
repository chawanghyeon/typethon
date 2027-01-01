mod again;
mod assigned;
mod conflicts;
mod endings;
mod held;
mod live;
mod loans;
mod names;
mod replaced;
mod summary;
mod tasks;
mod tested;
mod traced;
mod waiting;

use mir::Body;
use mir::types::syntax::diagnostics::{Diagnostic, Sources};
use mir::types::{Ends, Program};

pub use mir;

pub fn check(bodies: &[Body], program: &Program, sources: &Sources) -> (Ends, Vec<Diagnostic>) {
    let known = summary::Summaries::new(bodies, program);
    let tasks = tasks::Tasks::new(bodies, &known);
    let (order, mut found) = endings::order(program, &known);
    let mut seen = std::collections::BTreeSet::new();
    for body in bodies {
        let wrong = assigned::check(body, program, sources);
        if wrong.is_empty() {
            found.extend(loans::check(body, program, (&known, &tasks, sources)));
        }
        found.extend(wrong);
        found.extend(tested::check(body, program, &known));
        found.extend(again::check(body, program, &known));
    }
    found.retain(|one| seen.insert((one.span, one.message.clone())));
    (order, found)
}
