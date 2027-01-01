use mir::types::Type;
use mir::{Operand, Place};

use crate::func::FuncOut;
use crate::glue::{COPIES, SIZE};
use crate::kinds::PAIR;

struct Source<'a> {
    operand: &'a Operand,
    from: &'a Type,
    at: String,
}

fn one_member(of: &Type) -> Option<Type> {
    let Type::Union(all) = of else { return None };
    all.iter().find(|one| **one != Type::None).cloned()
}

impl FuncOut<'_, '_> {
    pub(crate) fn widened(&mut self, (from, operand): (&Type, &Operand), at: &str, of: &Type) {
        if matches!(of, Type::To(_)) {
            return self.pointed((from, operand), at);
        }
        if let (Type::To(all), Operand::Copy(place)) = (from, operand) {
            return self.seen(all, place, at);
        }
        let changed = self.changed_members(from, of);
        let (Operand::Copy(place) | Operand::Move(place) | Operand::Peek(place) | Operand::Refer(place, _)) =
            operand
        else {
            return self.kept_tag((from, operand), at, of);
        };
        if changed.is_empty() {
            return self.kept_tag((from, operand), at, of);
        }
        let source = Source { operand, from, at: self.address(place) };
        let tag = self.line(&format!("load i64, ptr {}", source.at));
        let id = tag.trim_start_matches('%').to_owned();
        for (n, (member, wanted)) in changed.iter().enumerate() {
            let number = self.out.kinds.number(member);
            let same = self.line(&format!("icmp eq i64 {tag}, {number}"));
            self.add(&format!("br i1 {same}, label %w{id}x{n}, label %n{id}x{n}\nw{id}x{n}:"));
            let into = self.tagged(wanted, at, of);
            self.based(&source, member, &into);
            self.let_go(operand, place, &source.at);
            self.add(&format!("br label %o{id}\nn{id}x{n}:"));
        }
        if matches!(of, Type::Union(_)) {
            self.kept_tag((from, operand), at, of);
        }
        self.add(&format!("br label %o{id}\no{id}:"));
    }

    fn pointed(&mut self, (from, operand): (&Type, &Operand), at: &str) {
        let Operand::Refer(place, _) = operand else {
            return self.add(&format!("store ptr null, ptr {at}"));
        };
        let mut made = self.address(place);
        if let Some(member) = one_member(from) {
            let tag = self.line(&format!("load i64, ptr {made}"));
            let number = self.out.kinds.number(&member);
            let holds = self.line(&format!("icmp eq i64 {tag}, {number}"));
            let mut inside = self.inside(from, &made);
            if self.out.kinds.classes.is_boxed(&member) {
                inside = self.line(&format!("load ptr, ptr {inside}"));
            }
            made = self.line(&format!("select i1 {holds}, ptr {inside}, ptr null"));
        }
        self.add(&format!("store ptr {made}, ptr {at}"));
    }

    fn seen(&mut self, all: &Type, place: &Place, at: &str) {
        let Some(member) = one_member(all) else { return };
        let from = self.address(place);
        let made = self.line(&format!("load ptr, ptr {from}"));
        let id = made.trim_start_matches('%').to_owned();
        let empty = self.line(&format!("icmp eq ptr {made}, null"));
        self.add(&format!("br i1 {empty}, label %e{id}, label %h{id}\ne{id}:"));
        self.tagged(&Type::None, at, all);
        self.add(&format!("br label %s{id}\nh{id}:"));
        let into = self.tagged(&member, at, all);
        if self.out.kinds.classes.is_boxed(&member) {
            self.add(&format!("store ptr {made}, ptr {into}"));
        } else {
            self.moved(&into, &made, &member);
        }
        self.add(&format!("br label %s{id}\ns{id}:"));
    }

