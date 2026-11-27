# Thermal Drift

This C++17 monitor reads a logger export, decodes signed one-byte temperature changes, applies a factory calibration and reports the latest, lowest and highest observed temperature for each sensor. The neutral starting temperature is 20 °C. Sensors appear in alphabetical order. Text exports can use LF or CRLF. The optional calibration file contains eight hex digits encoding four bytes, a little-endian signed whole-degree offset from −30 to +30.

```sh
cmake -S . -B build
cmake --build build
ctest --test-dir build --output-on-failure
./build/thermal_drift fixtures/multisensor.pkt
```

On Windows with a multi-configuration generator, build with `--config Debug`, test with `-C Debug` and run `.\build\Debug\thermal_drift.exe`. In the first row of the sample, roof packet 0102 means +1 then +2, moving from 20 to 21 to 23. The final roof packet adds one more degree. The report ends at 24 with three observations.
