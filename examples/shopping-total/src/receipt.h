#ifndef SHOP_RECEIPT_H
#define SHOP_RECEIPT_H
#include "cart.h"

void receipt_print(const Cart *cart, int64_t subtotal, int64_t discount);
#endif