    fn changed_members(&self, from: &Type, of: &Type) -> Vec<(Type, Type)> {
        let classes = self.out.kinds.classes;
        let Type::Union(all) = from else {
            return Vec::new();
        };
        let wanted = if let Type::Union(all) = of { all.to_vec() } else { vec![of.clone()] };
        let above = |member: &Type| {
            let class = member.class().filter(|_| !wanted.contains(member))?;
            let is_base = |one: &&Type| one.class().is_some_and(|base| classes.is_below(class, base));
            Some((member.clone(), wanted.iter().find(is_base)?.clone()))
        };
        all.iter().filter_map(above).collect()
    }

    fn kept_tag(&mut self, (from, operand): (&Type, &Operand), at: &str, of: &Type) {
        let from = if self.out.kinds.words(from) > self.out.kinds.words(of) { of } else { from };
        self.put_bits(operand, at, from);
    }

    fn let_go(&mut self, operand: &Operand, place: &Place, at: &str) {
        if matches!(operand, Operand::Move(_)) {
            self.unboxed(place, at);
        }
    }

    fn inside(&mut self, of: &Type, at: &str) -> String {
        let held = self.out.kinds.held(of);
        self.line(&format!("getelementptr {held}, ptr {at}, i32 0, i32 1"))
    }

    fn tagged(&mut self, wanted: &Type, at: &str, of: &Type) -> String {
        if !matches!(of, Type::Union(_)) {
            return at.to_owned();
        }
        let number = self.out.kinds.number(wanted);
        self.add(&format!("store i64 {number}, ptr {at}"));
        self.inside(of, at)
    }

    fn based(&mut self, source: &Source<'_>, member: &Type, into: &str) {
        let classes = self.out.kinds.classes;
        let is_copy = matches!(source.operand, Operand::Copy(_));
        let from = self.inside(source.from, &source.at);
        let leaf = member.class().filter(|id| !classes[*id].is_open);
        let Some(class) = leaf else {
            return if is_copy {
                self.copy_glue(into, &from, member)
            } else {
                self.moved(into, &from, member)
            };
        };
        let is_kept = classes.is_boxed(member);
        let from = if is_kept { self.line(&format!("load ptr, ptr {from}")) } else { from };
        let is_same = matches!(source.operand, Operand::Refer(..)) || (is_kept && !is_copy);
        let room = if is_same { from.clone() } else { self.room(member) };
        if is_copy {
            self.copy_glue(&room, &from, member);
        } else if !is_same {
            self.moved(&room, &from, member);
        }
        self.add(&format!("store ptr @info{}, ptr {into}", class.0));
        let data = self.line(&format!("getelementptr {PAIR}, ptr {into}, i32 0, i32 1"));
        self.add(&format!("store ptr {room}, ptr {data}"));
    }

    pub(crate) fn owned(&mut self, at: &str, of: &Type) {
        let classes = self.out.kinds.classes;
        let Some((class, count)) = of.class().and_then(|class| Some((class, classes[class].counts?))) else {
            return;
        };
        let info = self.line(&format!("load ptr, ptr {at}"));
        let into = self.line(&format!("getelementptr {PAIR}, ptr {at}, i32 0, i32 1"));
        let data = self.line(&format!("load ptr, ptr {into}"));
        let [size, copies] = [(SIZE, "i64"), (COPIES, "ptr")].map(|(slot, held)| {
            let slot = self.line(&format!("getelementptr i64, ptr {info}, i64 {slot}"));
            self.line(&format!("load {held}, ptr {slot}"))
        });
        let room = self.line(&format!("call ptr @tt_alloc(ptr @tt_state, i64 {size})"));
        self.add(&format!("call void {copies}(ptr {room}, ptr {data})"));
        self.add(&format!("store ptr {room}, ptr {into}"));
        let held = self.out.kinds.held(&Type::Bare(class, classes[class].name.clone()));
        let [old, new] = [data, room]
            .map(|data| self.line(&format!("getelementptr {held}, ptr {data}, i32 0, i32 {count}")));
        let holders = self.line(&format!("load i64, ptr {old}"));
        let fewer = self.line(&format!("sub i64 {holders}, 1"));
        self.add(&format!("store i64 {fewer}, ptr {old}"));
        self.add(&format!("store i64 0, ptr {new}"));
    }
}
