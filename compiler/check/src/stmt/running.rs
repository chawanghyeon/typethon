use types::syntax::diagnostics::{Code, Fix, Span};
use types::syntax::{self as ast, Binary, Compare, ExprKind as Ast, Shown};
use types::{ExprId, ExprKind, Stmt, StmtKind, Type};

use crate::context::FnCx;
use crate::expr::templates::{Filling, Kept};
use crate::{Checked, Failed};
use declare::name::names::{classes, functions, methods};

const NOT_A_MAPPING: &str = "format requires a mapping";

const NOT_BY_TEXT: &str = "list indices must be integers or slices, not str";

#[derive(Default)]
struct Values {
    kept: Kept,
    fixed: Vec<ExprId>,
    words: Vec<(String, ExprId)>,
    items: Option<ExprId>,
    table: Option<ExprId>,
}

struct Walk {
    class: &'static str,
    args: Vec<ExprId>,
    key: &'static str,
    span: Span,
}

type Put<'c, 'w, 'a> = &'c mut dyn FnMut(&mut FnCx<'w, 'a>, ExprId, ExprId) -> Checked<ExprId>;

impl<'w, 'a> FnCx<'w, 'a> {
    fn read_in(&mut self, walk: ExprId, name: &str, span: Span) -> Checked<ExprId> {
        let class = self.of(walk).class().ok_or(Failed)?;
        let mut fields = self.world.classes[class].fields.iter().enumerate();
        let (at, kind) = fields
            .find(|(_, field)| *field.name == *name)
            .map(|(at, field)| (at, field.kind.clone()))
            .ok_or(Failed)?;
        Ok(self.add(ExprKind::Field(walk, at), kind, span))
    }

    fn spread_values(&mut self, id: ast::ExprId, values: &mut Values) -> Checked<()> {
        let read = self.put_by(id, &mut values.kept)?;
        self.values_of(read, values).map(|_| ())
    }

    fn values_of(&mut self, read: ExprId, values: &mut Values) -> Checked<bool> {
        let (of, span) = (self.of(read), self.tree[read].span);
        if let Some(sides) = self.world.sides_of(&of) {
            for (at, kind) in sides.into_iter().enumerate() {
                values.fixed.push(self.add(ExprKind::Field(read, at), kind, span));
            }
            return Ok(true);
        }
        let is_row = self.world.many_of(&of).is_some() || self.world.args_as(&of, classes::LIST).is_some();
        if is_row {
            values.items = Some(read);
        }
        Ok(is_row)
    }

    fn values_given(&mut self, call: &ast::Call, span: Span) -> Checked<Values> {
        let mut values = Values::default();
        for id in &call.args {
            match self.exprs[*id].kind {
                Ast::Star(of) if call.args.len() == 1 => self.spread_values(of, &mut values)?,
                Ast::Star(_) => {
                    let text = "a template read while the program runs takes one `*` or the values, and one `**` or the names";
                    let fix = Fix::help("put every value in one list, or in one dict");
                    return self.fail_with(Code::InvalidArguments, span, text, fix);
                }
                _ => {
                    let value = self.put_by(*id, &mut values.kept)?;
                    values.fixed.push(value);
                }
            }
        }
        for word in &call.keywords {
            let value = self.put_by(word.value, &mut values.kept)?;
            match &word.name {
                Some(name) => values.words.push((name.to_string(), value)),
                None => values.table = Some(value),
            }
        }
        Ok(values)
    }

    fn count_of(&mut self, values: &Values, span: Span) -> Checked<ExprId> {
        let Some(items) = values.items else {
            let count = i64::try_from(values.fixed.len()).unwrap_or(0);
            return Ok(self.literal_int(count, span));
        };
        self.part_of(items, "__len__", Vec::new(), span)
    }

    pub(crate) fn formatted_while_running(
        &mut self,
        text: ExprId,
        name: &str,
        call: &ast::Call,
        span: Span,
    ) -> Checked<ExprId> {
        let mut kept = Kept::new();
        let (local, read) = self.lent(text);
        kept.push((local, text));
        let (mut values, count) = match (name, call.args.as_slice()) {
            ("format_map", [table]) => {
                let mut values = Values::default();
                values.table = Some(self.put_by(*table, &mut values.kept)?);
                (values, self.literal_int(-1, span))
            }
            _ => {
                let values = self.values_given(call, span)?;
                let count = self.count_of(&values, span)?;
                (values, count)
            }
        };
        kept.append(&mut values.kept);
        let walk = Walk { class: "Template", args: vec![read, count], key: "name", span };
        let whole = self.walked(walk, &values, &mut |cx, walk, value| cx.field_put(walk, value, span))?;
        Ok(self.after_all(kept, whole, span))
    }

