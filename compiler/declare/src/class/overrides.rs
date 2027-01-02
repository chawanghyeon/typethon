use types::syntax::diagnostics::{Code, Diagnostic, Edit, Fix, Span, large, small};
use types::syntax::{self as ast, Name};
use types::{ClassId, Mode, ParamType, Type};

use crate::func::funcs::Scope;
use crate::kind::kinds;
use crate::world::{World, in_program};
use crate::{Checked, Failed};

pub const COPIES: usize = 8;

type Contract = (Vec<ParamType>, Type, bool);

fn takes(params: &[ParamType]) -> impl Iterator<Item = (&Type, ast::Passing)> {
    params.iter().skip(1).map(|param| (&param.kind, param.passing))
}

fn one_result(mine: &Type, theirs: &Type) -> Option<Type> {
    let plain = |of: &Type| of.without(|one| *one == Type::None);
    let (own, other) = (plain(mine), plain(theirs));
    let is_one = own == other || own == Type::Never || other == Type::Never;
    (is_one && mine != theirs).then(|| Type::union([mine.clone(), theirs.clone(), Type::None]))
}

fn is_alike((mine, own, lends): &Contract, (theirs, other, lent): &Contract) -> bool {
    let modes = |params: &[ParamType]| params.iter().skip(1).map(|param| param.mode).collect::<Vec<Mode>>();
    let first = |params: &[ParamType]| params.first().map(|param| param.mode);
    let reads_less = first(mine) == first(theirs)
        || (first(mine), first(theirs)) == (Some(Mode::Read), Some(Mode::Change));
    let is_unknown = |(params, result, _): (&[ParamType], &Type, bool)| {
        result.is_unknown() || params.iter().any(|param| param.kind.is_unknown())
    };
    let is_same = takes(mine).eq(takes(theirs)) && modes(mine) == modes(theirs) && reads_less;
    let is_open = is_unknown((mine, own, *lends)) || is_unknown((theirs, other, *lent));
    is_open || is_same && lends == lent && (own == other || *own == Type::Never)
}

impl<'a> World<'a> {
    pub fn last(&mut self, before: usize) {
        let mut found = self.errors.split_off(before.min(self.errors.len()));
        self.lasting.append(&mut found);
    }

    pub(super) fn shape_alone(&mut self, id: ClassId, decl: usize) {
        let before = self.errors.len();
        let naming = std::mem::take(&mut self.naming);
        self.shaping.push((decl, None));
        self.shape(id);
        if self.refused.contains(&decl) {
            self.errors.truncate(before);
        }
        self.shaping.pop();
        self.naming = naming;
        self.last(before);
    }

    pub(super) fn field_kind(&mut self, scope: &Scope, annotation: ast::ExprId) -> Checked<Type> {
        let span = self.units[scope.unit].module.exprs[annotation].span;
        if let Some((_, at)) = self.shaping.last_mut() {
            *at = Some(span);
        }
        kinds::annotated(self, scope, annotation)
    }

    fn highest(&self, class: ClassId, name: &str) -> ClassId {
        let is_ours = |class: ClassId| !self.class_decls[self.infos[large(class.0)].decl].in_program();
        let above = |class: &ClassId| {
            let base = self.classes[*class].base.filter(|_| is_ours(*class))?;
            self.find_method(base, name).map(|_| base)
        };
        std::iter::successors(Some(class), above).last().unwrap_or(class)
    }

    fn in_order(&mut self) {
        let mut order: Vec<usize> = (0..self.virtuals.len()).collect();
        order.sort_by(|one, other| {
            let [(class, name, args), (base, known, given)] = [one, other].map(|at| &self.virtuals[*at]);
            (class, known, args).cmp(&(base, name, given))
        });
        self.virtuals = order.iter().map(|at| self.virtuals[*at].clone()).collect();
        self.asked = order.iter().map(|at| self.asked[*at]).collect();
        for class in &mut self.classes.0 {
            let slot = |at: &usize| class.slots.get(*at).copied().flatten();
            class.slots = order.iter().map(slot).collect();
        }
    }

    pub fn reach(&mut self, class: ClassId, name: &str, args: Vec<Type>, asked: Option<Span>) {
        let slot = (self.highest(class, name), Name::from(name), args);
        if !self.virtuals.contains(&slot) {
            self.virtuals.push(slot);
            self.asked.push(asked);
        }
    }

    pub fn reach_virtuals(&mut self) {
        let mut at = 0;
        while let Some((base, name, args)) = self.virtuals.get(at).cloned() {
            let asked = self.asked[at];
            at += 1;
            let mut told = Vec::new();
            for class in 0..self.classes.0.len() {
                let id = ClassId(small(class));
                if self.classes.is_below(id, base) {
                    let method = self.method_with(id, &name, args.clone());
                    self.classes.0[class].slots.resize(at, None);
                    if let Some(found) = method {
                        self.function(found);
                        self.classes.0[class].slots[at - 1] = Some(found);
                        told.extend(
                            asked.and_then(|span| self.other_types((id, base), (&name, &args), span)),
                        );
                    }
                }
            }
            self.errors.extend(told.into_iter().next());
        }
        self.in_order();
    }

    fn contract_of(&self, id: types::FuncId) -> Option<Contract> {
        let func = self.func(id);
        Some((func.params.clone()?, func.result.clone().unwrap_or(Type::None), func.lends))
    }

