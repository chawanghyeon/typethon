use types::syntax::diagnostics::{Code, Span, home_part, large, own_part};
use types::syntax::{self as ast, ExprKind as Ast, Name, Passing};
use types::{ClassId, ExprId, ExprKind, FuncId, ParamType, Start, Type};

use crate::context::FnCx;
use crate::expr::displays::Step;
use crate::expr::spreads::Unstarred;
use crate::{Checked, Failed};
use declare::class::data::{Rule, Shape};
use declare::name::names::{classes, functions};

pub(crate) enum Other {
    None,
    Start(Start),
    Rule(ClassId, Box<Rule>),
}

pub(crate) struct Wanted {
    name: Name,
    how: Passing,
    kind: Type,
    other: Other,
}

pub(crate) struct Aim {
    shown: String,
    params: Vec<Wanted>,
}

struct Table<'c> {
    read: ExprId,
    aim: &'c Aim,
    call: &'c ast::Call,
    id: ast::ExprId,
}

impl Table<'_> {
    fn is_written(&self, name: &str) -> bool {
        self.call.keywords.iter().any(|word| word.name.as_deref() == Some(name))
    }

    fn placed(&self) -> usize {
        let takes = |one: &&Wanted| matches!(one.how, Passing::Position | Passing::Either);
        self.aim.params.iter().take_while(takes).count().min(self.call.args.len())
    }

    fn open(&self) -> impl Iterator<Item = &Wanted> {
        let is_open = |one: &&Wanted| {
            !matches!(one.how, Passing::Rest | Passing::Named | Passing::Position)
                && !self.is_written(&one.name)
        };
        self.aim.params.iter().skip(self.placed()).filter(is_open)
    }

    fn takes_rest(&self) -> bool {
        self.aim.params.iter().any(|one| one.how == Passing::Named)
    }
}

fn joined<'n>(names: impl Iterator<Item = &'n Name>) -> String {
    names.map(|name| &**name).collect::<Vec<_>>().join(" ")
}

impl FnCx<'_, '_> {
    pub(super) fn aim_of(&self, id: FuncId, skipped: usize) -> Checked<Aim> {
        let func = self.world.func(id);
        let own = func.decl.map_or_else(|| func.name.clone(), |decl| decl.name.clone());
        let shown = match func.home {
            Some(home) => format!("{}.{own}", self.world.class_decls[home].decl.name),
            None => own.to_string(),
        };
        let wanted = |param: &ParamType| Wanted {
            name: param.name.clone(),
            how: param.passing,
            kind: param.kind.clone(),
            other: param.default.clone().map_or(Other::None, Other::Start),
        };
        let params = func.params.as_ref().ok_or(Failed)?;
        Ok(Aim { shown, params: params.iter().skip(skipped).map(wanted).collect() })
    }

    pub(crate) fn aim_of_fields(&self, class: ClassId, order: &[usize]) -> Aim {
        let Shape { fields, rules, .. } = self.world.shape_of(class);
        let name = &self.world.class_decls[self.world.infos[large(class.0)].decl].decl.name;
        let wanted = |at: &usize| Wanted {
            name: fields[*at].name.clone(),
            how: if rules[*at].by_name { Passing::Keyword } else { Passing::Either },
            kind: fields[*at].kind.clone(),
            other: if rules[*at].has_default() {
                Other::Rule(class, Box::new(rules[*at]))
            } else {
                Other::None
            },
        };
        let is_record = self.world.infos[large(class.0)].data.is_some_and(|data| data.is_record);
        let maker = if is_record { "__new__" } else { "__init__" };
        Aim { shown: format!("{name}.{maker}"), params: order.iter().map(wanted).collect() }
    }

