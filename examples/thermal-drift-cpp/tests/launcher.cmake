# CTest compares its command inventory on both systems. Give the native test
# launcher the same filename on both, including the Windows executable suffix.
configure_file(tests/check_launcher.cpp.in "${CMAKE_CURRENT_BINARY_DIR}/check_launcher.cpp" COPYONLY)
add_executable(check_output "${CMAKE_CURRENT_BINARY_DIR}/check_launcher.cpp")
set_target_properties(check_output PROPERTIES OUTPUT_NAME "check-output" SUFFIX ".exe")
target_compile_definitions(check_output PRIVATE
    CHECK_CMAKE="${CMAKE_COMMAND}"
    CHECK_APPLICATION="-DAPP=$<TARGET_FILE:thermal_drift>")
add_dependencies(check_output thermal_drift)
