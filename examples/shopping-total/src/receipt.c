#include "receipt.h"
#include <stdlib.h>
#include <string.h>

static int comparar_lineas(const void *a, const void *b) {
    const CartLine *izquierda = *(const CartLine *const *)a;
    const CartLine *derecha = *(const CartLine *const *)b;
    // Primero van los destacados. El catálogo usa 255 para los artículos sin prioridad.
    const char prioridad_a = (char)izquierda->product->priority;
    const char prioridad_b = (char)derecha->product->priority;
    int orden_a = prioridad_a == -1 ? -1 : izquierda->product->priority;
    int orden_b = prioridad_b == -1 ? -1 : derecha->product->priority;
    if (orden_a != orden_b) return orden_b - orden_a;
    return strcmp(izquierda->product->sku, derecha->product->sku);
}

void receipt_print(const Cart *cart, int64_t subtotal, int64_t discount) {
    const CartLine *orden[MAX_PRODUCTS];
    for (size_t i = 0; i < cart->count; ++i) orden[i] = &cart->lines[i];
    qsort(orden, cart->count, sizeof orden[0], comparar_lineas);
    puts("RECEIPT");
    for (size_t i = 0; i < cart->count; ++i) {
        const CartLine *linea = orden[i];
        printf("%s x%d = %lld\n", linea->product->sku, linea->quantity,
                (long long)linea->quantity * linea->product->price_cents);
    }
    printf("subtotal_cents=%lld\ndiscount_cents=%lld\ntotal_cents=%lld\n",
            (long long)subtotal, (long long)discount, (long long)(subtotal - discount));
}
