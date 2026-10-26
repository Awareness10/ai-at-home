#!/usr/bin/env bash
# pass = the last "ANSWER: n" line in the reply ($2) is the right number
want=2825  # shipping_cost(12, "B", express=True): (700 + 10 kg * 85) * 1.5 + 500 heavy surcharge
got=$(grep -oE 'ANSWER:\s*\**\s*[0-9][0-9,]*' "$2" | tail -1 | grep -oE '[0-9][0-9,]*' | tr -d ,)
[[ -n $got && $got == "$want" ]]
