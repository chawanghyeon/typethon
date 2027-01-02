use resolve::Bound;
use types::syntax::diagnostics::{Code, Fix, Span};
use types::syntax::{self as ast, ExprKind as Ast};
use types::{ExprId, Type};

use crate::Checked;
use crate::call::args::Sent;
use crate::context::FnCx;
use declare::class::unset::is_named;
use declare::func::funcs::has;
use declare::func::owning::INOUT;
use declare::name::names::classes;
use declare::world::in_program;

const MADE: &str = "__made";

impl FnCx<'_, '_> {
    pub(super) fn variant(
        &self,
        (unit, at): (usize, usize),
        call: &ast::Call,
        is_only: bool,
    ) -> Option<usize> {
        let name = &self.world.units[unit].found.functions[at].0.name;
        self.variant_named((unit, name), call, is_only)
    }

    pub(super) fn usual_form(&self, (unit, name): (usize, &str)) -> Option<usize> {
        let found = &self.world.units[unit].found;
        [name, &format!("{name}{MADE}")].into_iter().find_map(|name| match found.bound(name) {
            Some(Bound::Function(at)) => Some(*at),
            _ => None,
        })
    }

    pub(super) fn variant_named(
        &self,
        (unit, name): (usize, &str),
        call: &ast::Call,
        is_only: bool,
    ) -> Option<usize> {
        let found = &self.world.units[unit].found;
        let is_star = |arg: &ast::ExprId| matches!(self.exprs[*arg].kind, Ast::Star(_));
        let is_plain = call.keywords.is_empty() && !call.args.iter().any(is_star);
        let only = is_only.then(|| format!("{name}__only"));
        let last = if is_only { "_only" } else { "" };
        let count = is_plain.then(|| format!("{name}__{}{last}", call.args.len()));
        let is_left = |word: &&ast::Name, value: ast::ExprId| {
            let Some(at) = self.usual_form((unit, name)) else { return false };
            let mut params = found.functions[at].0.params.iter();
            let Some(param) = params.find(|param| param.name == **word) else { return false };
            let exprs = &self.world.units[unit].module.exprs;
            match (&self.exprs[value].kind, param.default.map(|id| &exprs[id].kind)) {
                (Ast::Literal(ast::Literal::None), _) => true,
                (Ast::Literal(given), Some(Ast::Literal(usual))) => given == usual,
                _ => false,
            }
        };
        let params = self.usual_form((unit, name)).filter(|_| !call.args.iter().any(is_star));
        let params = params.map_or(&[][..], |at| &found.functions[at].0.params);
        let words = || {
            let named = call.keywords.iter().filter_map(|word| Some((word.name.as_ref()?, word.value)));
            let placed = params.iter().zip(&call.args);
            let is_form =
                |param: &ast::Param| param.default.is_some() && param.passing != ast::Passing::Keyword;
            let placed = placed.filter(move |(param, _)| is_form(param));
            let placed = placed.map(|(param, value)| (&param.name, *value));
            named.chain(placed).filter(|(word, value)| !is_left(word, *value))
        };
        let literal = |(word, value): (&ast::Name, ast::ExprId)| match &self.exprs[value].kind {
            Ast::Literal(ast::Literal::Str(text)) => Some(format!("{name}__{word}_{text}")),
            _ => None,
        };
        let mut known = words()
            .filter_map(literal)
            .chain(words().map(|(word, _)| format!("{name}__{}_{word}", call.args.len())))
            .chain(words().map(|(word, _)| format!("{name}__{word}")))
            .chain(count)
            .chain(only)
            .filter(|_| !in_program(unit));
        known.find_map(|name| match found.bound(&name).and_then(|_| self.world.bound(unit, &name)) {
            Some((home, Bound::Function(at))) if home == unit => Some(at),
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
        (call, is_only, is_unpacked): (&ast::Call, bool, bool),
        wanted: Option<&Type>,
        span: Span,
    ) -> Checked<ExprId> {
        let (decl, _) = self.world.units[unit].found.functions[at];
        let (args, made) = self.told_args((unit, decl), call, wanted, span)?;
        let is_joined = is_only || self.has_mark((unit, at), "unpacked");
        let is_same = is_joined && args.len() > 1 && args.windows(2).all(|pair| pair[0] == pair[1]);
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

    pub(super) fn lend_items(
        &self,
        (unit, decl): (usize, &ast::Function),
        args: &mut [Type],
        made: &[Option<ExprId>],
    ) {
        let exprs = &self.world.units[unit].module.exprs;
        let head = decl.result.and_then(|id| match &exprs[id].kind {
            Ast::Subscript(head, _) => exprs[*head].name(),
            _ => None,
        });
        if in_program(unit) || head.is_none_or(|head| !matches!(&**head, "Iterator" | classes::GENERATOR)) {
            return;
        }
        let given: Vec<Type> = made.iter().flatten().map(|value| self.of(*value)).collect();
        let is_held = |of: &Type| {
            let item = |got: &Type| self.world.args_as(got, classes::LIST)?.first().cloned();
            given.iter().any(|got| got == of || item(got).as_ref() == Some(of))
        };
        let changed = |name: &ast::Name| {
            decl.params.iter().filter_map(|param| param.annotation).any(|id| match exprs[id].kind {
                Ast::Subscript(of, inside) => {
                    is_named(exprs, of, INOUT) && exprs[inside].name() == Some(name)
                }
                _ => false,
            })
        };
        let vars = decl.vars.iter().map(|var| changed(&var.name));
        for (of, _) in args.iter_mut().zip(vars).filter(|(of, is_changed)| !is_changed && is_held(of)) {
            *of = self.world.lented(of);
        }
    }

    fn is_marked(&self, func: (usize, usize), name: &str) -> bool {
        self.scope.in_program() && self.has_mark(func, name)
    }

    pub(crate) fn has_mark(&self, (unit, at): (usize, usize), name: &str) -> bool {
        let of = &self.world.units[unit];
        has(&of.module.exprs, &of.found.functions[at].0.decorators, name)
    }
}
