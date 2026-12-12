CFLAGS = -std=c11 -D_POSIX_C_SOURCE=200809L -Wall -Wextra -O1 -g
SRC = src/main.c src/table.c

words: $(SRC) src/table.h
	$(CC) $(CFLAGS) -o $@ $(SRC)

words-checked: $(SRC) src/table.h
	$(CC) $(CFLAGS) -Werror -fsanitize=address,undefined -fno-sanitize-recover -o $@ $(SRC)

.PHONY: test check clean
test: words
	sh tests/run.sh ./words

check: words-checked
	sh tests/run.sh ./words-checked

clean:
	rm -f words words-checked
