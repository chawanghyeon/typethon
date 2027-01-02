use std::collections::{BTreeMap, BTreeSet};

use diagnostics::Span;

use crate::decorated::root_name;
use crate::tree::{
    Call, Class, ExprId, ExprKind, Exprs, Function, Import, ImportName, Literal, Module, Name, Param,
    Passing, Stmt, StmtKind,
};

const BORROWED: &str = "borrow$";

struct Around<'e, 'l> {
    exprs: &'e mut Exprs,
    homes: BTreeMap<Name, (Name, Option<Name>)>,
    library: &'l [(Name, Module)],
    kept: Vec<(Name, Name, BTreeSet<Name>)>,
    imports: Vec<Import>,
}

impl Module {
    pub fn stand_around(&mut self, library: &[(Name, Module)]) {
        let homes = homes_in(&self.body);
        let mut around =
            Around { exprs: &mut self.exprs, homes, library, kept: Vec::new(), imports: Vec::new() };
        let mut body = Vec::new();
        for stmt in std::mem::take(&mut self.body) {
            around.stmt(stmt, &mut body);
        }
        around.read_through();
        let span = self.span.at_start();
        if !around.kept.is_empty() {
            let one = ImportName { name: "borrow".into(), bound: Some(BORROWED.into()), span };
            around.imports.push(Import { from: Some("typethon".into()), level: 0, names: vec![one] });
        }
        let imports = around.imports.into_iter().map(|one| Stmt { kind: StmtKind::Import(one), span });
        self.body = imports.chain(body).collect();
    }
}

fn homes_in(body: &[Stmt]) -> BTreeMap<Name, (Name, Option<Name>)> {
    let mut homes = BTreeMap::new();
    for stmt in body {
        let StmtKind::Import(import) = &stmt.kind else { continue };
        for one in &import.names {
            let bound = one.bound.as_ref().unwrap_or(&one.name).clone();
            let home = match &import.from {
                Some(from) => (from.clone(), Some(one.name.clone())),
                None => (one.name.clone(), None),
            };
            homes.insert(bound, home);
        }
    }
    homes
}

fn tuple_of(exprs: &mut Exprs, sides: Vec<ExprId>, span: Span) -> ExprId {
    let name = exprs.add(ExprKind::Name("tuple".into()), span);
    let sides = exprs.add(ExprKind::Tuple(sides), span);
    exprs.add(ExprKind::Subscript(name, sides), span)
}

fn keys(params: &[Param], exprs: &mut Exprs, span: Span) -> (ExprId, ExprId) {
    let (mut kinds, mut values) = (Vec::new(), Vec::new());
    for param in params {
        let Some(kind) = param.annotation else { continue };
        let more = (param.passing == Passing::Rest).then(|| exprs.add(ExprKind::Ellipsis, span));
        kinds.push(more.map_or(kind, |more| tuple_of(exprs, vec![kind, more], span)));
        values.push(exprs.add(ExprKind::Name(param.name.clone()), span));
    }
    match (kinds.as_slice(), values.as_slice()) {
        ([], _) => {
            let none = exprs.add(ExprKind::Literal(Literal::None), span);
            (none, none)
        }
        ([kind], [value]) => (*kind, *value),
        _ => (tuple_of(exprs, kinds, span), exprs.add(ExprKind::Tuple(values), span)),
    }
}

fn class_named<'t>(body: &'t [Stmt], name: &str) -> Option<&'t Class> {
    body.iter().find_map(|stmt| match &stmt.kind {
        StmtKind::Class(class) if *class.name == *name => Some(class),
        _ => None,
    })
}

fn methods_of(class: &Class, (exprs, body): (&Exprs, &[Stmt]), found: &mut BTreeSet<Name>) {
    for stmt in &class.body {
        if let StmtKind::Function(one) = &stmt.kind {
            found.insert(one.name.clone());
        }
    }
    for base in class.bases.iter().filter_map(|id| root_name(exprs, *id)) {
        if let Some(one) = class_named(body, base) {
            methods_of(one, (exprs, body), found);
        }
    }
}

