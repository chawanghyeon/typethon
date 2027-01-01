use std::collections::{BTreeMap, BTreeSet};
use std::sync::Arc;
use types::FuncId;
use types::syntax::{self as ast, ExprId, ExprKind as Ast, Exprs, Name, Param, StmtKind};

use crate::kind::narrow::{Narrowed, Start};
use crate::read::flow::{each_expr, each_stmt, walk};
use crate::read::given::stored;
use crate::world::{PROGRAM, World};

#[derive(Debug, Clone, Default)]
pub(crate) struct Writes {
    names: BTreeSet<Name>,
    runs: BTreeSet<Name>,
    any: bool,
}

pub(crate) type Reach = BTreeMap<Name, Writes>;

fn is_special(name: &str) -> bool {
    name.starts_with("__") && name.ends_with("__")
}

struct Look<'w, 'a> {
    world: &'w World<'a>,
    exprs: &'a Exprs,
    fields: BTreeSet<Name>,
    makes: bool,
    found: Writes,
}

impl<'a> Look<'_, 'a> {
    fn function(&mut self, of: &'a ast::Function) {
        of.decorators.iter().for_each(|id| self.expr(*id));
        self.found.any |= of.decorators.iter().any(|id| self.is_wrapper(*id));
        let own =
            |param: &Param| param.annotation.is_none_or(|id| !matches!(self.exprs[id].kind, Ast::Name(_)));
        let given: Vec<&Name> =
            of.params.iter().filter(|param| own(param)).map(|param| &param.name).collect();
        let stored = stored(self.exprs, &of.body);
        self.found.any |= given.iter().any(|name| stored.contains(*name));
        self.found.names.extend(stored);
        self.body(&of.body, of.params.first().map(|param| &param.name));
    }

    fn body(&mut self, body: &'a [ast::Stmt], own: Option<&Name>) {
        each_stmt(body, &mut |stmt| match &stmt.kind {
            StmtKind::Function(inner) => self.function(inner),
            StmtKind::Assign(targets, _) => targets.iter().for_each(|target| self.target(*target, own)),
            StmtKind::Annotated { target, .. }
            | StmtKind::Augmented(target, ..)
            | StmtKind::For { target, .. } => self.target(*target, own),
            StmtKind::With { items, .. } => {
                items.iter().filter_map(|(_, into)| *into).for_each(|target| self.target(target, own));
            }
            StmtKind::Delete(_) => self.found.any = true,
            _ => {}
        });
        let exprs = self.exprs;
        each_expr(exprs, body, &mut |id| self.expr(id));
    }

    fn target(&mut self, id: ExprId, own: Option<&Name>) {
        let exprs = self.exprs;
        walk(exprs, id, &mut |id| match &exprs[id].kind {
            Ast::Attribute(of, name) => {
                let is_new = self.makes && matches!(&exprs[*of].kind, Ast::Name(name) if Some(name) == own);
                if !is_new {
                    self.found.names.insert(name.clone());
                }
            }
            Ast::Subscript(_, key) => {
                if let Ast::Literal(ast::Literal::Str(name)) = &exprs[*key].kind {
                    self.found.names.insert(name.clone());
                }
            }
            _ => {}
        });
    }

    fn expr(&mut self, id: ExprId) {
        match &self.exprs[id].kind {
            Ast::Name(name) | Ast::Attribute(_, name) => {
                self.found.runs.insert(name.clone());
            }
            Ast::Lambda(inner) => self.function(inner),
            Ast::Await(_) | Ast::Yield(_) | Ast::YieldFrom(_) => self.found.any = true,
            Ast::Call(call) => self.found.any |= !self.is_known(call.callee),
            _ => {}
        }
    }

    fn is_wrapper(&self, decorator: ExprId) -> bool {
        let decorator = match &self.exprs[decorator].kind {
            Ast::Call(call) => call.callee,
            _ => decorator,
        };
        let functions = &self.world.units[PROGRAM].found.functions;
        matches!(&self.exprs[decorator].kind, Ast::Name(name) if functions.iter().any(|(one, _)| one.name == *name))
    }

    fn is_known(&self, callee: ExprId) -> bool {
        match &self.exprs[callee].kind {
            Ast::Name(name) => {
                let found = &self.world.units[PROGRAM].found;
                let is_own = found.functions.iter().any(|(own, _)| own.name == *name)
                    || self.world.class_named(0, name).is_some();
                is_own
                    || self.world.library_function(name).is_some()
                    || crate::name::builtins::builtin(name).is_some()
            }
            Ast::Attribute(_, name) => !self.fields.contains(name),
            _ => false,
        }
    }
}

