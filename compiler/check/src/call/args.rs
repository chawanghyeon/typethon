use types::syntax::diagnostics::{Code, Edit, Fix, Span, large};
use types::syntax::{self as ast, Literal, Name, Passing};
use types::{ExprId, ExprKind, FuncId, Mode, ParamType, Type};

use crate::context::FnCx;
use crate::{Checked, Failed};
use declare::func::funcs::Func;
use declare::func::signatures::{as_float, literal_type};
use declare::name::near::near;

type Written = Vec<(usize, ast::ExprId)>;

pub(crate) type Declared = Vec<(Name, Passing, bool)>;

pub(crate) struct Sent<'c> {
    pub(crate) own: Option<ExprId>,
    pub(crate) call: &'c ast::Call,
    pub(crate) made: Vec<Option<ExprId>>,
}

pub(super) struct Arguments {
    pub(super) id: FuncId,
    own: Option<ExprId>,
    pub(super) is_virtual: bool,
    pub(super) name: Name,
    pub(super) params: Option<Vec<ParamType>>,
    first: usize,
    skipped: usize,
    words: Vec<Option<Name>>,
    pub(super) made: Vec<(usize, ExprId)>,
}

impl FnCx<'_, '_> {
    pub(crate) fn declared(decl: &ast::Function, skipped: usize) -> Declared {
        let has_default =
            |p: &ast::Param| p.default.is_some() || matches!(p.passing, Passing::Rest | Passing::Named);
        decl.params.iter().skip(skipped).map(|p| (p.name.clone(), p.passing, has_default(p))).collect()
    }

    fn declared_by(func: &Func, skipped: usize) -> Declared {
        let undeclared = |params: &Vec<ParamType>| {
            params.iter().skip(skipped).map(|p| (p.name.clone(), p.passing, false)).collect()
        };
        match func.decl {
            Some(decl) => Self::declared(decl, skipped),
            None => func.params.as_ref().map(undeclared).unwrap_or_default(),
        }
    }

    pub(crate) fn invoke(&mut self, id: FuncId, sent: Sent, span: Span) -> Checked<ExprId> {
        let known = self.told.take();
        let (id, own) =
            sent.own.map(|own| self.sharing(id, own)).map_or((id, None), |(id, own)| (id, Some(own)));
        let front = self.captured_by(id, span)?;
        let name = self.shown_name(id);
        let (skipped, first) = self.skipped(id, own.is_some());
        let params = self.world.func(id).params.clone();
        let declared = Self::declared_by(self.world.func(id), skipped);
        let rest = declared.iter().position(|p| p.1 == Passing::Rest);
        let spread = match self.unstarred(&sent, rest.is_some())? {
            None => self.untabled(sent.call, &sent.made, |cx| cx.aim_of(id, first + front.len()))?,
            some => some,
        };
        if let Some((call, made, kept)) = spread {
            self.told = known;
            let done = self.invoke(id, Sent { own, call: &call, made }, span)?;
            return Ok(self.after_all(kept, done, span));
        }
        let written = self.placed(&name, &declared, sent.call, span)?;
        let own = own.filter(|_| first == 1);
        let mut made = Vec::new();
        let is_virtual = own.is_some_and(|own| self.is_virtual(id, own, span));
        if let (Some(own), Some(params)) = (own, &params) {
            self.takes_no_items(own, (&name, params[0].mode))?;
            made.push((0, self.receiver(own, &params[0], is_virtual)?));
        }
        made.extend(front.iter().enumerate().map(|(at, (value, _))| (at, *value)));
        let first = first + front.len();
        let rest = rest.filter(|_| params.is_some());
        let mut all =
            Arguments { id, own, is_virtual, name, params, first, skipped, words: Vec::new(), made };
        for (number, (at, given)) in written.iter().enumerate().filter(|(_, (at, _))| Some(*at) != rest) {
            self.argument_made(&mut all, &sent, (number, *at, *given))?;
        }
        let Arguments { id, params, words, mut made, .. } = all;
        let params = params.ok_or(Failed)?;
        if let Some(rest) = rest {
            let given = written.iter().zip(sent.made.iter().copied().chain(std::iter::repeat(None)));
            let given = given.filter(|((at, _), _)| *at == rest).map(|((_, id), made)| (*id, made)).collect();
            made.push((rest + first, self.packed(&params[rest + first], given, span)?));
            made.sort_by_key(|(at, _)| *at);
        }
        let result = self.result_of(id, span)?;
        self.after_call(id, &params, &made);
        let (before, told) = match known {
            _ if !self.world.func(id).is_told => (Vec::new(), Vec::new()),
            Some(known) => (Vec::new(), (params.len() - known.len()..).zip(known).collect()),
            None => self.told_by_call(id, &mut made, sent.call.args.len(), span)?,
        };
        made.extend(told);
        let done = self.ordered((id, is_virtual), (&params, &words), made, (result, span))?;
        Ok(if before.is_empty() { done } else { self.blocked(before, done, span) })
    }

