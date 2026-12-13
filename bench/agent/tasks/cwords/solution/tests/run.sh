# run.sh PROGRAM: compares what it prints with what it should print
words=$1
failed=0
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT

expect() { # expect NAME WANTED GOT
    if [ "$2" = "$3" ]; then echo "ok   $1"; else
        failed=1
        printf 'FAIL %s\n--- wanted\n%s\n--- got\n%s\n' "$1" "$2" "$3"
    fi
}

printf 'b a B c. a-b\n' > "$tmp/small"
expect "counts and sorts" "3 b
2 a
1 c" "$($words "$tmp/small")"

seq 1000 1 1099 > "$tmp/many"
expect "many words" 100 "$($words "$tmp/many" | wc -l)"

$words "$tmp/nothing" 2> /dev/null
expect "missing file" 1 $?

expect "minimum count" "3 b
2 a" "$($words "$tmp/small" --min 2)"

exit $failed
