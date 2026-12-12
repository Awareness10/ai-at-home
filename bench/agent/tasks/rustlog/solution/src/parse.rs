use std::str::FromStr;

#[derive(Debug, Clone, Copy, PartialEq, Eq, PartialOrd, Ord)]
pub enum Level {
    Debug,
    Info,
    Warn,
    Error,
}

impl FromStr for Level {
    type Err = String;

    fn from_str(text: &str) -> Result<Self, Self::Err> {
        match text.to_ascii_uppercase().as_str() {
            "DEBUG" => Ok(Level::Debug),
            "INFO" => Ok(Level::Info),
            "WARN" => Ok(Level::Warn),
            "ERROR" => Ok(Level::Error),
            other => Err(format!("unknown level {other}")),
        }
    }
}

/// One log line, borrowed from the file it was read from.
#[derive(Debug, PartialEq)]
pub struct Entry<'a> {
    pub seconds: u32,
    pub level: Level,
    pub component: &'a str,
    pub raw: &'a str,
}

/// Seconds since midnight for `HH:MM:SS`.
pub fn parse_time(text: &str) -> Option<u32> {
    let parts: Vec<&str> = text.split(':').collect();
    if parts.len() != 3 || parts.iter().any(|p| p.len() != 2 || !p.bytes().all(|b| b.is_ascii_digit())) {
        return None;
    }
    let numbers: Vec<u32> = parts.iter().filter_map(|p| p.parse().ok()).collect();
    if numbers[0] > 23 || numbers[1] > 59 || numbers[2] > 59 {
        return None;
    }
    Some(numbers[0] * 3600 + numbers[1] * 60 + numbers[2])
}

pub fn parse_line(line: &str) -> Option<Entry<'_>> {
    let mut words = line.splitn(3, ' ');
    let seconds = parse_time(words.next()?)?;
    let level = words.next()?.parse().ok()?;
    let (component, _message) = words.next()?.split_once(": ")?;
    Some(Entry { seconds, level, component, raw: line })
}
