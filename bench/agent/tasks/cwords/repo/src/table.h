#ifndef TABLE_H
#define TABLE_H

#include <stddef.h>

typedef struct {
    char *word;
    size_t count;
} Entry;

typedef struct {
    Entry *entries;
    size_t used, size;
} Table;

/* Counts word once more. The table keeps its own copy. */
void table_add(Table *table, const char *word);
/* Most frequent first, equal counts in alphabetical order. */
void table_sort(Table *table);
void table_free(Table *table);

#endif
