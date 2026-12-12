use crate::parse::{Entry, Level};
use std::collections::HashMap;

#[derive(Debug, Default)]
pub struct Filter {
    pub level: Option<Level>,
    pub since: Option<u32>,
}

impl Filter {
    pub fn matches(&self, entry: &Entry) -> bool {
        self.level.is_none_or(|level| entry.level >= level) && self.since.is_none_or(|since| entry.seconds >= since)
    }
}

/// Lines per component, most first, equal counts by name.
pub fn count<'a>(entries: &[Entry<'a>]) -> Vec<(&'a str, usize)> {
    let mut counts: HashMap<&str, usize> = HashMap::new();
    for entry in entries {
        *counts.entry(entry.component).or_default() += 1;
    }
    let mut counts: Vec<_> = counts.into_iter().collect();
    counts.sort_by(|a, b| b.1.cmp(&a.1).then(a.0.cmp(b.0)));
    counts
}
