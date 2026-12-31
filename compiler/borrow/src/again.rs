use std::collections::BTreeSet;

use mir::types::syntax::diagnostics::{Code, Diagnostic, Fix, large};
use mir::types::{ClassId, Classes, Hold, LocalId, Mode, Program, Type};
use mir::{Body, End, Inside, Operand, Place, Root};

use crate::summary::Summaries;

fn has_members(of: &Type, classes: &Classes, seen: &mut BTreeSet<ClassId>) -> bool {
    match of {
        Type::Union(_) => true,
        Type::Tuple(parts) => parts.iter().any(|part| has_members(part, classes, seen)),
        Type::Raw(of) => has_members(of, classes, seen),
        _ => of.class().is_some_and(|id| {
            let class = &classes[id];
            class.is_open
                || (seen.insert(id)
                    && class.fields.iter().any(|field| has_members(&field.kind, classes, seen)))
        }),
    }
}

fn is_kept(place: &Place, body: &Body, program: &Program) -> bool {
    let is_own = place.root == Root::Local(LocalId(0)) && body.hold(LocalId(0)) == Hold::Ref;
    let of = body.kind(place, &program.classes, &program.values);
    is_own
        && matches!(place.path.as_slice(), [Inside::Deref, Inside::Field(_)])
        && has_members(&of, &program.classes, &mut BTreeSet::new())
}

pub(crate) fn check(body: &Body, program: &Program, known: &Summaries) -> Option<Diagnostic> {
    let signature = &program.signatures[large(body.id.0)];
    if !signature.is_adapter {
        return None;
    }
    let changes = body.blocks.iter().any(|block| match &block.end {
        End::Call { args, .. } => args
            .iter()
            .any(|arg| matches!(arg, Operand::Refer(place, Mode::Change) if is_kept(&body.origin(place), body, program))),
        _ => false,
    });
    if !changes || !known.reaches(body.id, body.id) {
        return None;
    }
    let name = &signature.name;
    let text =
        format!("`{name}` may be called again while it runs, and it changes a value whose type it tests");
    let help =
        "keep the value in an object that is passed to the function, or do not call a kept function here";
    Some(Diagnostic::new(Code::BorrowConflict, signature.span, text).with(Fix::help(help)))
}