    fn walked(&mut self, walk: Walk, values: &Values, put: Put<'_, 'w, 'a>) -> Checked<ExprId> {
        let span = walk.span;
        let decl = self.world.library_class(walk.class).ok_or(Failed)?;
        let made = self.made_object(decl, walk.args, span)?;
        let local = self.hidden(self.of(made), span);
        let read = self.add(ExprKind::Local(local), self.of(made), span);
        let mut whole = self.part_of(read, methods::MISSING, Vec::new(), span)?;
        if let Some(items) = values.items {
            let at = self.read_in(read, "slot", span)?;
            let item = self.item_at(items, at, span)?;
            let put = put(self, read, item)?;
            whole = self.chosen_at(read, None, (put, whole), span)?;
        }
        for (at, value) in values.fixed.iter().enumerate().rev() {
            let put = put(self, read, *value)?;
            whole = self.chosen_at(read, Some(at), (put, whole), span)?;
        }
        let mut named = self.part_of(read, methods::MISSING, Vec::new(), span)?;
        if let Some(table) = values.table {
            let key = self.read_in(read, walk.key, span)?;
            let item = self.item_at(table, key, span)?;
            named = put(self, read, item)?;
        }
        for (word, value) in values.words.iter().rev() {
            let put = put(self, read, *value)?;
            let (key, word) = (self.read_in(read, walk.key, span)?, self.text_literal(word, span));
            let is = self.library(functions::SAME_TEXT, vec![key, word], span)?;
            named = self.add(ExprKind::Choice(is, put, named), Type::None, span);
        }
        let is_named = self.part_of(read, methods::IS_NAMED, Vec::new(), span)?;
        let whole = self.add(ExprKind::Choice(is_named, named, whole), Type::None, span);
        let next = self.part_of(read, methods::NEXT, Vec::new(), span)?;
        let each = vec![Stmt { kind: StmtKind::Expr(whole), span }];
        let body = vec![StmtKind::Set(local, made), StmtKind::While(next, each, Vec::new())];
        self.made_text(read, body, span)
    }

    fn chosen_at(
        &mut self,
        walk: ExprId,
        at: Option<usize>,
        (put, rest): (ExprId, ExprId),
        span: Span,
    ) -> Checked<ExprId> {
        let slot = self.read_in(walk, "slot", span)?;
        let place = self.literal_int(at.and_then(|at| i64::try_from(at).ok()).unwrap_or(0), span);
        let how = if at.is_some() { Compare::Eq } else { Compare::MoreEq };
        let is = self.add(ExprKind::Compare(how, slot, place), Type::Bool, span);
        Ok(self.add(ExprKind::Choice(is, put, rest), Type::None, span))
    }

    fn is_letter(&mut self, walk: ExprId, name: &str, letter: char, span: Span) -> Checked<ExprId> {
        let (how, code) =
            (self.read_in(walk, name, span)?, self.literal_int(i64::from(u32::from(letter)), span));
        Ok(self.add(ExprKind::Compare(Compare::Eq, how, code), Type::Bool, span))
    }

    fn text_by(&mut self, (walk, name): (ExprId, &str), value: ExprId, span: Span) -> Checked<ExprId> {
        let (plain, shown) = (self.shown_text(value, span)?, self.repr_text(value, span)?);
        let ascii = self.ascii(value, span)?;
        let (is_plain, is_ascii) =
            (self.is_letter(walk, name, 's', span)?, self.is_letter(walk, name, 'a', span)?);
        let shown = self.add(ExprKind::Choice(is_ascii, ascii, shown), Type::Str, span);
        Ok(self.add(ExprKind::Choice(is_plain, plain, shown), Type::Str, span))
    }

