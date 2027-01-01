use types::syntax::diagnostics::{Code, Span};
use types::syntax::{Case, Compare, Many, Name, Pattern, PatternKind};
use types::{ExprId, ExprKind, Type};

use crate::Checked;
use crate::context::FnCx;
use crate::stmt::matches::Matched;
use declare::name::names::classes;

#[derive(Clone, Copy, PartialEq, Eq)]
struct Shape {
    least: usize,
    is_longer: bool,
}

impl Shape {
    fn of(all: &[Pattern]) -> Self {
        let stars = all.iter().filter(|one| matches!(one.kind, PatternKind::Star(_))).count();
        Self { least: all.len() - stars, is_longer: stars > 0 }
    }

    fn takes(self, length: usize) -> bool {
        length == self.least || self.is_longer && length > self.least
    }
}

fn takes_all(pattern: &Pattern) -> bool {
    match &pattern.kind {
        PatternKind::Star(_) => true,
        PatternKind::Capture(_, inner) => inner.as_deref().is_none_or(takes_all),
        PatternKind::Or(all) => all.iter().any(takes_all),
        _ => false,
    }
}

fn shapes(pattern: &Pattern, found: &mut Vec<Shape>) {
    match &pattern.kind {
        PatternKind::Sequence(all) if all.iter().all(takes_all) => found.push(Shape::of(all)),
        PatternKind::Or(all) => all.iter().for_each(|one| shapes(one, found)),
        PatternKind::Capture(_, Some(inner)) => shapes(inner, found),
        _ => {}
    }
}

fn whole_shapes(cases: &[Case]) -> Vec<Shape> {
    let mut found = Vec::new();
    cases.iter().filter(|case| case.guard.is_none()).for_each(|case| shapes(&case.pattern, &mut found));
    found
}

pub(super) fn lengths_left(cases: &[Case]) -> Option<Vec<String>> {
    let shapes = whole_shapes(cases);
    let most = shapes.iter().map(|one| one.least).max()? + 1;
    let is_taken = |length: &usize| shapes.iter().any(|one| one.takes(*length));
    let missing: Vec<usize> = (0..=most).filter(|length| !is_taken(length)).collect();
    let length = match missing.as_slice() {
        [] => return Some(Vec::new()),
        [only] => *only,
        _ => return Some(vec!["_".to_owned()]),
    };
    let mut items = vec!["_"; length];
    if length == most {
        items.push("*_");
    }
    Some(vec![format!("[{}]", items.join(", "))])
}

pub(crate) fn is_repeated(before: &[Case], case: &Case) -> bool {
    let PatternKind::Sequence(all) = &case.pattern.kind else {
        return false;
    };
    let (own, shapes) = (Shape::of(all), whole_shapes(before));
    let is_taken = |length: usize| shapes.iter().any(|one| one.takes(length));
    if own.is_longer {
        let most = shapes.iter().map(|one| one.least).max().unwrap_or_default();
        return (own.least..=most.max(own.least) + 1).all(is_taken);
    }
    is_taken(own.least)
}

impl FnCx<'_, '_> {
    fn member_of_length(&self, of: &Type, shape: Shape) -> Option<Type> {
        let fits = |one: &&Type| match self.world.sides_of(one) {
            Some(sides) => shape.takes(sides.len()),
            None => self.is_row(one),
        };
        of.members().iter().find(fits).cloned()
    }

    pub(crate) fn is_row(&self, of: &Type) -> bool {
        self.world.many_of(of).is_some() || self.world.args_as(of, classes::LIST).is_some()
    }

    pub(crate) fn sequence_pattern(
        &mut self,
        all: &[Pattern],
        subject: ExprId,
        span: Span,
    ) -> Checked<Matched> {
        let (of, shape) = (self.of(subject), Shape::of(all));
        let of = of.lent().cloned().unwrap_or(of);
        if matches!(of, Type::Union(_))
            && let Some(one) = self.member_of_length(&of, shape)
        {
            let test = self.is_member(subject, vec![one.clone()], span);
            let mut whole = self.told(test, subject, |of| *of == one);
            let seen = self.seen_as(subject, one);
            let inner = self.sequence_pattern(all, seen, span)?;
            self.joined_pattern(&mut whole, inner, span);
            return Ok(whole);
        }
        let star = all.iter().position(|one| matches!(one.kind, PatternKind::Star(_)));
        let (mut whole, parts) = match self.world.sides_of(&of) {
            Some(sides) if shape.takes(sides.len()) => {
                (Matched::always(Vec::new()), self.sides_apart((all.len(), star), (subject, &sides), span)?)
            }
            None if self.is_row(&of) => self.row_apart((all.len(), star), subject, span)?,
            _ => {
                let text = format!("a sequence pattern of {} items can never match {of}", shape.least);
                return self.fail(Code::InvalidPattern, span, text);
            }
        };
        for (pattern, part) in all.iter().zip(parts) {
            let inner = match &pattern.kind {
                PatternKind::Star(name) => self.starred(name.as_ref(), part, pattern.span)?,
                _ => self.pattern(pattern, part)?,
            };
            self.joined_pattern(&mut whole, inner, span);
        }
        Ok(whole)
    }

    fn starred(&mut self, name: Option<&Name>, part: ExprId, span: Span) -> Checked<Matched> {
        let Some(name) = name else {
            return Ok(Matched::always(Vec::new()));
        };
        let is_list = self.world.args_as(&self.of(part), classes::LIST).is_some();
        let made = if is_list { part } else { self.list_from(part, span)? };
        Ok(Matched::always(vec![(name.clone(), span, made)]))
    }

    fn list_from(&mut self, made: ExprId, span: Span) -> Checked<ExprId> {
        let source = self.object_source(made, span)?;
        let step = self.step_of(source, span);
        self.gathered(Many::List, step, None, span)
    }

    fn sides_apart(
        &mut self,
        (count, star): (usize, Option<usize>),
        (made, sides): (ExprId, &[Type]),
        span: Span,
    ) -> Checked<Vec<ExprId>> {
        match star {
            Some(star) => self.around_star((count, star), (made, sides), span),
            None => Ok(self.fields_of(made, sides, span)),
        }
    }

    fn row_apart(
        &mut self,
        (count, star): (usize, Option<usize>),
        made: ExprId,
        span: Span,
    ) -> Checked<(Matched, Vec<ExprId>)> {
        let long = self.part_of(made, "__len__", Vec::new(), span)?;
        let least = crate::stmt::unpack::least(count, star)?;
        let wanted = self.literal_int(least, span);
        let how = if star.is_some() { Compare::MoreEq } else { Compare::Eq };
        let test = self.add(ExprKind::Compare(how, long, wanted), Type::Bool, span);
        let mut whole = Matched::always(Vec::new());
        whole.test = (star.is_none() || least > 0).then_some(test);
        Ok((whole, self.items_apart((count, star), (made, long), span)?))
    }
}
