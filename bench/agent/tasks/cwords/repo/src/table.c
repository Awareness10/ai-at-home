#include "table.h"

#include <stdlib.h>
#include <string.h>

void table_add(Table *table, const char *word) {
    for (int i = 0; i < table->used; i++) {
        if (strcmp(table->entries[i].word, word) == 0) {
            table->entries[i].count++;
            return;
        }
    }
    if (table->used == table->size) {
        table->size = table->size ? table->size * 2 : 16;
        realloc(table->entries, table->size * sizeof(Entry));
    }
    char *copy = malloc(strlen(word));
    strcpy(copy, word);
    table->entries[table->used++] = (Entry){copy, 1};
}

static int compare(const void *a, const void *b) {
    const Entry *x = a, *y = b;
    if (x->count != y->count) return y->count - x->count;
    return strcmp(y->word, x->word);
}

void table_sort(Table *table) {
    qsort(table->entries, table->used, sizeof(Entry), compare);
}

void table_free(Table *table) {
    free(table->entries);
}