impl<'l> Around<'_, 'l> {
    fn decorator(&self, id: ExprId) -> Option<(&'l Module, Name)> {
        let callee = match &self.exprs[id].kind {
            ExprKind::Call(call) => call.callee,
            _ => id,
        };
        let (home, name) = match &self.exprs[callee].kind {
            ExprKind::Name(name) => match self.homes.get(name)? {
                (home, Some(name)) => (home, name),
                _ => return None,
            },
            ExprKind::Attribute(of, name) => match self.homes.get(self.exprs[*of].name()?)? {
                (home, None) => (home, name),
                _ => return None,
            },
            _ => return None,
        };
        let (_, module) = self.library.iter().find(|(known, _)| known == home)?;
        Some((module, name.clone()))
    }

    fn class_of(&self, id: ExprId) -> Option<(&'l Class, &'l Module)> {
        let (module, name) = self.decorator(id)?;
        class_named(&module.body, &name).map(|class| (class, module))
    }

    fn stmt(&mut self, mut stmt: Stmt, body: &mut Vec<Stmt>) {
        match &mut stmt.kind {
            StmtKind::Function(one) => {
                if let [only] = one.decorators[..]
                    && let Some((class, module)) = self.class_of(only)
                    && one.result.is_some()
                    && !one.is_async
                    && one.params.iter().all(|param| param.annotation.is_some())
                {
                    let (kept, around) = self.keep(one, (only, class, module), stmt.span);
                    body.extend([stmt, kept, around]);
                    return;
                }
            }
            StmtKind::Class(one) => self.mixed_in(one, body),
            _ => {}
        }
        body.push(stmt);
    }

    fn mixed_in(&mut self, class: &mut Class, before: &[Stmt]) {
        let mut methods = BTreeSet::new();
        methods_of(class, (self.exprs, before), &mut methods);
        for id in std::mem::take(&mut class.decorators) {
            let Some((around, module)) = self.class_of(id) else {
                class.decorators.push(id);
                continue;
            };
            let span = self.exprs[id].span;
            let parts = methods.iter().map(|by| format!("{}__{by}", around.name));
            let part = parts.rev().find(|name| class_named(&module.body, name).is_some());
            let name = part.map_or_else(|| around.name.clone(), Name::from);
            let base = match &self.exprs[id].kind {
                ExprKind::Attribute(of, _) => ExprKind::Attribute(*of, name),
                _ => ExprKind::Name(self.imported(id, name, span)),
            };
            class.bases.push(self.exprs.add(base, span));
        }
    }

    fn imported(&mut self, decorator: ExprId, name: Name, span: Span) -> Name {
        let bound = Name::from(format!("{name}$"));
        let home = root_name(self.exprs, decorator).and_then(|root| self.homes.get(root));
        if let Some((home, _)) = home {
            let one = ImportName { name, bound: Some(bound.clone()), span };
            self.imports.push(Import { from: Some(home.clone()), level: 0, names: vec![one] });
        }
        bound
    }

    fn called(&mut self, callee: ExprId, args: Vec<ExprId>, span: Span) -> ExprId {
        self.exprs.add(ExprKind::Call(Call { callee, args, keywords: Vec::new() }), span)
    }

    fn asked(&mut self, kept: &Name, name: &str, args: Vec<ExprId>, span: Span) -> ExprId {
        let of = self.exprs.add(ExprKind::Name(kept.clone()), span);
        let callee = self.exprs.add(ExprKind::Attribute(of, name.into()), span);
        self.called(callee, args, span)
    }

    fn handed(&mut self, hidden: &Name, params: &[Param], span: Span) -> ExprId {
        let callee = self.exprs.add(ExprKind::Name(hidden.clone()), span);
        let mut call = Call { callee, args: Vec::new(), keywords: Vec::new() };
        for param in params {
            let value = self.exprs.add(ExprKind::Name(param.name.clone()), span);
            match param.passing {
                Passing::Rest => call.args.push(self.exprs.add(ExprKind::Star(value), span)),
                Passing::Keyword | Passing::Named => {
                    let name = (param.passing == Passing::Keyword).then(|| param.name.clone());
                    call.keywords.push(crate::tree::Keyword { word: None, name, value, span });
                }
                _ => call.args.push(value),
            }
        }
        self.exprs.add(ExprKind::Call(call), span)
    }

    fn keep(
        &mut self,
        one: &mut Function,
        (decorator, class, module): (ExprId, &'l Class, &'l Module),
        whole: Span,
    ) -> (Stmt, Stmt) {
        let span = self.exprs[decorator].span;
        let (callee, value) = match &self.exprs[decorator].kind {
            ExprKind::Call(call) => (call.callee, decorator),
            _ => (decorator, self.called(decorator, Vec::new(), span)),
        };
        one.decorators.clear();
        let mut around = one.clone();
        let (kept, hidden) = (format!("{}$kept", one.name).into(), Name::from(format!("{}$", one.name)));
        one.name = hidden.clone();
        let mut offers = BTreeSet::new();
        methods_of(class, (&module.exprs, &module.body), &mut offers);
        self.kept.push((around.name.clone(), Name::clone(&kept), offers));
        let result = one.result.unwrap_or(callee);
        let (kind, key) = keys(&one.params, self.exprs, span);
        let inside = self.exprs.add(ExprKind::Tuple(vec![kind, result]), span);
        let annotation = self.exprs.add(ExprKind::Subscript(callee, inside), span);
        let target = self.exprs.add(ExprKind::Name(Name::clone(&kept)), span);
        let has = self.asked(&kept, "raw_has", vec![key], span);
        let handed = self.handed(&hidden, &one.params, span);
        let keep = self.asked(&kept, "raw_keep", vec![key, handed], span);
        let last = self.asked(&kept, "raw_last", Vec::new(), span);
        let stmt = |kind| Stmt { kind, span };
        let other = vec![stmt(StmtKind::Expr(keep))];
        let borrow = self.exprs.add(ExprKind::Name(BORROWED.into()), span);
        around.result = Some(self.exprs.add(ExprKind::Subscript(borrow, result), span));
        around.body = vec![
            stmt(StmtKind::If { test: has, then: vec![stmt(StmtKind::Pass)], other }),
            stmt(StmtKind::Return(Some(last))),
        ];
        let kept = StmtKind::Annotated { target, annotation, value: Some(value) };
        (stmt(kept), Stmt { kind: StmtKind::Function(around), span: whole })
    }

    fn read_through(&mut self) {
        let reads: Vec<(ExprId, Name)> = self
            .exprs
            .iter()
            .filter_map(|expr| {
                let ExprKind::Attribute(of, name) = &expr.kind else { return None };
                let own = self.exprs[*of].name()?;
                let (_, kept, offers) = self.kept.iter().find(|(known, ..)| known == own)?;
                (offers.contains(name) && !name.starts_with("raw_")).then(|| (*of, kept.clone()))
            })
            .collect();
        for (at, kept) in reads {
            self.exprs.swap(at, ExprKind::Name(kept));
        }
    }
}
