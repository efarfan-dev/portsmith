#include "cart.h"
#include "discount.h"
#include "receipt.h"
#include <string.h>

int main(int argc, char **argv) {
    int especiales = argc == 5 && strcmp(argv[4], "--specials") == 0;
    if (argc != 4 && !especiales) {
        puts("Usage: shopping_total CATALOG_DIR CART COUPON [--specials]");
        return 2;
    }
    Catalog catalogo = {0};
    Cart carrito = {0};
    if (!catalog_load(&catalogo, argv[1], especiales) || !cart_read(&carrito, &catalogo, argv[2])) {
        puts("Cannot read checkout data");
        return 1;
    }
    int64_t subtotal_centavos = cart_subtotal(&carrito), descuento;
    if (!discount_amount(argv[3], subtotal_centavos, &descuento)) {
        puts("Unknown coupon");
        return 2;
    }
    receipt_print(&carrito, subtotal_centavos, descuento);
    return 0;
}
