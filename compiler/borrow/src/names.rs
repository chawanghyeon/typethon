use mir::types::syntax::diagnostics::large;
use mir::types::{Program, Type};
use mir::{Body, Inside, Place, Root};

pub(crate) fn shown(body: &Body, program: &Program, place: &Place) -> String {
    let mut text = match place.root {
        Root::Local(local) => body.locals[large(local.0)].name.to_string(),
        Root::Global(at) => program.values[at].name.to_string(),
    };
    let mut so_far = Place { root: place.root, path: Vec::new() };
    for step in &place.path {
        if let Inside::Field(at) = step {
            let of = body.kind(&so_far, &program.classes, &program.values);
            match (&of, of.class()) {
                (Type::Tuple(_), _) => text.push_str(&format!("[{at}]")),
                (_, Some(class)) => {
                    text.push('.');
                    text.push_str(&program.classes[class].fields[*at].name);
                }
                _ => {}
            }
        }
        so_far.path.push(step.clone());
    }
    text
}
