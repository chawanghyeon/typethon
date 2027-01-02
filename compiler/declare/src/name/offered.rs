use types::syntax::{Module, Name, StmtKind};

pub(crate) fn defines(modules: &[(Name, Module)], from: &str, what: &str) -> bool {
    let Some((_, module)) = modules.iter().find(|(name, _)| **name == *from) else {
        return false;
    };
    module.body.iter().any(|stmt| match &stmt.kind {
        StmtKind::Class(class) => *class.name == *what,
        StmtKind::Function(func) => *func.name == *what && func.decorators.is_empty(),
        StmtKind::Import(import) => import.from.as_ref().is_some_and(|inner| {
            let mut names = import.names.iter();
            names.any(|one| {
                **one.bound.as_ref().unwrap_or(&one.name) == *what && defines(modules, inner, &one.name)
            })
        }),
        _ => false,
    })
}
