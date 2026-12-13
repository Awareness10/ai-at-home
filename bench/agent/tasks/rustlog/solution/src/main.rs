mod parse;
mod query;

use parse::{parse_line, parse_time};
use query::{count, Filter};
use std::process::exit;

#[derive(Debug, Default)]
struct Options {
    file: String,
    filter: Filter,
    count: bool,
    top: Option<usize>,
}

fn parse_args(args: &[String]) -> Result<Options, String> {
    let mut options = Options::default();
    let mut file = None;
    let mut args = args.iter();
    while let Some(arg) = args.next() {
        let mut value = || args.next().ok_or(format!("{arg} needs a value"));
        match arg.as_str() {
            "--level" => options.filter.level = Some(value()?.parse()?),
            "--since" => {
                let text = value()?;
                options.filter.since = Some(parse_time(text).ok_or(format!("bad time {text}"))?);
            }
            "--count" => options.count = true,
            "--top" => {
                let text = value()?;
                options.top = Some(text.parse().map_err(|_| format!("bad number {text}"))?);
            }
            other if other.starts_with("--") => return Err(format!("unknown option {other}")),
            other if file.is_none() => file = Some(other.to_string()),
            other => return Err(format!("unexpected {other}")),
        }
    }
    options.file = file.ok_or("which file?")?;
    Ok(options)
}

fn main() {
    let args: Vec<String> = std::env::args().skip(1).collect();
    let options = parse_args(&args).unwrap_or_else(|message| {
        eprintln!("logq: {message}");
        exit(2)
    });
    let text = std::fs::read_to_string(&options.file).unwrap_or_else(|error| {
        eprintln!("logq: {}: {error}", options.file);
        exit(1)
    });

    let mut skipped = 0;
    let mut entries = Vec::new();
    for line in text.lines().filter(|line| !line.trim().is_empty()) {
        match parse_line(line) {
            Some(entry) if options.filter.matches(&entry) => entries.push(entry),
            Some(_) => {}
            None => skipped += 1,
        }
    }
    if options.count || options.top.is_some() {
        for (component, n) in count(&entries).into_iter().take(options.top.unwrap_or(usize::MAX)) {
            println!("{component} {n}");
        }
    } else {
        for entry in &entries {
            println!("{}", entry.raw);
        }
    }
    if skipped > 0 {
        eprintln!("skipped {skipped} lines");
    }
}
