use diagnostics::Span;

use crate::tree::{ExprKind, Import, ImportName, Module, Name, Package, Stmt, StmtKind};

fn taken(import: &Import, one: &ImportName) -> (Name, Package) {
    let bound = one.bound.clone().unwrap_or_else(|| one.name.clone());
    if let Some(module) = &import.from {
        return (
            bound,
            Package { load: module.clone(), module: module.clone(), part: Some(one.name.clone()) },
        );
    }
    let load = one.name.clone();
    match load.split('.').next() {
        Some(top) if one.bound.is_none() => {
            (top.into(), Package { module: top.into(), load: load.clone(), part: None })
        }
        _ => (bound, Package { module: load.clone(), load, part: None }),
    }
}

impl Module {
    pub fn packages_loaded(&mut self, is_package: impl Fn(&str) -> bool) {
        for stmt in std::mem::take(&mut self.body) {
            let StmtKind::Import(mut import) = stmt.kind else {
                self.body.push(stmt);
                continue;
            };
            let from = import.from.as_ref().map(|from| is_package(from));
            let is_taken =
                |one: &ImportName| import.level == 0 && from.unwrap_or_else(|| is_package(&one.name));
            let (packages, known): (Vec<ImportName>, Vec<ImportName>) =
                import.names.clone().into_iter().partition(is_taken);
            let loaded: Vec<Stmt> = packages.iter().map(|one| self.loaded(&import, one, stmt.span)).collect();
            if !known.is_empty() {
                import.names = known;
                self.body.push(Stmt { kind: StmtKind::Import(import), span: stmt.span });
            }
            self.body.extend(loaded);
        }
        let body = std::mem::take(&mut self.body);
        self.body = crate::decorated::Decorated::new(&mut self.exprs).applied(body);
    }

    fn loaded(&mut self, import: &Import, one: &ImportName, span: Span) -> Stmt {
        let (name, package) = taken(import, one);
        let target = self.exprs.add(ExprKind::Name(name), one.span);
        let value = self.exprs.add(ExprKind::Package(Box::new(package)), span);
        Stmt { kind: StmtKind::Assign(vec![target], value), span }
    }
}
