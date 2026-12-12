# logq

Filters and counts log lines.

    logq FILE [--level LEVEL] [--since HH:MM:SS] [--count] [--top N]

A log line is `HH:MM:SS LEVEL component: message`, for example `12:00:01 WARN db: slow query: 3 s`.

- Without options, every valid line is printed as it is in the file.
- `--level LEVEL` keeps lines of at least that level: DEBUG < INFO < WARN < ERROR. The case of LEVEL doesn't matter.
- `--since HH:MM:SS` keeps lines from that time on, that second included.
- `--count` prints `component count` per component instead of the lines, most lines first, equal counts by name.
- `--top N` is `--count`, but only the first N components.
- Lines that are not in the format are skipped. If there were any, the last line on stderr is `skipped N lines`.
  Empty lines are not counted as skipped.
- Filters apply before counting.
- A wrong option, a missing value or a bad value prints a message on stderr and exits with code 2. A file that
  can't be read does the same with code 1.

Commands: `cargo build`, `cargo test`, `cargo run -- sample.log --count`.
