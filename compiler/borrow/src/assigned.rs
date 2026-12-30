use std::collections::HashSet;

use mir::types::LocalId;
use mir::types::syntax::diagnostics::{Code, Diagnostic, Span, large};
use mir::{Block, BlockId, Body, End, Step, StepKind};

type Assigned = HashSet<LocalId>;

pub fn check(body: &Body) -> Vec<Diagnostic> {
    let mut starts: Vec<Option<Assigned>> = vec![None; body.blocks.len()];
    if let Some(first) = starts.first_mut() {
        *first =
            Some((0..body.params).map(|at| LocalId(mir::types::syntax::diagnostics::small(at))).collect());
    }
    let mut waiting = vec![BlockId(0)];
    while let Some(at) = waiting.pop() {
        let block = &body.blocks[large(at.0)];
        let Some(mut now) = starts[large(at.0)].clone() else {
            continue;
        };
        after(block, &mut now, &mut |_, _| {});
        for next in block.next() {
            if joined(&mut starts[large(next.0)], &now) {
                waiting.push(next);
            }
        }
    }
    let mut found = Vec::new();
    for (block, start) in body.blocks.iter().zip(starts) {
        if let Some(mut now) = start {
            after(block, &mut now, &mut |local, span| found.push((local, span)));
        }
    }
    told(body, found)
}

fn joined(start: &mut Option<Assigned>, now: &Assigned) -> bool {
    let Some(known) = start else {
        *start = Some(now.clone());
        return true;
    };
    let before = known.len();
    known.retain(|local| now.contains(local));
    known.len() < before
}

fn after(block: &Block, now: &mut Assigned, missing: &mut dyn FnMut(LocalId, Span)) {
    for Step { kind, span } in &block.steps {
        match kind {
            StepKind::Set(local, _) => {
                now.insert(*local);
            }
            StepKind::Checked { into, failed, .. } => now.extend([*into, *failed]),
            StepKind::Read(local) if !now.contains(local) => missing(*local, *span),
            StepKind::Read(_) | StepKind::SetGlobal(..) => {}
        }
    }
    if let End::Call { into: Some(into), .. } = &block.end {
        now.insert(*into);
    }
}

fn told(body: &Body, mut found: Vec<(LocalId, Span)>) -> Vec<Diagnostic> {
    found.sort_by_key(|(_, span)| *span);
    let mut seen = HashSet::new();
    found.retain(|(local, _)| seen.insert(*local));
    let told = found.into_iter().map(|(local, span)| {
        let name = &body.locals[large(local.0)].name;
        Diagnostic::new(Code::UnboundVariable, span, format!("`{name}` is used before it is assigned"))
    });
    told.collect()
}
