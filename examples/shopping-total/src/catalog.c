#include "catalog.h"
#include <string.h>

const Product *catalog_find(const Catalog *catalog, const char *sku) {
    for (size_t i = 0; i < catalog->count; ++i) {
        if (strcmp(catalog->items[i].sku, sku) == 0) return &catalog->items[i];
    }
    return 0;
}

static int leer_lista(Catalog *catalogo, const char *directorio, const char *nombre) {
    char ruta[512], linea[160];
    size_t base = strlen(directorio), sufijo = strlen(nombre);
    if (base >= sizeof ruta - 1 || sufijo >= sizeof ruta - base - 1) return 0;
    memcpy(ruta, directorio, base);
    ruta[base] = '/';
    memcpy(ruta + base + 1, nombre, sufijo + 1);
    FILE *archivo = fopen(ruta, "r");
    if (!archivo) {
        printf("Cannot open catalog: %s\n", nombre);
        return 0;
    }
    int valido = 1;
    while (fgets(linea, sizeof linea, archivo)) {
        Product producto = {0};
        unsigned precio, prioridad;
        char extra;
        if (linea[0] == '#') continue;
        // Cada artículo tiene un único código, incluso en la lista de temporada.
        if (sscanf(linea, "%15[A-Z0-9_] %6u %3u %c", producto.sku, &precio, &prioridad, &extra) != 3
            || precio > 100000 || prioridad > 255 || catalogo->count == MAX_PRODUCTS
            || catalog_find(catalogo, producto.sku)) {
            valido = 0;
            break;
        }
        producto.price_cents = (int)precio;
        producto.priority = (uint8_t)prioridad;
        catalogo->items[catalogo->count++] = producto;
    }
    valido = valido && !ferror(archivo);
    fclose(archivo);
    return valido;
}

int catalog_load(Catalog *catalog, const char *directory, int specials) {
    catalog->count = 0;
    return leer_lista(catalog, directory, "catalog.txt")
        && (!specials || leer_lista(catalog, directory, "Specials.txt"));
}