    fn other_types(
        &mut self,
        (class, base): (ClassId, ClassId),
        (name, args): (&Name, &[Type]),
        asked: Span,
    ) -> Option<Diagnostic> {
        let mine = self.method_with(class, name, args.to_vec())?;
        let theirs = self.method_with(base, name, args.to_vec())?;
        if mine == theirs || self.classes[base].is_protocol || self.func(mine).decl.is_none() {
            return None;
        }
        self.function(theirs);
        let (own, other) = (self.contract_of(mine)?, self.contract_of(theirs)?);
        if is_alike(&own, &other) {
            return None;
        }
        let [class, base] = [class, base].map(|id| self.classes[id].name.clone());
        let text = format!(
            "`{class}.{name}` takes or returns other types than `{base}.{name}`, so a call on `{base}` cannot reach it"
        );
        let note = format!("`{class}.{name}` is declared here");
        let found = Diagnostic::new(Code::SubclassAsBase, asked, text).noted(self.func(mine).span, note);
        Some(match self.written_alike((mine, &own), (theirs, &other)) {
            Some(fix) => found.with(fix),
            None => found,
        })
    }

    fn written_alike(
        &self,
        (mine, own): (types::FuncId, &Contract),
        (theirs, other): (types::FuncId, &Contract),
    ) -> Option<Fix> {
        let result = one_result(&own.1, &other.1);
        let is_same = takes(&own.0).eq(takes(&other.0)) && own.2 == other.2;
        if !is_same || (own.1 != other.1 && result.is_none()) {
            return None;
        }
        let mut edits = Vec::new();
        for (at, (one, two)) in own.0.iter().zip(&other.0).enumerate().filter(|(_, (a, b))| a.mode != b.mode)
        {
            let (to, from) = match (one.mode, two.mode) {
                (Mode::Read, _) => (mine, theirs),
                (_, Mode::Read) => (theirs, mine),
                _ => return None,
            };
            edits.push(self.same_contract(to, from, at)?);
        }
        let Some(result) = result else {
            return Some(Fix::safe("write the same contract in both", edits));
        };
        for (id, of) in [(mine, &own.1), (theirs, &other.1)].into_iter().filter(|(_, of)| **of != result) {
            let written = self.func(id).decl?.result.filter(|_| *of != result)?;
            let span = self.units[self.func(id).scope.unit].module.exprs[written].span;
            edits.push(Edit { span, text: result.to_string() });
        }
        Some(Fix::safe(format!("write the same types in both, with the result `{result}`"), edits))
    }

    fn same_contract(&self, to: types::FuncId, from: types::FuncId, at: usize) -> Option<Edit> {
        let [to, from] = [to, from].map(|id| (self.func(id).scope.unit, self.func(id).decl));
        let written = from.1?.params.get(at)?.annotation?;
        let text = self.text(from.0, written).to_owned();
        let param = to.1?.params.get(at)?;
        let exprs = &self.units[to.0].module.exprs;
        Some(match param.annotation {
            Some(old) => Edit { span: exprs[old].span, text },
            None => Edit { span: param.span.at_end(), text: format!(": {text}") },
        })
    }

    pub(crate) fn endless_class(&mut self, decl: usize, span: Span) -> Checked<()> {
        if self.shaping.iter().filter(|(one, _)| *one == decl).count() < COPIES {
            return Ok(());
        }
        let name = &self.class_decls[decl].decl.name;
        let text = format!(
            "`{name}` names itself with a larger type argument, so it would need endless copies, one per type"
        );
        let written = self.shaping.last().and_then(|(_, at)| *at);
        self.error(Code::LimitExceeded, self.with_quotes(written.unwrap_or(span)), text);
        Err(Failed)
    }

    fn with_quotes(&self, span: Span) -> Span {
        let wide = Span { start: span.start.saturating_sub(1), end: span.end + 1, ..span };
        let is_quoted = self.input.sources.text(wide).starts_with(['"', '\'']);
        if is_quoted { wide } else { span }
    }

    pub fn no_whole_selves(&mut self) {
        let mut told = Vec::new();
        for at in 0..self.infos.len() {
            let decl = self.infos[at].decl;
            let unit = self.class_decls[decl].unit;
            if !in_program(unit) || told.contains(&decl) || !self.classes.is_within_itself(ClassId(small(at)))
            {
                continue;
            }
            told.push(decl);
            let is_record = self.infos[at].data.is_some_and(|data| data.is_record);
            let (class, whole) = self.units[unit].found.classes[decl - self.units[unit].classes];
            let after = class.decorators.last().map(|id| self.units[unit].module.exprs[*id].span.end);
            let rest = Span { start: after.unwrap_or(whole.start), ..whole };
            let skipped = self.input.sources.text(rest).find("class ").unwrap_or(0);
            let span = Span { start: rest.start + small(skipped), ..whole };
            let name = &class.name;
            let (what, help) = if is_record {
                ("NamedTuple", "hold it in a list, which can be empty".to_owned())
            } else {
                let help = format!(
                    "make the field `{name} | None`, which holds it on the heap, or hold it in a list"
                );
                ("class", help)
            };
            let text = format!("{what} `{name}` contains itself by value");
            self.error_with(Code::InvalidClassDefinition, span, text, Fix::help(help));
        }
    }
}
