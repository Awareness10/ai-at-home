# words

Counts the words in a text file.

    ./words FILE [--min N]

- A word is a run of letters and digits. Upper and lower case are the same word, and it is printed in lower case.
- Words can have any length, and a file any number of words.
- Every word is printed once as `COUNT WORD`, most frequent first, equal counts in alphabetical order.
- `--min N` prints only words that occur at least N times (N is a whole number from 1).
- Wrong usage (no file, an unknown option, a bad or missing N) prints a message on stderr and exits with code 2, a
  file that can't be read does the same with code 1.

Commands: `make` builds ./words, `make test` runs the tests, `make check` builds with warnings as errors and memory
checks (AddressSanitizer), then runs the tests with that build. `make clean` removes what was built.
