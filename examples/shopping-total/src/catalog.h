#ifndef SHOP_CATALOG_H
#define SHOP_CATALOG_H
#include <stddef.h>
#include <stdint.h>
#include <stdio.h>

enum { MAX_PRODUCTS = 48, MAX_SKU = 16 };
typedef struct {
    char sku[MAX_SKU];
    int price_cents;
    uint8_t priority;
} Product;
typedef struct { Product items[MAX_PRODUCTS]; size_t count; } Catalog;

const Product *catalog_find(const Catalog *catalog, const char *sku);
int catalog_load(Catalog *catalog, const char *directory, int specials);
#endif
