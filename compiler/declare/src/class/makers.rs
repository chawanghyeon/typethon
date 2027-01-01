use types::Type;
use types::syntax::diagnostics::large;
use types::syntax::{self as ast, ExprKind as Ast, Name, Passing};

use crate::class::data::{Data, Rule};
use crate::func::infer::Binding;
use crate::world::World;

impl World<'_> {
    pub fn made_like(&self, decl: usize) -> Option<ast::Function> {
        let class = &self.class_decls[decl];
        let exprs = &self.units[class.unit].module.exprs;
        let data = Data::of(exprs, class.decl)?;
        let mut params: Vec<ast::Param> = Vec::new();
        for home in self.lineage(decl).into_iter().rev() {
            let one = &self.class_decls[home];
            let exprs = &self.units[one.unit].module.exprs;
            for stmt in &one.decl.body {
                if let ast::StmtKind::Annotated { target, annotation, value } = &stmt.kind
                    && let Ast::Name(name) = &exprs[*target].kind
                {
                    let rule = Rule::new(exprs, one.unit, *value, data.by_name);
                    let passing = if rule.by_name { Passing::Keyword } else { Passing::Either };
                    let annotation = (home == decl).then_some(*annotation);
                    let default = rule.value.or(rule.factory);
                    params.retain(|known| known.name != *name);
                    if rule.is_given {
                        params.push(ast::Param {
                            name: name.clone(),
                            span: stmt.span,
                            passing,
                            annotation,
                            default,
                        });
                    }
                }
            }
        }
        params.sort_by_key(|param| param.passing == Passing::Keyword);
        Some(ast::Function {
            name: class.decl.name.clone(),
            signature_end: self.input.program.span.at_start(),
            params,
            result: None,
            body: Vec::new(),
            decorators: Vec::new(),
            vars: Vec::new(),
            is_async: false,
            gives_self: false,
        })
    }
}

impl World<'_> {
    pub fn told_by_fields(&mut self, decl: usize, values: &[(Name, Type)]) -> Vec<Option<Type>> {
        let vars = self.class_vars(decl);
        let class = &self.class_decls[decl];
        let (unit, bases) = (class.unit, class.decl.bases.clone());
        let mut binding = Binding { unit, vars: &vars, found: vec![None; vars.len()] };
        let exprs = &self.units[unit].module.exprs;
        for stmt in &class.decl.body {
            if let ast::StmtKind::Annotated { target, annotation, .. } = &stmt.kind
                && let Ast::Name(name) = &exprs[*target].kind
                && let Some((_, kind)) = values.iter().find(|(known, _)| known == name)
            {
                binding.bind(self, *annotation, kind);
            }
        }
        for base in bases {
            let Some(above) = self.class_decl(unit, base).filter(|above| *above != decl) else {
                continue;
            };
            let found: Option<Vec<Type>> = self.told_by_fields(above, values).into_iter().collect();
            if let Some(args) = found.filter(|args| !args.is_empty()) {
                let of = self.class_type(above, args);
                binding.bind(self, base, &of);
            }
        }
        binding.found
    }

    pub fn class_below(&mut self, decl: usize, above: &Type) -> Option<Type> {
        let known = self.infos[large(above.class()?.0)].decl;
        if known == decl {
            return Some(above.clone());
        }
        let vars = self.class_vars(decl);
        let (unit, bases) = (self.class_decls[decl].unit, self.class_decls[decl].decl.bases.clone());
        bases.into_iter().find_map(|base| {
            let home = self.class_decl(unit, base).filter(|home| *home != decl)?;
            let of = self.class_below(home, above)?;
            let mut binding = Binding { unit, vars: &vars, found: vec![None; vars.len()] };
            binding.bind(self, base, &of);
            let args = binding.found.into_iter().collect::<Option<Vec<_>>>()?;
            let made = self.class_type(decl, args);
            self.fits(&made, above).then_some(made)
        })
    }
}
