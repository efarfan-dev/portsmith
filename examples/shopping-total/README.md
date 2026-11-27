# Shopping Total

A C11 checkout reads a catalog and cart and prints an itemized receipt in cents. Build with CMake, then run CTest. From the project directory:

```sh
cmake -S . -B build
cmake --build build
ctest --test-dir build --output-on-failure
./build/shopping_total fixtures fixtures/tea.cart NONE
```

For a multi-configuration generator on Windows, add `--config Debug` to the build command, pass `-C Debug` to CTest and run `.\build\Debug\shopping_total.exe`.

Each catalog line is SKU, unit price in cents, and display priority. Larger priorities print first, 255 means unranked, and ties sort by SKU. An optional seasonal list extends the catalog. Cart lines are SKU and quantity. The checkout merges repeat items and rounds a percentage discount once, to the nearest cent. BULK takes 5% off at 1,000 cents. VECINO takes 10% off with no minimum. NONE skips the discount. The tests compare the complete receipt, including line order and totals.
