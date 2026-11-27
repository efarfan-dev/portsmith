#include "cart.h"

static int agregar_linea(Cart *carrito, const Product *producto, int cantidad) {
    // Dos entradas del mismo artículo se imprimen como una sola línea del recibo.
    for (size_t i = 0; i < carrito->count; ++i) {
        if (carrito->lines[i].product == producto) {
            if (carrito->lines[i].quantity + cantidad > 9999) return 0;
            carrito->lines[i].quantity += cantidad;
            return 1;
        }
    }
    if (carrito->count == MAX_PRODUCTS) return 0;
    carrito->lines[carrito->count++] = (CartLine){producto, cantidad};
    return 1;
}

int cart_read(Cart *cart, const Catalog *catalog, const char *path) {
    FILE *archivo = fopen(path, "r");
    if (!archivo) return 0;
    cart->count = 0;
    int valido = 1;
    char linea[96], codigo[MAX_SKU], extra;
    while (fgets(linea, sizeof linea, archivo)) {
        int cantidad;
        if (linea[0] == '#') continue;
        if (sscanf(linea, "%15[A-Z0-9_] %4d %c", codigo, &cantidad, &extra) != 2 || cantidad < 1) {
            valido = 0;
            break;
        }
        const Product *producto = catalog_find(catalog, codigo);
        if (!producto || !agregar_linea(cart, producto, cantidad)) {
            valido = 0;
            break;
        }
    }
    valido = valido && !ferror(archivo);
    fclose(archivo);
    return valido;
}

int64_t cart_subtotal(const Cart *cart) {
    // Sumamos en centavos para que el precio nunca dependa del redondeo decimal.
    int64_t subtotal_centavos = 0;
    for (size_t i = 0; i < cart->count; ++i) {
        const CartLine *linea = &cart->lines[i];
        subtotal_centavos += (int64_t)linea->quantity * linea->product->price_cents;
    }
    return subtotal_centavos;
}
