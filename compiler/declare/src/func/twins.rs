use resolve::Bound;
use types::syntax::{ExprKind, Function, Name, StmtKind};
use types::{ClassId, FuncId, Type};

use crate::func::funcs::Scope;
use crate::func::infer::Binding;
use crate::kind::kinds;
use crate::world::World;

type Vars = Vec<(Name, Type)>;

impl<'a> World<'a> {
    pub fn typed_twin(&mut self, func: FuncId, holder: Option<ClassId>, wanted: &Type) -> Option<FuncId> {
        let known = self.func(func);
        if known.scope.in_program() {
            return None;
        }
        let (unit, name) = (known.scope.unit, format!("{}__typed", known.name));
        let vars = known.scope.vars.clone();
        if known.home.is_some() {
            return self.method_twin(holder?, &name, wanted);
        }
        let Some(Bound::Function(at)) = self.units[unit].found.bound(&name).cloned() else {
            return None;
        };
        let decl = self.units[unit].found.functions[at].0;
        let told = self.told_by_result((unit, decl), vars, wanted)?;
        self.instance(unit, at, told.into_iter().map(|(_, kind)| kind).collect()).ok()
    }

    fn method_twin(&mut self, holder: ClassId, name: &str, wanted: &Type) -> Option<FuncId> {
        let (home, at) = self.find_method(holder, name)?;
        let StmtKind::Function(decl) = &self.class_decls[home].decl.body[at].kind else {
            return None;
        };
        let scope = self.scope_for(holder, home);
        let own = self.method_vars(&scope, decl);
        let told = self.told_by_result((scope.unit, decl), scope.vars, wanted)?;
        let told = told.into_iter().filter(|(name, _)| own.contains(name)).map(|(_, kind)| kind);
        self.method_at(holder, (home, at), told.collect()).ok()
    }

    fn told_by_result(
        &mut self,
        (unit, decl): (usize, &'a Function),
        known: Vars,
        wanted: &Type,
    ) -> Option<Vars> {
        let names = self.vars_of(unit, decl);
        let mut binding = Binding { unit, found: vec![None; names.len()], vars: &names };
        binding.bind(self, decl.result?, wanted);
        let told = names.iter().zip(binding.found).map(|(name, found)| {
            let given = known.iter().find(|(known, _)| known == name).map(|(_, kind)| kind.clone());
            Some((name.clone(), given.or(found)?))
        });
        let told: Vars = told.collect::<Option<_>>()?;
        let scope = Scope { unit, vars: [known, told.clone()].concat(), own: None };
        for var in &decl.vars {
            let Some(bound) = var.bound else { continue };
            if matches!(self.units[unit].module.exprs[bound].kind, ExprKind::Tuple(_)) {
                continue;
            }
            let bound = kinds::annotated(self, &scope, bound).ok()?;
            let (_, kind) = told.iter().find(|(name, _)| *name == var.name)?;
            if !self.fits(kind, &bound) {
                return None;
            }
        }
        Some(told)
    }
}
