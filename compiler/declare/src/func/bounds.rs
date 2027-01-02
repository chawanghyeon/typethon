use resolve::Bound;
use types::Type;
use types::syntax::diagnostics::{Code, Span};
use types::syntax::{ExprId, ExprKind, Name, TypeVar};

use crate::func::funcs::Scope;
use crate::func::lent::inside;
use crate::kind::kinds::annotated;
use crate::world::World;
use crate::{Checked, Failed};

const ITERATED: [&str; 2] = ["Iterable", "Iterator"];

struct Limits {
    written: Vec<ExprId>,
    is_choice: bool,
}

pub struct Outside {
    pub var: Name,
    pub text: String,
}

impl World<'_> {
    fn limits(&self, unit: usize, vars: &[TypeVar], name: &Name) -> Option<Limits> {
        let exprs = &self.units[unit].module.exprs;
        let is_form = |id: ExprId| {
            matches!(&exprs[id].kind, ExprKind::Subscript(of, _) if exprs[*of]
                .name()
                .and_then(|name| self.special(unit, name))
                .is_some_and(|form| ITERATED.contains(&&*form)))
        };
        if let Some(var) = vars.iter().find(|var| var.name == *name) {
            return var.bound.filter(|bound| !is_form(*bound)).map(|bound| match &exprs[bound].kind {
                ExprKind::Tuple(all) => Limits { written: all.clone(), is_choice: true },
                _ => Limits { written: vec![bound], is_choice: false },
            });
        }
        let Some(Bound::Var(made)) = self.units[unit].found.bound(name) else { return None };
        let ExprKind::Call(call) = &exprs[*made].kind else { return None };
        if let Some(bound) = call.keywords.iter().find(|word| word.name.as_deref() == Some("bound")) {
            return Some(Limits { written: vec![bound.value], is_choice: false });
        }
        let written = call.args.get(1..)?.to_vec();
        (!written.is_empty()).then_some(Limits { written, is_choice: true })
    }

    fn is_within(&mut self, got: &Type, wanted: &Type) -> bool {
        let counts_as =
            matches!((got, wanted), (Type::Bool, Type::Int | Type::Float) | (Type::Int, Type::Float));
        if counts_as || self.fits(got, wanted) {
            return true;
        }
        got.members().iter().all(|one| {
            wanted.members().iter().any(|above| {
                let fits_shape = |world: &mut Self| match (one.class(), above.class()) {
                    (Some(class), Some(protocol)) if world.classes[protocol].is_protocol => {
                        world.misfit(class, protocol).is_none()
                    }
                    _ => false,
                };
                self.fits(one, above) || fits_shape(self)
            })
        })
    }

    pub fn class_within_bounds(&mut self, decl: usize, args: &[Type], span: Span) -> Checked<()> {
        let told: Vec<_> = self.class_vars(decl).into_iter().zip(args.iter().cloned()).collect();
        let class = &self.class_decls[decl];
        let (unit, written) = (class.unit, class.decl);
        let Some(outside) = self.outside_bounds(unit, &written.vars, &told)? else {
            return Ok(());
        };
        let text = format!("`{}` of `{}` {}", outside.var, written.name, outside.text);
        self.error(Code::InvalidArgumentType, span, text);
        Err(Failed)
    }

    pub fn outside_bounds(
        &mut self,
        unit: usize,
        vars: &[TypeVar],
        told: &[(Name, Type)],
    ) -> Checked<Option<Outside>> {
        let scope = Scope { unit, vars: told.to_vec(), own: None };
        for (name, got) in told {
            let Some(limits) = self.limits(unit, vars, name).filter(|_| !got.is_unknown()) else { continue };
            let mut wanted = Vec::new();
            for id in limits.written {
                wanted.push(annotated(self, &scope, id)?);
            }
            let got = inside(got);
            let is_one = |one: &Type| wanted.iter().any(|above| self.is_within(one, above));
            if got.members().iter().all(is_one) || wanted.iter().any(|above| self.is_within(got, above)) {
                continue;
            }
            let shown: Vec<String> = wanted.iter().map(ToString::to_string).collect();
            let how = if limits.is_choice { "one of " } else { "" };
            let text = format!("must be {how}{}, got {got}", shown.join(", "));
            return Ok(Some(Outside { var: name.clone(), text }));
        }
        Ok(None)
    }
}
