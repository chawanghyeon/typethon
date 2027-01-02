use types::syntax::diagnostics::{Code, Fix, Span};
use types::syntax::{self as ast, ExprKind as Ast, Literal, Many, Name};
use types::{ClassId, ExprId, StmtKind, Type};

use crate::call::args::Sent;
use crate::call::infer::Maker;
use crate::context::FnCx;
use crate::{Checked, Failed};
use declare::func::funcs::has;
use declare::func::infer::Binding;
use declare::name::names::classes;
use declare::world::in_program;

type Told = (Vec<Type>, Vec<Option<ExprId>>);

impl FnCx<'_, '_> {
    pub(crate) fn args_of_class(&mut self, decl: usize, call: &ast::Call, span: Span) -> Checked<Told> {
        let vars = self.world.class_vars(decl);
        let class = &self.world.class_decls[decl];
        let unit = class.unit;
        if let Some((_, init, _)) = class.method("__init__") {
            let has_usual = class.decl.vars.iter().all(|var| var.default.is_some());
            let (args, made) = self.inferred(
                Maker {
                    unit,
                    decl: init,
                    skipped: 1,
                    of: None,
                    may_open: !in_program(unit) || has_usual,
                    known: Vec::new(),
                },
                &vars,
                call,
                span,
            )?;
            return Ok((self.world.filled_in(decl, args)?, made));
        }
        if let Some(like) = self.world.made_like(decl) {
            return self.inferred(
                Maker { unit, decl: &like, skipped: 0, of: Some(decl), may_open: false, known: Vec::new() },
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
            Maker { unit, decl: method, skipped, of: None, may_open: false, known: Vec::new() },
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
        declare::kind::kinds::annotated(self.world, &scope, id).ok()?.class()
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