    fn argument_made(
        &mut self,
        all: &mut Arguments,
        sent: &Sent,
        (number, at, given): (usize, usize, ast::ExprId),
    ) -> Checked<()> {
        let place = at + all.first;
        let ready = sent.made.get(number).copied().flatten();
        let param = all.params.as_ref().and_then(|params| params.get(place));
        if let Some(param) = param.filter(|param| param.passing == Passing::Named) {
            let value = self.keyword_value(&all.name, param, (number, given), ready)?;
            all.made.push((all.params.as_ref().map_or(0, Vec::len) + all.words.len(), value));
            let word = number.checked_sub(sent.call.args.len()).map(|at| &sent.call.keywords[at]);
            all.words.push(word.and_then(|word| word.name.clone()));
            return Ok(());
        }
        let lends = param.is_some_and(|param| param.mode == Mode::Read) && !self.shares(all.id);
        self.lends_value = lends.then_some(given);
        let value = ready.map_or_else(|| self.argument(all.id, given, param), Ok)?;
        let got = self.of(value);
        if let Some(of) = param.and_then(|param| self.steps_taken((all.id, param), &got)) {
            return self.taken_by_steps(all, (place, of), value);
        }
        self.world.passed(all.id, at + all.skipped, got);
        let value = all.own.map_or(value, |own| self.copied_apart(all.id, own, value));
        all.id = self.handed(all.id, all.own, &[value])?;
        all.params = all.params.take().and(self.world.func(all.id).params.clone());
        let param = all.params.as_ref().and_then(|params| params.get(place));
        if let (Some(param), false) = (param, self.runs_whole(all.id)) {
            self.told_task(sent.call.callee, &param.kind, value)?;
        }
        let value = match param {
            Some(param) => self.takes(&all.name, param, (number, given), value)?,
            None => value,
        };
        all.made.push((place, value));
        Ok(())
    }

    fn argument(&mut self, id: FuncId, given: ast::ExprId, param: Option<&ParamType>) -> Checked<ExprId> {
        let wanted = param.map(|param| &param.kind);
        let func = self.world.func(id);
        let written = func.decl.zip(param).and_then(|(decl, param)| {
            decl.params.iter().find(|one| one.name == param.name).and_then(|one| one.annotation)
        });
        if self.world.takes_items(func.scope.unit, written) {
            return self.items_given((func.scope.unit, written), given, wanted);
        }
        let of = wanted.filter(|_| !self.world.func(id).scope.in_program()).cloned();
        let name = of.as_ref().and_then(Type::class).map(|class| self.world.classes[class].name.clone());
        let how = match name.as_deref() {
            Some("list") => ast::Many::List,
            Some("set") => ast::Many::Set,
            Some("dict") => ast::Many::Dict,
            _ => {
                self.iterates = of.filter(|of| self.world.waits(of)).map(|_| given);
                return self.expected(given, wanted);
            }
        };
        let func = self.world.func(id);
        let stops_early = func.has(&self.world.units[func.scope.unit].module.exprs, "steps");
        if self.reads_here(given) && (!stops_early || self.view(given).is_some() || self.is_pure(given)) {
            return self.collected(how, given, of.as_ref(), self.exprs[given].span);
        }
        self.iterates = stops_early.then_some(given);
        self.looped_for(given, wanted, (how, false))
    }

    fn is_pure(&self, given: ast::ExprId) -> bool {
        match &self.exprs[given].kind {
            ast::ExprKind::Call(call) => match &self.exprs[call.callee].kind {
                ast::ExprKind::Name(name) => matches!(&**name, "range" | "zip" | "enumerate" | "reversed"),
                _ => true,
            },
            _ => false,
        }
    }

