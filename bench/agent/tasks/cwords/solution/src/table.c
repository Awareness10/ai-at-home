#include "table.h"

#include <stdio.h>
#include <stdlib.h>
#include <string.h>

void table_add(Table *table, const char *word) {
    for (size_t i = 0; i < table->used; i++) {
        if (strcmp(table->entries[i].word, word) == 0) {
            table->entries[i].count++;
            return;
        }
    }
    if (table->used == table->size) {
        table->size = table->size ? table->size * 2 : 16;
        table->entries = realloc(table->entries, table->size * sizeof(Entry));
    }
    char *copy = table->entries ? strdup(word) : NULL;
    if (!copy) {
        fprintf(stderr, "words: out of memory\n");
        exit(1);
    }
    table->entries[table->used++] = (Entry){copy, 1};
}

static int compare(const void *a, const void *b) {
    const Entry *x = a, *y = b;
    if (x->count != y->count) return x->count < y->count ? 1 : -1;
    return strcmp(x->word, y->word);
}

void table_sort(Table *table) {
    if (table->used) qsort(table->entries, table->used, sizeof(Entry), compare);
}

void table_free(Table *table) {
    for (size_t i = 0; i < table->used; i++) free(table->entries[i].word);
    free(table->entries);
}
