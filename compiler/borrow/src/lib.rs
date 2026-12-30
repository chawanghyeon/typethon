mod again;
mod assigned;
mod live;
mod loans;
mod names;
mod summary;

use mir::Body;
use mir::types::Program;
use mir::types::syntax::diagnostics::Diagnostic;

pub use mir;

pub fn check(bodies: &[Body], program: &Program) -> Vec<Diagnostic> {
    let known = summary::Summaries::new(bodies, program);
    let mut found = Vec::new();
    for body in bodies {
        let wrong = assigned::check(body, program);
        if wrong.is_empty() {
            found.extend(loans::check(body, program, &known));
        }
        found.extend(wrong);
        found.extend(again::check(body, program, &known));
    }
    found
}