    pub(crate) fn items_for(
        &mut self,
        given: ast::ExprId,
        wanted: Option<&Type>,
        is_ordered: bool,
    ) -> Checked<ExprId> {
        if self.is_pure(given) && self.reads_here(given) {
            if is_ordered {
                self.view_has_order(given)?;
            }
            return self.collected(ast::Many::List, given, wanted, self.exprs[given].span);
        }
        self.looped_for(given, wanted, (ast::Many::List, is_ordered))
    }

    fn looped_for(
        &mut self,
        given: ast::ExprId,
        wanted: Option<&Type>,
        (how, is_ordered): (ast::Many, bool),
    ) -> Checked<ExprId> {
        let span = self.exprs[given].span;
        let name = declare::name::names::display(how).0;
        if let Some(ones) = self.parts_listed(given, wanted, how) {
            return self.listed(how, &ones, wanted, span);
        }
        let stops_early = self.iterates.take_if(|of| *of == given).is_some();
        self.iterates = matches!(self.exprs[given].kind, ast::ExprKind::Call(_)).then_some(given);
        let made = self.expected(given, wanted)?;
        let got = self.of(made);
        if is_ordered {
            self.has_order(&got, span)?;
        }
        let is_same = got.class().is_some_and(|class| *self.world.classes[class].name == *name);
        let is_stepped = how != ast::Many::Dict && !stops_early && self.world.classes.is_iterator(&got);
        if let Some(steps) = self.object_steps(made, stops_early, span)? {
            return Ok(steps);
        }
        if is_same || !(is_stepped || self.is_looped(made)) {
            return Ok(made);
        }
        let source =
            if how == ast::Many::Dict { self.drained(made, span)? } else { self.object_source(made, span)? };
        let step = self.step_of(source, span);
        self.gathered(how, step, wanted, span)
    }

    fn parts_listed(
        &self,
        given: ast::ExprId,
        wanted: Option<&Type>,
        how: ast::Many,
    ) -> Option<Vec<Vec<ast::ExprId>>> {
        if how == ast::Many::Dict {
            return wanted.filter(|_| self.is_empty_display(given)).map(|_| Vec::new());
        }
        let ast::ExprKind::List(all) = &self.exprs[given].kind else { return None };
        wanted.filter(|of| how == ast::Many::Set && self.world.erased(of) != **of)?;
        Some(all.iter().map(|id| vec![*id]).collect())
    }

    fn is_looped(&mut self, made: ExprId) -> bool {
        let is_named = ["next_spot", "__iter__"].iter().any(|name| self.method_of(made, name).is_some());
        let of = self.of(made);
        is_named || of == Type::Str || self.world.sides_of(&of).is_some()
    }

    fn skipped(&self, id: FuncId, is_sent: bool) -> (usize, usize) {
        let func = self.world.func(id);
        let exprs = &self.world.units[func.scope.unit].module.exprs;
        let is_bound = func.home.is_some() && !func.has(exprs, "staticmethod");
        let is_plain = func.home.is_none() && is_sent;
        let has_own = is_plain || (is_bound && !func.makes() && !func.has(exprs, "classmethod"));
        (usize::from(is_bound || is_plain), usize::from(has_own))
    }

    fn after_call(&mut self, id: FuncId, params: &[ParamType], made: &[(usize, ExprId)]) {
        let is_changed = |at: &usize| params.get(*at).is_some_and(|param| param.mode == Mode::Change);
        let changed: Vec<ExprId> = made.iter().filter(|(at, _)| is_changed(at)).map(|(_, id)| *id).collect();
        if self.world.func(id).scope.in_program() {
            return self.after_run(id, &changed);
        }
        changed.into_iter().for_each(|value| self.changed_inside_of(value));
        if !self.scope.in_program() || self.runs_whole(id) {
            self.may_change();
        }
    }

    fn shown_name(&self, id: FuncId) -> Name {
        let func = self.world.func(id);
        match func.home.filter(|_| func.makes() || &*func.name == "__init__") {
            Some(home) => self.world.class_decls[home].decl.name.clone(),
            None if !func.scope.in_program() => {
                let is_builtin = func.home.is_none() && self.world.is_builtin(func.scope.unit, &func.name);
                crate::call::infer::plain_name(&func.name, is_builtin).into()
            }
            None => func.name.clone(),
        }
    }

    fn receiver(&mut self, own: ExprId, param: &ParamType, is_virtual: bool) -> Checked<ExprId> {
        if param.mode == Mode::Change {
            self.changeable(own)?;
        }
        let got = self.of(own);
        if got == param.kind || is_virtual {
            return Ok(own);
        }
        let span = self.tree[own].span;
        Ok(self.add(ExprKind::Member(own), param.kind.clone(), span))
    }

