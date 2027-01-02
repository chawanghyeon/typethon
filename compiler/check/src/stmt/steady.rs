use types::syntax::Name;
use types::syntax::diagnostics::Span;
use types::{ExprId, ExprKind, FuncId, Type};

use crate::Checked;
use crate::context::FnCx;
use declare::kind::narrow::Spot;

const STEADY: &str = "steady";
const CALLED: &str = "()";
const STILL_TOLD: &str = "still_told";

fn is_steady(spot: &Spot) -> bool {
    spot.fields.iter().any(|name| name.ends_with(CALLED))
}

impl FnCx<'_, '_> {
    fn steady_name(&self, func: FuncId) -> Option<Name> {
        let func = self.world.func(func);
        let exprs = &self.world.units[func.scope.unit].module.exprs;
        let is_told = self.scope.in_program() && !func.scope.in_program() && func.has(exprs, STEADY);
        is_told.then(|| format!("{}{CALLED}", func.name).into())
    }

    pub(super) fn steady_spot(&self, func: FuncId, args: &[ExprId]) -> Option<Spot> {
        let (name, [own]) = (self.steady_name(func)?, args) else {
            return None;
        };
        let mut spot = self.spot(*own)?;
        spot.fields.push(name);
        Some(spot)
    }

    pub(crate) fn steady_read(&mut self, made: ExprId, span: Span) -> Checked<ExprId> {
        let ExprKind::Call(func, args) = &self.tree[made].kind else {
            return Ok(made);
        };
        let told = self.steady_spot(*func, args).and_then(|spot| self.narrowed.get(&spot)).cloned();
        let some = self.of(made).without(|one| *one == Type::None);
        match told.filter(|told| *told == some) {
            Some(told) => {
                let still = self.world.library_called(STILL_TOLD, vec![told.clone()])?;
                let result = self.result_of(still, span)?;
                Ok(self.add(ExprKind::Call(still, vec![made]), result, span))
            }
            None => Ok(made),
        }
    }

    pub(super) fn forget_steady_here(&mut self) {
        self.narrowed.retain(|spot, _| !is_steady(spot));
    }

    pub(crate) fn forget_steady_of(&mut self, func: FuncId, args: &[ExprId]) {
        if !self.narrowed.keys().any(is_steady) || self.steady_name(func).is_some() {
            return;
        }
        let given: Vec<_> = args.iter().filter_map(|arg| self.tree[*arg].of.class()).collect();
        self.everywhere(|cx| {
            let known = std::mem::take(&mut cx.narrowed);
            let is_kept = |spot: &Spot| {
                !is_steady(spot) || !cx.walked_to(spot).0.iter().any(|holder| given.contains(holder))
            };
            let kept = known.into_iter().filter(|(spot, _)| is_kept(spot)).collect();
            cx.narrowed = kept;
        });
    }
}
