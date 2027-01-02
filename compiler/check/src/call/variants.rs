use resolve::Bound;
use types::syntax::diagnostics::{Code, Fix, Span};
use types::syntax::{self as ast, ExprKind as Ast};
use types::{ExprId, Type};

use crate::Checked;
use crate::call::args::Sent;
use crate::context::FnCx;
use declare::func::funcs::has;
use declare::world::in_program;

impl FnCx<'_, '_> {
    pub(super) fn variant(
        &self,
        (unit, at): (usize, usize),
        call: &ast::Call,
        is_only: bool,
    ) -> Option<usize> {
        let found = &self.world.units[unit].found;
        let name = &found.functions[at].0.name;
        let is_star = |arg: &ast::ExprId| matches!(self.exprs[*arg].kind, Ast::Star(_));
        let is_plain = call.keywords.is_empty() && !call.args.iter().any(is_star);
        let only = is_only.then(|| format!("{name}__only"));
        let last = if is_only { "_only" } else { "" };
        let count = is_plain.then(|| format!("{name}__{}{last}", call.args.len()));
        let words = call.keywords.iter().filter_map(|word| word.name.as_ref());
        let mut known = words
            .map(|word| format!("{name}__{word}"))
            .chain(count)
            .chain(only)
            .filter(|_| !in_program(unit));
        known.find_map(|name| match found.bound(&name) {
            Some(Bound::Function(at)) => Some(*at),
            _ => None,
        })
    }

    pub(super) fn read_whole(
        &mut self,
        (unit, at): (usize, usize),
        call: &ast::Call,
        is_only: bool,
        span: Span,
    ) -> Checked<()> {
        if is_only || !self.is_marked((unit, at), "waits_only") {
            return Ok(());
        }
        let runner = self.world.text(self.scope.unit, call.callee);
        let text = format!(
            "`{runner}(..., return_exceptions=True)` gives a list that holds results and exceptions, which has no one type"
        );
        let help = format!(
            "await each task in a `try`; where nothing reads the results, write the `await {runner}(...)` as a statement of its own, which only waits"
        );
        self.fail_with(Code::InvalidAsync, span, text, Fix::help(help))
    }

    pub(super) fn by_variant(
        &mut self,
        (unit, base, at): (usize, usize, usize),
        (call, is_unpacked): (&ast::Call, bool),
        wanted: Option<&Type>,
        span: Span,
    ) -> Checked<ExprId> {
        let (decl, _) = self.world.units[unit].found.functions[at];
        let (args, made) = self.told_args((unit, decl), call, wanted, span)?;
        let is_same = args.len() > 1 && args.windows(2).all(|pair| pair[0] == pair[1]);
        if !is_same && !is_unpacked && self.is_marked((unit, at), "unpacked") {
            return self.no_mixed_results(call.callee, &args, span);
        }
        let id = if is_same {
            self.world.instance(unit, base, args[..1].to_vec())?
        } else {
            self.world.instance(unit, at, args)?
        };
        self.invoke(id, Sent { own: None, call, made }, span)
    }

    fn is_marked(&self, (unit, at): (usize, usize), name: &str) -> bool {
        let of = &self.world.units[unit];
        self.scope.in_program() && has(&of.module.exprs, &of.found.functions[at].0.decorators, name)
    }
}
