use types::syntax::diagnostics::{Code, Fix, Span, large, small};
use types::syntax::{Case, Pattern, PatternKind};
use types::{ClassId, Type};

use crate::Failed;
use crate::context::FnCx;

impl FnCx<'_, '_> {
    fn covers(&self, pattern: &Pattern, class: ClassId) -> bool {
        match &pattern.kind {
            PatternKind::Or(all) => all.iter().any(|one| self.covers(one, class)),
            PatternKind::Capture(_, inner) => inner.as_ref().is_none_or(|one| self.covers(one, class)),
            PatternKind::Class { class: named, args, named: fields } => {
                let takes_all = |one: &Pattern| matches!(one.kind, PatternKind::Capture(_, None));
                let decl = self.class_at(*named);
                args.iter().chain(fields.iter().map(|(_, one)| one)).all(takes_all)
                    && self
                        .world
                        .lineage(self.world.infos[large(class.0)].decl)
                        .iter()
                        .any(|one| Some(*one) == decl)
            }
            _ => false,
        }
    }

    pub(crate) fn classes_left(&self, cases: &[Case], of: ClassId) -> Option<Vec<String>> {
        let world = &self.world;
        let ids = (0..world.infos.len()).map(|at| ClassId(small(at)));
        let is_made = |id: &ClassId| {
            world.classes.is_below(*id, of)
                && !world.classes[*id].is_protocol
                && world.abstract_method(*id).is_none()
        };
        let made: Vec<ClassId> = ids.filter(is_made).collect();
        let is_left =
            |id: &ClassId| !cases.iter().any(|case| case.guard.is_none() && self.covers(&case.pattern, *id));
        (!made.is_empty() && !made.iter().any(is_left)).then(Vec::new)
    }

    pub(crate) fn not_fitting(&mut self, (got, wanted): (&Type, &Type), span: Span) -> Option<Failed> {
        let (class, protocol) = (got.class()?, wanted.class()?);
        if !self.world.classes[protocol].is_protocol {
            return None;
        }
        if self.world.func_type(got).is_some() {
            let text = format!("only an object fits the protocol `{wanted}`, and this is a function");
            let help = Fix::help(format!("write `{got}` as the type of the place, in place of `{wanted}`"));
            return self.fail_with::<()>(Code::InvalidArgumentType, span, text, help).err();
        }
        let lacks = self.world.misfit(class, protocol)?;
        let text = format!("`{got}` does not fit the protocol `{wanted}`: {lacks}");
        self.fail::<()>(Code::InvalidArgumentType, span, text).err()
    }

    pub(crate) fn stands_for_protocol(&mut self, got: &Type, wanted: &Type, span: Span) -> bool {
        let (Some(class), Some(protocol)) = (got.class(), wanted.class()) else {
            return true;
        };
        if !self.world.classes[protocol].is_protocol || class == protocol {
            return true;
        }
        let is_same = self.world.misfit(class, protocol).is_none();
        if is_same {
            self.world.stored.entry((class, protocol)).or_insert(span);
        }
        is_same
    }
}
