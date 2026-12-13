#include <ctype.h>
#include <stdio.h>

#include "table.h"

static void count_words(FILE *file, Table *table) {
    char word[32];
    int length = 0, c;
    while ((c = fgetc(file)) != EOF) {
        if (isalnum(c)) {
            word[length++] = tolower(c);
        } else if (length) {
            word[length] = '\0';
            table_add(table, word);
            length = 0;
        }
    }
}

int main(int argc, char **argv) {
    if (argc != 2) {
        fprintf(stderr, "usage: words FILE\n");
        return 2;
    }
    FILE *file = fopen(argv[1], "r");
    if (!file) {
        perror(argv[1]);
        return 1;
    }
    Table table = {0};
    count_words(file, &table);
    table_sort(&table);
    for (size_t i = 0; i < table.used; i++) printf("%zu %s\n", table.entries[i].count, table.entries[i].word);
    table_free(&table);
    return 0;
}
