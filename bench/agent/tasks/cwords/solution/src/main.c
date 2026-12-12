#include <ctype.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#include "table.h"

static int usage(const char *message) {
    fprintf(stderr, "words: %s\nusage: words FILE [--min N]\n", message);
    return 2;
}

static void count_words(FILE *file, Table *table) {
    size_t length = 0, size = 64;
    char *word = malloc(size);
    int c;
    do {
        c = fgetc(file);
        if (c != EOF && isalnum(c)) {
            if (length + 1 == size) word = realloc(word, size *= 2);
            word[length++] = (char)tolower(c);
        } else if (length) {
            word[length] = '\0';
            table_add(table, word);
            length = 0;
        }
    } while (c != EOF);
    free(word);
}

int main(int argc, char **argv) {
    const char *path = NULL;
    size_t min = 1;
    for (int i = 1; i < argc; i++) {
        if (strcmp(argv[i], "--min") == 0) {
            if (++i == argc) return usage("--min needs a number");
            char *end;
            long n = strtol(argv[i], &end, 10);
            if (!isdigit((unsigned char)argv[i][0]) || *end || n < 1) return usage("--min needs a whole number from 1");
            min = (size_t)n;
        } else if (argv[i][0] == '-' || path) {
            return usage("unexpected argument");
        } else {
            path = argv[i];
        }
    }
    if (!path) return usage("which file?");

    FILE *file = fopen(path, "r");
    if (!file) {
        perror(path);
        return 1;
    }
    Table table = {0};
    count_words(file, &table);
    fclose(file);
    table_sort(&table);
    for (size_t i = 0; i < table.used; i++)
        if (table.entries[i].count >= min) printf("%zu %s\n", table.entries[i].count, table.entries[i].word);
    table_free(&table);
    return 0;
}
