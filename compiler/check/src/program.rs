use types::syntax::diagnostics::{Diagnostic, small};
use types::{FuncId, Function, Program};

use crate::call::signatures;
use crate::context::FnCx;
use declare::world::{Input, PROGRAM, World};

fn body(world: &mut World, id: FuncId) -> Option<Function> {
    FnCx::checked(world, id)
}

pub fn check(input: Input) -> (Option<Program>, Vec<Diagnostic>) {
    let mut world = World::read(input, body);
    let own = world.declare_functions();
    declare::func::signatures::values(&mut world);
    let starts = world.start();
    if let Some(done) = starts.and_then(|id| FnCx::new(&mut world, id).run_values()) {
        world.done.push(done);
    }
    for at in 0..world.classes_of(PROGRAM) {
        world.whole_class(at);
    }
    for at in 0..own {
        world.function(FuncId(small(at)));
    }
    world.no_whole_selves();
    let entry = world.entry();
    world.reach_virtuals();
    signatures::missing(&mut world);
    world.told_open_fields();
    world.told_exports();
    world.finished((entry, starts))
}