    pub(crate) fn untabled(
        &mut self,
        call: &ast::Call,
        made: &[Option<ExprId>],
        aim: impl FnOnce(&Self) -> Checked<Aim>,
    ) -> Checked<Option<Unstarred>> {
        let ready = |at: usize| made.get(at).copied().flatten();
        let is_open = |at: usize| call.keywords[at].name.is_none() && ready(call.args.len() + at).is_none();
        let mut open = (0..call.keywords.len()).filter(|at| is_open(*at));
        let Some(at) = open.next() else {
            return Ok(None);
        };
        let id = call.keywords[at].value;
        let span = self.exprs[id].span;
        if open.next().is_some() {
            return self.unsupported("two `**` in one call", span);
        }
        let before = call.args.iter().chain(call.keywords[..at].iter().map(|word| &word.value));
        let is_fixed = matches!(&self.exprs[id].kind, Ast::Name(name) if self.names.contains_key(name));
        if !is_fixed && self.runs(id) && before.copied().any(|one| self.runs(one)) {
            return self.unsupported("a call before a `**` whose value that call may change", span);
        }
        let whole = self.table_given(id, span)?;
        let (local, read) = self.lent(whole);
        let aim = aim(self)?;
        let table = Table { read, aim: &aim, call, id };
        let check = self.table_checked(&table, span)?;
        let kept = vec![(local, whole), (self.kept(check).0, check)];
        let parts = self.table_parts(&table, span)?;
        let mut given: Vec<Option<ExprId>> = (0..call.args.len()).map(ready).collect();
        let mut keywords = Vec::new();
        for (number, word) in call.keywords.iter().enumerate() {
            if number == at {
                for (name, value) in &parts {
                    keywords.push(ast::Keyword { word: None, name: name.clone(), value: id, span });
                    given.push(Some(*value));
                }
                continue;
            }
            keywords.push(word.clone());
            given.push(ready(call.args.len() + number));
        }
        let call = ast::Call { callee: call.callee, args: call.args.clone(), keywords };
        Ok(Some((call, given, kept)))
    }

    fn table_given(&mut self, id: ast::ExprId, span: Span) -> Checked<ExprId> {
        let whole = self.expr(id)?;
        let whole = if self.world.is_any(&self.of(whole)) {
            let table = self.world.holds_any(classes::DICT)?;
            self.fitted(whole, &table).ok_or(Failed)?
        } else {
            whole
        };
        let of = self.of(whole);
        if self.world.args_as(&of, classes::DICT).is_some_and(|args| args.first() == Some(&Type::Str)) {
            return Ok(whole);
        }
        self.fail(Code::InvalidArgumentType, span, format!("`**` takes a dict with text keys, got {of}"))
    }

    fn table_checked(&mut self, table: &Table, span: Span) -> Checked<ExprId> {
        let placed = joined(table.aim.params.iter().take(table.placed()).map(|one| &one.name));
        let written = joined(table.call.keywords.iter().filter_map(|word| word.name.as_ref()));
        let known = joined(table.open().map(|one| &one.name));
        let lacks = |how: Passing| {
            let needed = |one: &&Wanted| one.how == how && matches!(one.other, Other::None);
            joined(table.open().filter(needed).map(|one| &one.name))
        };
        let (home, shown) = (home_part(&table.aim.shown), own_part(&table.aim.shown));
        let texts =
            [shown, home, &placed, &written, &known, &lacks(Passing::Either), &lacks(Passing::Keyword)];
        let mut args = vec![table.read];
        args.extend(texts.map(|text| self.text_literal(text, span)));
        args.push(self.truth_of(table.takes_rest(), span));
        let of = self.table_item(table.read)?;
        self.made_by(functions::CHECK_KEYWORDS, vec![of], args, span).ok_or(Failed)
    }

    fn table_item(&self, read: ExprId) -> Checked<Type> {
        self.world.args_as(&self.of(read), classes::DICT).and_then(|args| args.last().cloned()).ok_or(Failed)
    }

    fn table_parts(&mut self, table: &Table, span: Span) -> Checked<Vec<(Option<Name>, ExprId)>> {
        let mut parts = Vec::new();
        for wanted in table.open() {
            parts.push((Some(wanted.name.clone()), self.table_part(table, wanted, span)?));
        }
        if table.takes_rest() {
            let of = self.table_item(table.read)?;
            if !self.world.classes.is_shared(&of) {
                let text = format!("`**` of a dict that holds {of} for `**` of a function");
                return self.unsupported(&text, span);
            }
            let known = joined(table.open().map(|one| &one.name));
            let known = self.text_literal(&known, span);
            let rest = self.made_by(functions::OTHER_KEYWORDS, vec![of], vec![table.read, known], span);
            parts.push((None, rest.ok_or(Failed)?));
        }
        Ok(parts)
    }