    fn field_put(&mut self, walk: ExprId, value: ExprId, span: Span) -> Checked<ExprId> {
        let value = self.args_shown(value, span)?.unwrap_or(value);
        let text = self.by_member(value, span, |cx, value| {
            let spec = cx.read_in(walk, "spec", span)?;
            let (_, maker, start) = cx.maker(span)?;
            let of = cx.of(value);
            let is_known = matches!(of, Type::Int | Type::Float | Type::Bool | Type::Str);
            let direct = if is_known || cx.method_of(value, "__format__").is_some() {
                let put = cx.specified((value, Shown::Plain), spec, maker, span)?;
                cx.made_text(maker, vec![start, StmtKind::Expr(put)], span)?
            } else {
                let name = cx.type_name(value, span)?;
                let refused = cx.part_of(walk, methods::REFUSE, vec![name], span)?;
                let text = cx.shown_text(value, span)?;
                cx.library(functions::STR_ADD, vec![refused, text], span)?
            };
            let shown = cx.text_by((walk, "how"), value, span)?;
            let (_, maker, start) = cx.maker(span)?;
            let spec = cx.read_in(walk, "spec", span)?;
            let put = cx.library(functions::FORMAT_STR, vec![maker, shown, spec], span)?;
            let shown = cx.made_text(maker, vec![start, StmtKind::Expr(put)], span)?;
            let is_plain = cx.is_letter(walk, "how", '\0', span)?;
            Ok(cx.add(ExprKind::Choice(is_plain, direct, shown), Type::Str, span))
        })?;
        self.part_of(walk, methods::PUT, vec![text], span)
    }

    pub(crate) fn percented_while_running(
        &mut self,
        text: ExprId,
        filling: &Filling,
        span: Span,
    ) -> Checked<(Kept, ExprId)> {
        let mut kept = Kept::new();
        let (local, read) = self.lent(text);
        kept.push((local, text));
        let mut values = Values::default();
        let (mut refusal, mut is_table) = (NOT_A_MAPPING, false);
        if let Filling::Row(all) = filling {
            values.fixed = self.all(all, |cx, id| cx.put_by(id, &mut values.kept))?;
        } else if let Filling::One(given) = filling {
            let whole = self.put_by(*given, &mut values.kept)?;
            let of = self.of(whole);
            let is_list = self.world.args_as(&of, classes::LIST).is_some();
            if is_list || !self.values_of(whole, &mut values)? {
                values.fixed.push(whole);
            }
            is_table = is_list || self.world.args_as(&of, classes::DICT).is_some();
            if self.world.args_as(&of, classes::DICT).is_some_and(|args| args.first() == Some(&Type::Str)) {
                (values.table, refusal) = (Some(whole), "");
            } else if is_table {
                refusal = NOT_BY_TEXT;
            }
        }
        kept.append(&mut values.kept);
        let count = self.count_of(&values, span)?;
        let (refusal, is_table) = (self.text_literal(refusal, span), self.truth_of(is_table, span));
        let args = vec![read, count, refusal, is_table];
        let walk = Walk { class: "Marks", args, key: "key", span };
        let whole = self.walked(walk, &values, &mut |cx, walk, value| cx.mark_put(walk, value, span))?;
        Ok((kept, whole))
    }

    fn mark_put(&mut self, walk: ExprId, value: ExprId, span: Span) -> Checked<ExprId> {
        let value = self.args_shown(value, span)?.unwrap_or(value);
        self.by_member(value, span, |cx, value| {
            if cx.world.is_any(&cx.of(value)) {
                return cx.library(functions::ANY_MARKED, vec![walk, value], span);
            }
            let text = cx.text_by((walk, "kind"), value, span)?;
            let text = cx.part_of(walk, methods::PUT_TEXT, vec![text], span)?;
            let plain = cx.plain(value)?;
            let number = match cx.of(plain) {
                Type::Int => cx.part_of(walk, methods::PUT_INT, vec![plain], span)?,
                Type::Bool => {
                    let plain = cx.add(ExprKind::Convert(plain), Type::Int, span);
                    cx.part_of(walk, methods::PUT_INT, vec![plain], span)?
                }
                Type::Float => cx.part_of(walk, methods::PUT_FLOAT, vec![plain], span)?,
                Type::Str => cx.part_of(walk, methods::PUT_STR, vec![plain], span)?,
                _ => {
                    let name = cx.type_name(value, span)?;
                    cx.part_of(walk, methods::REFUSE, vec![name], span)?
                }
            };
            let is_text = cx.part_of(walk, methods::IS_TEXT, Vec::new(), span)?;
            Ok(cx.add(ExprKind::Choice(is_text, text, number), Type::None, span))
        })
    }

    pub(crate) fn is_text(&self, made: ExprId) -> bool {
        self.world.erased(&self.of(made)) == Type::Str
    }

    pub(crate) fn percent_of(
        &mut self,
        op: Binary,
        left: ExprId,
        right: ast::ExprId,
        span: Span,
    ) -> Checked<Option<ExprId>> {
        if op != Binary::Mod || !self.is_text(left) {
            return Ok(None);
        }
        let (kept, whole) = self.percented_while_running(left, &Filling::of(self.exprs, right), span)?;
        Ok(Some(self.after_all(kept, whole, span)))
    }
}
