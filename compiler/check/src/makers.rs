use types::syntax::diagnostics::{Code, Fix, Span, large};
use types::syntax::{self as ast, ExprKind as Ast, Literal, Many, Name, Passing};
use types::{ClassId, ExprId, StmtKind, Type};

use crate::args::Sent;
use crate::context::FnCx;
use crate::data::{Data, Rule};
use crate::funcs::has;
use crate::infer::{Binding, Maker};
use crate::names::classes;
use crate::world::World;
use crate::{Checked, Failed};

type Told = (Vec<Type>, Vec<Option<ExprId>>);

impl World<'_> {
    fn made_like(&self, decl: usize) -> Option<ast::Function> {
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
    pub(crate) fn told_by_fields(&mut self, decl: usize, values: &[(Name, Type)]) -> Vec<Option<Type>> {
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

    pub(crate) fn class_below(&mut self, decl: usize, above: &Type) -> Option<Type> {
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

impl FnCx<'_, '_> {
    pub(crate) fn args_of_class(&mut self, decl: usize, call: &ast::Call, span: Span) -> Checked<Told> {
        let vars = self.world.class_vars(decl);
        let class = &self.world.class_decls[decl];
        let unit = class.unit;
        if let Some((_, init, _)) = class.method("__init__") {
            return self.inferred(
                Maker { unit, decl: init, skipped: 1, of: None, known: Vec::new() },
                &vars,
                call,
                span,
            );
        }
        if let Some(like) = self.world.made_like(decl) {
            return self.inferred(
                Maker { unit, decl: &like, skipped: 0, of: Some(decl), known: Vec::new() },
                &vars,
                call,
                span,
            );
        }
        for base in &class.decl.bases {
            let Some(above) = self.world.class_decl(unit, *base).filter(|above| *above != decl) else {
                continue;
            };
            let (args, made) = self.args_of_class(above, call, span)?;
            let of = self.world.class_type(above, args);
            let mut binding = Binding { unit, vars: &vars, found: vec![None; vars.len()] };
            binding.bind(self.world, *base, &of);
            let found: Option<Vec<Type>> = binding.found.into_iter().collect();
            return Ok((found.ok_or(Failed)?, made));
        }
        let text = format!("nothing here tells what `{}` of `{}` is", vars[0], class.decl.name);
        let fix = Fix::help(format!("write its type, as `{}[int](...)`", class.decl.name));
        self.fail_with(Code::InvalidCall, span, text, fix)
    }

    pub(crate) fn sent_to_generic(
        &mut self,
        decl: usize,
        name: &Name,
        (call, wanted): (&ast::Call, Option<&Type>),
        span: Span,
    ) -> Checked<ExprId> {
        if &**name == "fromkeys" && self.world.library_class(classes::DICT) == Some(decl) {
            return self.keyed_by(call, wanted, span);
        }
        let class = &self.world.class_decls[decl];
        let unit = class.unit;
        let exprs = &self.world.units[unit].module.exprs;
        let found = class.method(name).filter(|(_, method, _)| {
            ["staticmethod", "classmethod"].iter().any(|how| has(exprs, &method.decorators, how))
        });
        let Some((at, method, _)) = found else {
            let shown = class.decl.name.clone();
            let text =
                format!("no argument says what the types of `{shown}` are, which `{name}` is compiled for");
            let help = format!("name them, as `{shown}[int].{name}(...)`");
            return self.fail_with(Code::InvalidCall, span, text, Fix::help(help));
        };
        let skipped = usize::from(has(exprs, &method.decorators, "classmethod"));
        let vars = self.world.vars_of(unit, method);
        self.wanted = wanted.cloned();
        let (args, made) = self.inferred(
            Maker { unit, decl: method, skipped, of: None, known: Vec::new() },
            &vars,
            call,
            span,
        )?;
        let known: Vec<(Name, Type)> = vars.into_iter().zip(args).collect();
        let own = self.world.class_vars(decl);
        let of = |name: &Name| known.iter().find(|(var, _)| var == name).map(|(_, kind)| kind.clone());
        let args = own.iter().map(|name| of(name).unwrap_or(Type::Never)).collect();
        let more = known.iter().filter(|(name, _)| !own.contains(name)).map(|(_, kind)| kind.clone());
        let more = more.collect();
        let class = self.world.class(decl, args);
        let func = self.world.method_at(class, (decl, at), more)?;
        self.invoke(func, Sent { own: None, call, made }, span)
    }

    pub(crate) fn class_written(&mut self, id: ast::ExprId) -> Option<ClassId> {
        let Ast::Subscript(of, _) = &self.exprs[id].kind else {
            return None;
        };
        let Ast::Name(name) = &self.exprs[*of].kind else {
            return None;
        };
        self.class_value(name)?;
        let scope = self.scope.clone();
        crate::kinds::annotated(self.world, &scope, id).ok()?.class()
    }

    fn keyed_by(&mut self, call: &ast::Call, wanted: Option<&Type>, span: Span) -> Checked<ExprId> {
        let (keys, value) = match call.args.as_slice() {
            [keys] => (*keys, None),
            [keys, value] => (*keys, Some(*value)),
            _ => return self.miscounted("fromkeys", call.args.len(), span),
        };
        let mut step = self.steps_over(keys, span)?;
        let mut body = step.starts();
        let held = self.held_by(wanted, classes::DICT);
        let value = match value {
            Some(value) => self.expected(value, held.get(1))?,
            None => self.literal(&Literal::None, span)?,
        };
        let of = self.of(value);
        if !self.world.classes.is_shared(&of) {
            let shown = self.world.input.sources.text(span).to_owned();
            let text = format!("`{shown}` stores the same object under every key in CPython");
            let fix = Fix::help("make one for each key: `{key: ... for key in keys}`");
            return self.fail_with(Code::SharedReference, span, text, fix);
        }
        let (local, read) = self.kept(value);
        body.push(StmtKind::Set(local, value));
        let made = self.filled(Many::Dict, vec![step.beside(read)], held, span)?;
        Ok(self.blocked(body, made, span))
    }
}