impl World<'_> {
    fn written_by_each(&self) -> Reach {
        let exprs = &self.units[PROGRAM].module.exprs;
        let fields: BTreeSet<Name> = self
            .classes
            .0
            .iter()
            .flat_map(|class| class.fields.iter())
            .map(|field| field.name.clone())
            .collect();
        let look = |of: &'_ ast::Function, makes: bool| {
            let mut look =
                Look { world: self, exprs, fields: fields.clone(), makes, found: Writes::default() };
            look.function(of);
            look.found
        };
        let mut all = Reach::new();
        let mut add = |name: &Name, found: Writes| {
            let known = all.entry(name.clone()).or_default();
            known.names.extend(found.names);
            known.runs.extend(found.runs);
            known.any |= found.any;
        };
        for (of, _) in &self.units[PROGRAM].found.functions {
            add(&of.name, look(of, false));
        }
        for class in self.class_decls.iter().filter(|class| class.in_program()) {
            for stmt in &class.decl.body {
                let StmtKind::Function(of) = &stmt.kind else { continue };
                let makes = matches!(&*of.name, "__init__" | "__post_init__");
                let name = if is_special(&of.name) && !makes { "" } else { &*of.name };
                add(&name.into(), look(of, makes));
                add(&class.decl.name, Writes { runs: [of.name.clone()].into(), ..Writes::default() });
            }
        }
        all
    }

    pub fn is_given_again(&self, at: usize) -> bool {
        let unit = &self.units[self.values[at].unit];
        let value = &unit.found.values[self.values[at].at];
        let is_inside = |stmt: &&ast::Stmt| matches!(stmt.kind, StmtKind::Function(_) | StmtKind::Class(_));
        let mut inside = unit.module.body.iter().filter(is_inside);
        value.changes
            && inside.any(|stmt| stored(&unit.module.exprs, std::slice::from_ref(stmt)).contains(&value.name))
    }

    pub(crate) fn gives_of(&mut self, func: FuncId) -> Option<Arc<BTreeSet<Name>>> {
        let writes = self.writes_of(func);
        (!writes.any).then(|| Arc::new(writes.names.clone()))
    }

    fn writes_of(&mut self, func: FuncId) -> Arc<Writes> {
        if !self.func(func).scope.in_program() {
            return Arc::new(Writes { any: true, ..Writes::default() });
        }
        let name = match self.func(func).home.filter(|_| self.func(func).makes()) {
            Some(home) => self.class_decls[home].decl.name.clone(),
            None => self.func(func).name.clone(),
        };
        if let Some(known) = self.written.get(&name) {
            return known.clone();
        }
        if self.reach.is_none() {
            self.reach = Some(self.written_by_each());
        }
        let mut whole = Writes::default();
        let mut left = vec![name.clone(), Name::from("")];
        while let (Some(one), Some(reach)) = (left.pop(), &self.reach) {
            if !whole.runs.insert(one.clone()) {
                continue;
            }
            if let Some(found) = reach.get(&one) {
                whole.names.extend(found.names.iter().cloned());
                whole.any |= found.any;
                left.extend(found.runs.iter().cloned());
            }
            whole.any |= one == name && !reach.contains_key(&name);
        }
        let whole = Arc::new(whole);
        self.written.insert(name, whole.clone());
        whole
    }

    pub fn keeps_known(&mut self, known: &mut Narrowed, func: FuncId) {
        let writes = self.writes_of(func);
        known.retain(|spot, _| {
            let is_changed = match spot.start {
                Start::Global(at) => {
                    let value = &self.values[at];
                    writes.names.contains(&self.units[value.unit].found.values[value.at].name)
                }
                Start::Local(_) => false,
            };
            !writes.any && !is_changed && spot.fields.iter().all(|field| !writes.names.contains(field))
        });
    }
}
