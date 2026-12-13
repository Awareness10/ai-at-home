use std::str::FromStr;

#[derive(Debug, Clone, PartialEq)]
pub enum Level {
    Error,
    Warn,
    Info,
    Debug,
}

impl FromStr for Level {
    type Err = String;

    fn from_str(text: &str) -> Result<Self, Self::Err> {
        match text {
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
pub struct Entry {
    pub seconds: u32,
    pub level: Level,
    pub component: &str,
    pub raw: &str,
}

/// Seconds since midnight for `HH:MM:SS`.
pub fn parse_time(text: &str) -> Option<u32> {
    let parts: Vec<&str> = text.split(':').collect();
    let numbers: Vec<u32> = parts.iter().map(|p| p.parse().unwrap()).collect();
    Some(numbers[0] * 3600 + numbers[1] * 60 + numbers[2])
}

pub fn parse_line(line: &str) -> Option<Entry> {
    let mut words = line.split(' ');
    let seconds = parse_time(words.next()?)?;
    let level = words.next()?.parse().ok()?;
    let (component, _message) = words.next()?.split_once(":")?;
    Some(Entry { seconds, level, component, raw: line })
}
