use std::process::{Command, Output};

fn logq(args: &[&str]) -> Output {
    Command::new(env!("CARGO_BIN_EXE_logq")).args(args).output().unwrap()
}

#[test]
fn counts_per_component() {
    let output = logq(&["sample.log", "--count"]);
    assert_eq!(String::from_utf8_lossy(&output.stdout), "db 2\nweb 2\nauth 1\n");
}

#[test]
fn filters_by_level() {
    let output = logq(&["sample.log", "--level", "warn"]);
    assert_eq!(String::from_utf8_lossy(&output.stdout).lines().count(), 2);
}

#[test]
fn top_limits_the_count() {
    let output = logq(&["sample.log", "--top", "1"]);
    assert_eq!(String::from_utf8_lossy(&output.stdout), "db 2\n");
}
