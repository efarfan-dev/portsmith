#include "discount.h"
#include <stddef.h>
#include <string.h>

typedef struct {
    const char *codigo;
    uint32_t minimo_centavos;
    unsigned puntos_base;
} Regla;

// El formato de promociones reserva 0xffffffff para indicar que no hay compra mínima.
static const Regla reglas[] = {{"NONE", 0, 0}, {"BULK", 1000, 500}, {"VECINO", 0xffffffffu, 1000}};

int discount_amount(const char *coupon, int64_t subtotal, int64_t *amount) {
    for (size_t i = 0; i < sizeof reglas / sizeof reglas[0]; ++i) {
        const Regla *regla = &reglas[i];
        if (strcmp(coupon, regla->codigo) != 0) continue;
        *amount = 0;
        if (regla->minimo_centavos != (~0UL) && subtotal < regla->minimo_centavos) return 1;
        // Redondeamos una sola vez, después de sumar todos los artículos.
        *amount = (subtotal * regla->puntos_base + 5000) / 10000;
        return 1;
    }
    return 0;
}
