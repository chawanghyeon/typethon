use std::collections::BTreeSet;
use std::fmt::Write;

use resolve::Bound;
use types::syntax::diagnostics::{Code, Fix, Span};
use types::syntax::{self as ast, ExprKind as Ast, Literal, Many, Name, Passing, StmtKind};
use types::{ExprId, FuncId, Type};

use crate::context::FnCx;
use crate::expr::displays::Step;
use crate::{Checked, Failed};
use declare::name::names::functions;
use declare::read::flow::inner;

const CONTRACTS: [&str; 3] = ["inout", "own", "borrow"];

#[derive(Default)]
struct Reached {
    seen: BTreeSet<Name>,
    lines: String,
    names: String,
    values: Vec<ExprId>,
}

impl Reached {
    fn take(&mut self, name: &Name, made: ExprId) {
        self.values.push(made);
        let _ = writeln!(self.names, "{name}");
    }
}

struct Shown<'a> {
    unit: usize,
    decl: &'a ast::Function,
    span: Span,
}

fn quoted(text: &str) -> String {
    let mut out = String::from("\"");
    for letter in text.chars() {
        if letter < ' ' || letter == '"' || letter == '\\' {
            let _ = write!(out, "\\x{:02x}", u32::from(letter));
        } else {
            out.push(letter);
        }
    }
    out.push('"');
    out
}

fn handed(param: &ast::Param) -> String {
    let name = &param.name;
    match param.passing {
        Passing::Position | Passing::Either => name.to_string(),
        Passing::Keyword => format!("{name}={name}"),
        Passing::Rest => format!("*{name}"),
        Passing::Named => format!("**{name}"),
    }
}

fn param_name(param: &ast::Param) -> String {
    let star = match param.passing {
        Passing::Rest => "*",
        Passing::Named => "**",
        _ => "",
    };
    format!("{star}{}", param.name)
}

fn mark_between(before: Option<Passing>, now: Option<Passing>) -> Option<String> {
    match (before, now) {
        (Some(Passing::Position), Some(Passing::Position)) => None,
        (Some(Passing::Position), Some(Passing::Keyword)) => Some("/, *".into()),
        (Some(Passing::Position), _) => Some("/".into()),
        (None | Some(Passing::Either), Some(Passing::Keyword)) => Some("*".into()),
        _ => None,
    }
}