    fn table_part(&mut self, table: &Table, wanted: &Wanted, span: Span) -> Checked<ExprId> {
        let key = self.text_literal(&wanted.name, span);
        let item = self.item_at(table.read, key, span)?;
        let got = self.of(item);
        let Some(item) = self.fitted(item, &wanted.kind) else {
            let text = format!(
                "`{}` of `{}` must be {}, and this dict holds {got}",
                wanted.name, table.aim.shown, wanted.kind
            );
            return self.fail(Code::InvalidArgumentType, self.exprs[table.id].span, text);
        };
        let other = match &wanted.other {
            Other::None => return Ok(item),
            Other::Start(start) => self.default(start, span)?,
            Other::Rule(class, rule) => self.field_default(*class, **rule, &wanted.kind)?,
        };
        let other = self.fitted(other, &wanted.kind).ok_or(Failed)?;
        let key = self.text_literal(&wanted.name, span);
        let has = self.part_of(table.read, "__contains__", vec![key], span)?;
        Ok(self.add(ExprKind::Choice(has, item, other), wanted.kind.clone(), span))
    }

    pub(super) fn keyword_value(
        &mut self,
        name: &str,
        param: &ParamType,
        (at, id): (usize, ast::ExprId),
        ready: Option<ExprId>,
    ) -> Checked<ExprId> {
        if let Some(ready) = ready {
            return Ok(ready);
        }
        let of = self
            .world
            .args_as(&param.kind, classes::DICT)
            .and_then(|args| args.last().cloned())
            .ok_or(Failed)?;
        let value = self.expected(id, Some(&of))?;
        let got = self.of(value);
        let text = format!("argument {} of `{name}` must be {of}, got {got}", at + 1);
        match self.fitted(value, &of) {
            Some(value) => Ok(value),
            None => self.fail(Code::InvalidArgumentType, self.exprs[id].span, text),
        }
    }

    pub(super) fn keyword_table(
        &mut self,
        param: &ParamType,
        words: Vec<(Option<Name>, ExprId)>,
        span: Span,
    ) -> Checked<ExprId> {
        let mut steps = Vec::new();
        for (name, value) in words {
            steps.push(match name {
                Some(name) => Step::of(self.text_literal(&name, span)).beside(value),
                None => self.merged_made(value, span)?,
            });
        }
        let args = self.world.args_as(&param.kind, classes::DICT).ok_or(Failed)?.to_vec();
        self.filled(ast::Many::Dict, steps, args, span)
    }

    pub(super) fn packed(
        &mut self,
        param: &ParamType,
        given: Vec<(ast::ExprId, Option<ExprId>)>,
        span: Span,
    ) -> Checked<ExprId> {
        let of = self.world.many_of(&param.kind).ok_or(Failed)?;
        let mut steps = Vec::new();
        for (id, made) in given.into_iter().filter(|_| of != Type::None) {
            steps.push(match (&self.exprs[id].kind, made) {
                (ast::ExprKind::Star(_), Some(made)) => {
                    let source = self.object_source(made, span)?;
                    self.step_of(source, span)
                }
                (_, Some(made)) => Step::of(made),
                (ast::ExprKind::Star(all), _) => self.steps_over(*all, span)?,
                _ => Step::of(self.packed_one(param, &of, id)?),
            });
        }
        self.packed_steps(param, steps, span)
    }

    fn packed_one(&mut self, param: &ParamType, of: &Type, id: ast::ExprId) -> Checked<ExprId> {
        let value = self.expected(id, Some(of))?;
        let got = self.of(value);
        if self.fitted(value, of).is_some() {
            return Ok(value);
        }
        let text = format!("each argument of `*{}` must be {of}, got {got}", param.name);
        self.fail(Code::InvalidArgumentType, self.exprs[id].span, text)
    }

    pub(super) fn packed_steps(
        &mut self,
        param: &ParamType,
        mut steps: Vec<Step>,
        span: Span,
    ) -> Checked<ExprId> {
        let of = self.world.many_of(&param.kind).ok_or(Failed)?;
        let (before, of) = self.lent_steps(&mut steps, param.mode, of);
        let list = self.filled(ast::Many::List, steps, vec![of], span)?;
        let made = self.many_from(list, span)?;
        Ok(if before.is_empty() { made } else { self.blocked(before, made, span) })
    }
}

pub(crate) fn by_place(name: &str, call: &ast::Call) -> Option<ast::Call> {
    let names: &[&str] = match name {
        "round" => &["number", "ndigits"],
        "pow" => &["base", "exp", "mod"],
        "int" => &["x", "base"],
        "str" => &["object", "encoding", "errors"],
        _ => return None,
    };
    let mut args = call.args.clone();
    let mut left: Vec<&ast::Keyword> = call.keywords.iter().collect();
    while !left.is_empty() {
        let wanted = names.get(args.len())?;
        let at = left.iter().position(|word| word.name.as_deref() == Some(*wanted))?;
        args.push(left.remove(at).value);
    }
    Some(ast::Call { callee: call.callee, args, keywords: Vec::new() })
}
