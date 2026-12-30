mod again;
mod assigned;
mod endings;
mod held;
mod live;
mod loans;
mod names;
mod summary;

use mir::Body;
use mir::types::syntax::diagnostics::Diagnostic;
use mir::types::{Ends, Program};

pub use mir;

pub fn check(bodies: &[Body], program: &Program) -> (Ends, Vec<Diagnostic>) {
    let known = summary::Summaries::new(bodies, program);
    let (order, mut found) = endings::order(program, &known);
    for body in bodies {
        let wrong = assigned::check(body, program);
        if wrong.is_empty() {
            found.extend(loans::check(body, program, &known));
        }
        found.extend(wrong);
        found.extend(again::check(body, program, &known));
    }
    (order, found)
}
