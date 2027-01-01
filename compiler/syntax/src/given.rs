use std::collections::BTreeMap;

use diagnostics::Span;

use crate::Reader;
use crate::tree::{Class, ExprId, ExprKind, Function, Name, Param, Passing, Stmt, StmtKind};

type Open = (Vec<Name>, BTreeMap<Name, ExprId>);
type Asked = BTreeMap<Name, Open>;

impl Reader<'_> {
    pub(crate) fn properties_given(&mut self, body: &mut [Stmt]) {
        let asked: Asked = body.iter().filter_map(|stmt| self.asked_by(stmt)).collect();
        if asked.values().all(|(_, names)| names.is_empty()) {
            return;
        }
        for stmt in body {
            if let StmtKind::Class(class) = &mut stmt.kind {
                self.properties_made(class, &asked);
            }
        }
    }

    pub(crate) fn second_methods(&self, body: &mut [Stmt]) {
        for stmt in body {
            let StmtKind::Class(class) = &mut stmt.kind else {
                continue;
            };
            let mut known: BTreeMap<Name, Function> = BTreeMap::new();
            for stmt in &mut class.body {
                if let StmtKind::Assign(targets, value) = &stmt.kind
                    && let [Some(name)] =
                        targets.iter().map(|id| self.exprs[*id].name()).collect::<Vec<_>>()[..]
                    && let Some(made) = self.exprs[*value].name().and_then(|of| known.get(of))
                {
                    stmt.kind = StmtKind::Function(Function { name: name.clone(), ..made.clone() });
                }
                if let StmtKind::Function(made) = &stmt.kind {
                    known.insert(made.name.clone(), made.clone());
                }
            }
        }
    }

    fn properties_made(&mut self, class: &mut Class, asked: &Asked) {
        let mut made = Vec::new();
        for stmt in &mut class.body {
            let (target, value) = match &stmt.kind {
                StmtKind::Assign(targets, value) if targets.len() == 1 => (targets[0], *value),
                StmtKind::Annotated { target, value: Some(value), .. } => (*target, *value),
                _ => continue,
            };
            let Some(name) = self.exprs[target].name().cloned() else {
                continue;
            };
            if let Some(result) = wanted(asked, &class.name, &name) {
                made.push(self.property(name, value, result, stmt.span));
                stmt.kind = StmtKind::Assign(vec![target], value);
            }
        }
        class.body.extend(made);
    }

    fn property(&mut self, name: Name, value: ExprId, result: ExprId, span: Span) -> Stmt {
        let property = self.exprs.add(ExprKind::Name(Name::from("property")), span);
        let passing = Passing::Either;
        let own = Param { name: Name::from("self"), annotation: None, default: None, passing, span };
        let decl = Function {
            name,
            signature_end: span.at_start(),
            params: vec![own],
            result: Some(result),
            body: vec![Stmt { kind: StmtKind::Return(Some(value)), span }],
            decorators: vec![property],
            vars: Vec::new(),
            is_async: false,
            gives_self: false,
        };
        Stmt { kind: StmtKind::Function(decl), span }
    }

    fn asked_by(&self, stmt: &Stmt) -> Option<(Name, Open)> {
        let StmtKind::Class(class) = &stmt.kind else {
            return None;
        };
        let bases = class.bases.iter().filter_map(|id| self.exprs[*id].name().cloned()).collect();
        Some((class.name.clone(), (bases, self.left_open(class))))
    }

    fn left_open(&self, class: &Class) -> BTreeMap<Name, ExprId> {
        let has = |made: &Function, word: &str| {
            made.decorators.iter().any(|id| self.exprs[*id].name().is_some_and(|name| &**name == word))
        };
        let open = class.body.iter().filter_map(|stmt| match &stmt.kind {
            StmtKind::Function(made) if has(made, "property") && has(made, "abstractmethod") => {
                made.result.map(|result| (made.name.clone(), result))
            }
            _ => None,
        });
        open.collect()
    }
}

fn wanted(asked: &Asked, class: &Name, name: &Name) -> Option<ExprId> {
    let (bases, _) = asked.get(class)?;
    bases.iter().filter(|base| *base != class).find_map(|base| {
        let own = asked.get(base).and_then(|(_, open)| open.get(name).copied());
        own.or_else(|| wanted(asked, base, name))
    })
}
