use std::collections::{HashMap, HashSet};

use mir::types::FuncId;
use mir::{Body, End};

fn calls(body: &Body) -> HashSet<FuncId> {
    let called = body.blocks.iter().filter_map(|block| match &block.end {
        End::Call { func, .. } => Some(*func),
        _ => None,
    });
    called.collect()
}

pub(crate) fn recursive(bodies: &[Body]) -> HashSet<FuncId> {
    let mut reached: HashMap<FuncId, HashSet<FuncId>> = bodies.iter().map(|b| (b.id, calls(b))).collect();
    loop {
        let mut grew = false;
        for body in bodies {
            let next: HashSet<FuncId> = reached[&body.id]
                .iter()
                .filter_map(|callee| reached.get(callee))
                .flat_map(|further| further.iter().copied())
                .collect();
            if let Some(own) = reached.get_mut(&body.id) {
                let before = own.len();
                own.extend(next);
                grew |= own.len() > before;
            }
        }
        if !grew {
            break;
        }
    }
    reached.into_iter().filter(|(id, all)| all.contains(id)).map(|(id, _)| id).collect()
}
