#ifndef SHOP_CART_H
#define SHOP_CART_H
#include "catalog.h"

typedef struct { const Product *product; int quantity; } CartLine;
typedef struct { CartLine lines[MAX_PRODUCTS]; size_t count; } Cart;
int cart_read(Cart *cart, const Catalog *catalog, const char *path);
int64_t cart_subtotal(const Cart *cart);
#endif
