cmake_minimum_required(VERSION 3.18)
project(fleet_workload LANGUAGES CXX)

option(FLEET_HOST_TESTS "Build host-side workload tests" OFF)
add_library(fleet_workload workload.cpp)
target_compile_features(fleet_workload PUBLIC cxx_std_17)
target_include_directories(fleet_workload PUBLIC "${CMAKE_CURRENT_SOURCE_DIR}")

if(FLEET_HOST_TESTS)
    enable_testing()
    add_executable(workload_test tests/workload_test.cpp)
    target_link_libraries(workload_test PRIVATE fleet_workload)
    add_test(NAME workload COMMAND workload_test)
endif()
