use types::syntax::diagnostics::{Code, Edit, Fix, Span, small};
use types::syntax::{self as ast, ExprKind as Ast};
use types::{ExprId, Type};

use crate::Checked;
use crate::context::FnCx;
use crate::data::word;
use crate::names::classes;
use crate::world::World;

const KINDS: &str = "int, float, bool, str, bytes, a number, id, date or time of the standard library, or a list or tuple of them";
const KEY_OF_ITEM: &str = "give `key=` a function that returns a number or a text of each item";
const BY_FIRST: &str = "key=lambda item: item[0]";

impl World<'_> {
    fn has_order(&self, of: &Type) -> bool {
        match of.plain() {
            Type::Int | Type::Float | Type::Bool | Type::Str | Type::Unknown | Type::Never => true,
            Type::Tuple(all) => all.iter().all(|one| self.has_order(one)),
            Type::Union(all) => all.iter().all(Type::is_number),
            Type::Lent(inner) | Type::To(inner) => self.has_order(inner),
            Type::Class(class, _) => {
                let held = ["list", "tuple"].iter().find_map(|name| self.args_as(of, name));
                let has = |name: &str| self.find_method(*class, name).is_some();
                match held {
                    Some(held) => held.iter().all(|one| self.has_order(one)),
                    None => {
                        !self.is_any(of) && (has("__lt__") || has("__gt__") || self.order_home(of).is_some())
                    }
                }
            }
            _ => false,
        }
    }
}

impl FnCx<'_, '_> {
    fn held_in_list(&self, list: ExprId) -> Option<Type> {
        self.world.args_as(&self.of(list), classes::LIST).and_then(|held| held.first().cloned())
    }

    pub(crate) fn given_last(&self, call: &ast::Call, span: Span, more: &str) -> Vec<Edit> {
        let given = call.args.iter().copied().chain(call.keywords.iter().map(|one| one.value));
        let Some(last) = given.map(|id| self.exprs[id].span).max_by_key(|one| one.end) else {
            return vec![Edit {
                span: Span { start: span.end - 1, end: span.end - 1, ..span },
                text: more.into(),
            }];
        };
        if last.end == span.end {
            let close = Edit { span: last.at_end(), text: format!(", {more})") };
            return vec![Edit { span: last.at_start(), text: "(".to_owned() }, close];
        }
        let after = self.world.input.sources.text(Span { start: last.end, ..span });
        let (mut at, mut is_comma, mut in_comment) = (0, false, false);
        for (place, letter) in after.char_indices().take_while(|(place, _)| place + 1 < after.len()) {
            in_comment = letter == '#' || in_comment && letter != '\n';
            if !in_comment && matches!(letter, ')' | ',') {
                (at, is_comma) = (place + 1, letter == ',');
            }
        }
        let start = last.end + small(at);
        let text = if is_comma { format!(" {more}") } else { format!(", {more}") };
        vec![Edit { span: Span { start, end: start, ..span }, text }]
    }

    fn pairs_read(&self, id: ast::ExprId) -> Option<ast::ExprId> {
        match &self.exprs[id].kind {
            Ast::Call(call) => match &self.exprs[call.callee].kind {
                Ast::Attribute(of, name) if &**name == "items" && call.args.is_empty() => Some(*of),
                _ => None,
            },
            Ast::Many { made, over, .. } => {
                let [only] = over.as_slice() else { return None };
                let (Ast::Tuple(made), Ast::Tuple(bound)) =
                    (&self.exprs[*made].kind, &self.exprs[only.target].kind)
                else {
                    return None;
                };
                let first = self.exprs[*made.first()?].name()?;
                let is_kept = self.exprs[*bound.first()?].name() == Some(first);
                self.pairs_read(only.items).filter(|_| is_kept)
            }
            _ => None,
        }
    }

    fn by_first(&self, held: &Type, call: &ast::Call, span: Span) -> Option<Fix> {
        let first = self.world.sides_of(held)?.first().cloned()?;
        let is_read = call.args.first().is_some_and(|id| self.pairs_read(*id).is_some());
        if !is_read || word(call, "key").is_some() || !self.world.has_order(&first) {
            return None;
        }
        let text = format!("the keys differ, so CPython compares only them: `{BY_FIRST}`");
        Some(Fix::safe(text, self.given_last(call, span, BY_FIRST)))
    }

    pub(crate) fn must_order(
        &mut self,
        list: ExprId,
        (what, call): (&str, &ast::Call),
        span: Span,
    ) -> Checked<()> {
        let Some(held) = self.held_in_list(list).filter(|held| !self.world.has_order(held)) else {
            return Ok(());
        };
        let of = self.of(list);
        let text =
            format!("`{what}` orders items that are {KINDS}, and objects of a class with `__lt__`; got {of}");
        let fix = self.by_first(&held, call, span).unwrap_or_else(|| Fix::help(KEY_OF_ITEM));
        self.fail_with(Code::InvalidArgumentType, span, text, fix)
    }

    pub(crate) fn must_order_keys(&mut self, keys: ExprId, key: ast::ExprId) -> Checked<()> {
        let Some(held) = self.held_in_list(keys).filter(|held| !self.world.has_order(held)) else {
            return Ok(());
        };
        let text = format!("a key must give {KINDS}, or an object of a class with `__lt__`; got {held}");
        let help =
            Fix::help("let the key give a number or a text, as `int(...)` or `str(...)` of what it reads");
        self.fail_with(Code::InvalidArgumentType, self.exprs[key].span, text, help)
    }

    pub(crate) fn told_at(&self, items: ast::ExprId, span: Span) -> Span {
        if matches!(self.exprs[items].kind, Ast::Many { .. }) { self.exprs[items].span } else { span }
    }

    pub(crate) fn must_add(&mut self, of: &Type, items: ast::ExprId, span: Span) -> Checked<()> {
        if !self.world.is_any(of) {
            return Ok(());
        }
        let text = format!("`sum` takes int or float items, got {of}");
        let help =
            Fix::help("say what each item is, as `int(...)` of it, or read the list as a typed variable");
        self.fail_with(Code::InvalidArgumentType, self.told_at(items, span), text, help)
    }

    pub(crate) fn must_have_best(&mut self, list: ExprId, name: &str, span: Span) -> Checked<()> {
        let Some(held) = self.held_in_list(list).filter(|held| !self.world.has_order(held)) else {
            return Ok(());
        };
        let text = format!("`{name}` without `key=` takes items that are {KINDS}; got {held}");
        let help = format!("{KEY_OF_ITEM}, or keep the best item in a loop");
        self.fail_with(Code::InvalidArgumentType, span, text, Fix::help(help))
    }
}