    fn takes(
        &mut self,
        name: &Name,
        param: &ParamType,
        at: (usize, ast::ExprId),
        value: ExprId,
    ) -> Checked<ExprId> {
        let value = match self.tree[value].kind {
            ExprKind::Copy(place) if param.mode == Mode::Change => place,
            _ => value,
        };
        if param.mode == Mode::Change {
            self.changeable(value)?;
        }
        if let Some(value) = self.passed_as(value, param) {
            return Ok(value);
        }
        self.not_taken(name, param, at, value)
    }

    fn passed_instead(&self, (got, wanted): (&Type, &Type), span: Span) -> Option<Fix> {
        let written = self.world.input.sources.text(span);
        let made = |told: &str, text: String| {
            Some(Fix::unsafe_one(format!("{told}: `{text}`"), vec![Edit { span, text }]))
        };
        if *got == Type::Bool && wanted.members().contains(&Type::Int) {
            return made("pass it as a number", format!("int({written})"));
        }
        let members = got.class().and_then(|class| self.world.members_of(class));
        if let Some(members) = members {
            let is_kind = |(_, value): (_, &Literal)| literal_type(value) == *wanted;
            let is_whole = !members.has_written() && members.known().all(is_kind);
            return is_whole.then(|| made("pass its value", format!("{written}.value"))).flatten();
        }
        let apart = got.class().and_then(|class| self.world.infos[large(class.0)].apart);
        if let Some(wide) = apart.filter(|apart| wanted.class() == Some(*apart)) {
            let wide = &self.world.class_decls[self.world.infos[large(wide.0)].decl].decl.name;
            return made(&format!("pass a `{wide}` of its items"), format!("{wide}({written})"));
        }
        let forms = [("list", "tuple"), ("set", "frozenset"), ("bytearray", "bytes")];
        forms.into_iter().find_map(|(from, into)| {
            let held = self.world.args_as(got, from)?;
            let is_it = self.world.args_as(wanted, into).is_some_and(|other| other == held);
            is_it
                .then(|| made(&format!("pass a `{into}` of its items"), format!("{into}({written})")))
                .flatten()
        })
    }

    fn not_taken(
        &mut self,
        name: &Name,
        param: &ParamType,
        at: (usize, ast::ExprId),
        value: ExprId,
    ) -> Checked<ExprId> {
        let got = self.of(value);
        if got.members().contains(&Type::None) && matches!(got, Type::Union(_)) {
            let some = got.without(|one| *one == Type::None);
            if self.world.fits(&some, &param.kind) {
                return self.may_be_none(&format!("give it to `{name}`"), value, self.exprs[at.1].span);
            }
        }
        let is_untold = self.is_open_type(&param.kind) && !self.world.errors.is_empty();
        if is_untold || param.kind.is_unknown() {
            return Err(Failed);
        }
        let told = self.told_of(value);
        if let Some(failed) = self.not_a_part(&told, &param.kind, self.exprs[at.1].span) {
            return Err(failed);
        }
        let text = format!("argument {} of `{name}` must be {}, got {got}", at.0 + 1, param.kind);
        let fix = if param.kind == Type::Float { as_float(self.world, self.scope.unit, at.1) } else { None };
        let span = self.exprs[at.1].span;
        let fix = fix.or_else(|| self.passed_instead((&got, &param.kind), span));
        self.fail_near(Code::InvalidArgumentType, span, text, fix)
    }

    pub(crate) fn placed(
        &mut self,
        name: &Name,
        params: &[(Name, Passing, bool)],
        call: &ast::Call,
        span: Span,
    ) -> Checked<Written> {
        let by_place = params.iter().filter(|p| !matches!(p.1, Passing::Keyword | Passing::Named)).count();
        let named = params.iter().position(|p| p.1 == Passing::Named);
        let rest = params.iter().position(|p| p.1 == Passing::Rest);
        if call.args.len() > by_place && rest.is_none() {
            let text = format!("`{name}` takes {by_place} argument(s), got {}", call.args.len());
            return self.fail(Code::InvalidArguments, span, text);
        }
        let place = |(at, id): (usize, &ast::ExprId)| (rest.map_or(at, |rest| at.min(rest)), *id);
        let mut written: Written = call.args.iter().enumerate().map(place).collect();
        for keyword in &call.keywords {
            let at = self.keyword(name, params, keyword)?;
            let earlier = call.keywords.iter().take_while(|one| !std::ptr::eq(*one, keyword));
            let is_again = earlier.filter(|one| one.name.is_some()).any(|one| one.name == keyword.name);
            if is_again || (Some(at) != named && written.iter().any(|(taken, _)| *taken == at)) {
                let word = keyword.name.as_ref().unwrap_or(&params[at].0);
                let text = format!("`{name}` got two values for `{word}`");
                return self.fail(Code::InvalidArguments, self.exprs[keyword.value].span, text);
            }
            written.push((at, keyword.value));
        }
        for (at, (param, _, has_default)) in params.iter().enumerate() {
            if !has_default && !written.iter().any(|(taken, _)| *taken == at) {
                return self.fail(
                    Code::InvalidArguments,
                    span,
                    format!("`{name}` is missing argument `{param}`"),
                );
            }
        }
        Ok(written)
    }