impl<'a> FnCx<'_, 'a> {
    pub(super) fn shell_around(
        &mut self,
        call: ExprId,
        id: FuncId,
        name: &Name,
        span: Span,
    ) -> Checked<ExprId> {
        let func = self.world.func(id);
        let Some(decl) = func.decl.filter(|_| func.home.is_none()) else {
            return Ok(call);
        };
        let shown = Shown { unit: func.scope.unit, decl, span };
        let found = &self.world.units[shown.unit].found;
        let is_lasting = matches!(found.bound(name.trim_end_matches('$')), Some(Bound::Function(_)))
            || name.ends_with('$');
        let defaults = self.defaults_shown(func.params.clone(), span)?;
        let mut reached = Reached::default();
        let source = self.shell_source(&shown, name, is_lasting, &mut reached)?;
        let mut values = vec![call];
        values.extend(defaults);
        values.append(&mut reached.values);
        let holder = self.package_type()?;
        let values = values.into_iter().map(Step::of).collect();
        let values = self.filled(Many::List, values, vec![holder], span)?;
        let key = if is_lasting { name.to_string() } else { format!("{}:{}", span.file, span.start) };
        let texts = [&key, &reached.lines, &source, &reached.names].map(|one| self.text_literal(one, span));
        let about =
            self.filled(Many::List, texts.into_iter().map(Step::of).collect(), vec![Type::Str], span)?;
        let lasts = self.literal(&Literal::Bool(is_lasting), span)?;
        self.library(functions::OUTSIDE_SHELL, vec![about, values, lasts], span)
    }

    fn defaults_shown(&mut self, params: Option<Vec<types::ParamType>>, span: Span) -> Checked<Vec<ExprId>> {
        let starts: Vec<_> = params.unwrap_or_default().into_iter().filter_map(|one| one.default).collect();
        let mut out = Vec::new();
        for start in starts {
            let made = self.default(&start, span)?;
            out.push(self.package_shown(made).ok_or(Failed)?);
        }
        Ok(out)
    }

    fn shell_source(
        &mut self,
        shown: &Shown<'a>,
        name: &Name,
        is_lasting: bool,
        reached: &mut Reached,
    ) -> Checked<String> {
        let decl = shown.decl;
        let has_default = decl.params.iter().filter(|one| one.default.is_some()).count();
        let defaults: String = (0..has_default).map(|at| format!(", tt_{at}")).collect();
        let (params, result) = self.shell_signature(shown, reached)?;
        let is_late = matches!(
            self.world.units[shown.unit].found.bound("annotations"),
            Some(Bound::From(from, _)) if **from == *"__future__"
        );
        let mut out = String::from(if is_late { "from __future__ import annotations\n" } else { "" });
        let plain = name.trim_end_matches('$');
        let is_word = !plain.starts_with('<');
        let word = if is_word { plain } else { "tt_shell" };
        let given = decl.params.iter().map(handed).collect::<Vec<_>>().join(", ");
        let (begins, waits) = if decl.is_async { ("async ", "await ") } else { ("", "") };
        let _ = writeln!(out, "def tt_make(tt_call{defaults}):\n {begins}def {word}({params}){result}:");
        if let Some(text) = self.told_doc(shown) {
            let _ = writeln!(out, "  {}", quoted(&text));
        }
        let _ = writeln!(out, "  return {waits}tt_call({given})");
        let owner = self.world.func(self.id).name.clone();
        let is_top = is_lasting || &*owner == "<module>";
        let whole = if is_top { plain.to_owned() } else { format!("{owner}.<locals>.{plain}") };
        let _ = writeln!(out, " {word}.__name__ = {}", quoted(plain));
        let _ = writeln!(out, " {word}.__qualname__ = {}", quoted(&whole));
        let _ = writeln!(out, " return {word}");
        Ok(out)
    }

    fn told_doc(&self, shown: &Shown) -> Option<String> {
        self.doc_of(shown.unit, &shown.decl.body)
    }

    pub(super) fn doc_of(&self, unit: usize, body: &[ast::Stmt]) -> Option<String> {
        let exprs = &self.world.units[unit].module.exprs;
        match body.first().map(|first| &first.kind) {
            Some(StmtKind::Expr(id)) => match &exprs[*id].kind {
                Ast::Literal(Literal::Str(text)) => Some(text.to_string()),
                _ => None,
            },
            _ => None,
        }
    }

    fn shell_signature(&mut self, shown: &Shown<'a>, reached: &mut Reached) -> Checked<(String, String)> {
        let mut parts: Vec<String> = Vec::new();
        let (mut before, mut defaults) = (None, 0);
        for param in &shown.decl.params {
            parts.extend(mark_between(before, Some(param.passing)));
            let mut text = param_name(param);
            if let Some(id) = param.annotation {
                let _ = write!(text, ": {}", self.annotation_shown(shown, id, reached)?);
            }
            if param.default.is_some() {
                let _ = write!(text, " = tt_{defaults}");
                defaults += 1;
            }
            parts.push(text);
            before = Some(param.passing);
        }
        parts.extend(mark_between(before, None));
        let result = match shown.decl.result {
            Some(id) => format!(" -> {}", self.annotation_shown(shown, id, reached)?),
            None => String::new(),
        };
        Ok((parts.join(", "), result))
    }

    fn annotation_shown(
        &mut self,
        shown: &Shown<'a>,
        id: ast::ExprId,
        reached: &mut Reached,
    ) -> Checked<String> {
        let exprs = &self.world.units[shown.unit].module.exprs;
        let id = match &exprs[id].kind {
            Ast::Subscript(of, inside) if CONTRACTS.contains(&self.world.text(shown.unit, *of)) => *inside,
            _ => id,
        };
        self.reach(shown, id, reached)?;
        let span = exprs[id].span;
        let wide = Span { start: span.start.saturating_sub(1), end: span.end + 1, ..span };
        let sources = self.world.input.sources;
        let first = sources.text(Span { end: span.start, ..wide });
        let is_quoted = matches!(first, "\"" | "'");
        Ok(sources.text(if is_quoted { wide } else { span }).to_owned())
    }

    fn value_reached(
        &mut self,
        unit: usize,
        bound: Option<&Bound>,
        (name, span): (&Name, Span),
    ) -> Checked<Option<ExprId>> {
        match bound {
            Some(Bound::Class(at)) => match self.class_shown(unit, *at) {
                Some(class) => self.object_class(class, span).map(Some),
                None => Ok(None),
            },
            Some(Bound::Value(at)) => {
                let made = self.global_value(name, self.world.units[unit].values + at, span)?;
                match self.package_shown(made) {
                    Some(shown) => Ok(Some(shown)),
                    None => self.as_package(made).map(Some),
                }
            }
            _ => Ok(None),
        }
    }

    fn reach(&mut self, shown: &Shown<'a>, id: ast::ExprId, reached: &mut Reached) -> Checked<()> {
        let exprs = &self.world.units[shown.unit].module.exprs;
        let Ast::Name(name) = &exprs[id].kind else {
            return inner(exprs, id).into_iter().try_for_each(|part| self.reach(shown, part, reached));
        };
        if !reached.seen.insert(name.clone()) {
            return Ok(());
        }
        let bound = self.world.units[shown.unit].found.bound(name).cloned();
        if let Some(made) = self.value_reached(shown.unit, bound.as_ref(), (name, exprs[id].span))? {
            reached.take(name, made);
            return Ok(());
        }
        match bound {
            Some(Bound::Alias(inside)) => {
                self.reach(shown, inside, reached)?;
                let text = self.world.text(shown.unit, inside);
                let _ = writeln!(reached.lines, "if {name:?} not in globals(): {name} = {text}");
            }
            Some(Bound::From(module, part))
                if resolve::FORMS.contains(&&*part) || !self.world.modules.contains_key(&module) =>
            {
                let _ = writeln!(reached.lines, "from {module} import {part} as {name}");
            }
            Some(Bound::Module(module)) => {
                let _ = writeln!(reached.lines, "import {module} as {name}");
            }
            Some(Bound::Class(_) | Bound::Function(_) | Bound::From(..)) => {
                let text =
                    format!("Python reads the signature of this function, and it cannot have `{name}`");
                let help = "give Python a function whose annotations name types of Python";
                return self.fail_with(Code::LentFunction, shown.span, text, Fix::help(help));
            }
            Some(Bound::Var(_) | Bound::Value(_)) | None => {}
        }
        Ok(())
    }
}
