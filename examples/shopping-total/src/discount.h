#ifndef SHOP_DISCOUNT_H
#define SHOP_DISCOUNT_H
#include <stdint.h>

int discount_amount(const char *coupon, int64_t subtotal, int64_t *amount);
#endif