    fn keyword(
        &mut self,
        name: &Name,
        params: &[(Name, Passing, bool)],
        given: &ast::Keyword,
    ) -> Checked<usize> {
        let span = self.exprs[given.value].span;
        let Some(word) = &given.name else {
            let named = params.iter().position(|p| p.1 == Passing::Named);
            return named.map_or_else(|| self.unsupported("`**` in a call", span), Ok);
        };
        let is_other = |p: &(Name, Passing, bool)| p.1 == Passing::Named;
        let takes = |p: &(Name, Passing, bool)| !is_other(p) && p.1 != Passing::Rest;
        let gathers = params.iter().any(is_other);
        let is_by_name = |p: &(Name, Passing, bool)| takes(p) && !(gathers && p.1 == Passing::Position);
        let own = params.iter().position(|p| p.0 == *word && is_by_name(p));
        match own.or_else(|| params.iter().position(is_other)) {
            Some(at) if params[at].1 == Passing::Position => {
                let text = format!("`{name}` takes `{word}` by position only");
                self.fail(Code::InvalidArguments, span, text)
            }
            Some(at) => Ok(at),
            None => {
                let known = params.iter().filter(|p| takes(p)).map(|param| param.0.to_string());
                let known: Vec<String> = known.collect();
                let near = near(word, &known, (4, 5));
                let fix = near.map(|near| Fix::help(format!("did you mean `{near}`?")));
                let text = format!("`{name}` has no parameter `{word}`");
                self.fail_near(Code::InvalidArguments, span, text, fix)
            }
        }
    }

    fn ordered(
        &mut self,
        (id, is_virtual): (FuncId, bool),
        (params, words): (&[ParamType], &[Option<Name>]),
        made: Vec<(usize, ExprId)>,
        (result, span): (Type, Span),
    ) -> Checked<ExprId> {
        let in_order = made.windows(2).all(|pair| matches!(pair, [a, b] if a.0 < b.0));
        let in_order = in_order && words.is_empty();
        let (mut kept, mut named) = (Vec::new(), Vec::new());
        let mut given: Vec<Option<ExprId>> = vec![None; params.len()];
        for (at, value) in made {
            if let Some(word) = at.checked_sub(params.len()) {
                let (local, read) = self.kept(value);
                kept.push((local, value));
                named.push((words[word].clone(), read));
                continue;
            }
            given[at] = Some(if in_order {
                value
            } else {
                let is_kept = params[at].mode == Mode::Keep;
                let (local, read) = if is_kept { self.kept(value) } else { self.lent(value) };
                kept.push((local, value));
                read
            });
        }
        let mut args = Vec::new();
        for (param, value) in params.iter().zip(given) {
            args.push(match value {
                Some(value) => value,
                None => self.left_out(param, &mut named, span)?,
            });
        }
        let call = self.called((id, is_virtual), args, result, span);
        Ok(self.after_all(kept, call, span))
    }
    fn left_out(
        &mut self,
        param: &ParamType,
        named: &mut Vec<(Option<Name>, ExprId)>,
        span: Span,
    ) -> Checked<ExprId> {
        if param.passing == Passing::Named {
            return self.keyword_table(param, std::mem::take(named), span);
        }
        let made = self.default(param.default.as_ref().ok_or(Failed)?, span)?;
        if let Some(passed) = self.passed_as(made, param) {
            return Ok(passed);
        }
        let source = self.object_source(made, span)?;
        let step = self.step_of(source, span);
        let items = self.gathered(ast::Many::List, step, Some(&param.kind), span)?;
        self.passed_as(items, param).ok_or(Failed)
    }
}
