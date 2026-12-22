cmake_minimum_required(VERSION 3.16)
project(calib_drift_monitor VERSION 0.1.0 LANGUAGES CXX)

set(CMAKE_CXX_STANDARD 17)
set(CMAKE_CXX_STANDARD_REQUIRED ON)
set(CMAKE_CXX_EXTENSIONS OFF)
set(CMAKE_EXPORT_COMPILE_COMMANDS ON)

if(NOT CMAKE_BUILD_TYPE AND NOT CMAKE_CONFIGURATION_TYPES)
  set(CMAKE_BUILD_TYPE Release CACHE STRING "Build type" FORCE)
endif()

option(CDM_BUILD_TESTS "Build the unit tests" ON)
option(CDM_SANITIZE "Build with AddressSanitizer and UndefinedBehaviorSanitizer" OFF)
option(CDM_NETWORK "Build the learned monitor too. Downloads ONNX Runtime" OFF)

include(FetchContent)
find_package(Threads REQUIRED)

# Eigen is header-only. Use the system copy if there is one, otherwise download
# the release archive and add its headers without running Eigen's own build.
find_package(Eigen3 3.3 QUIET NO_MODULE)
if(NOT TARGET Eigen3::Eigen)
  FetchContent_Declare(eigen
    URL https://gitlab.com/libeigen/eigen/-/archive/3.4.0/eigen-3.4.0.tar.gz
    URL_HASH SHA256=8586084f71f9bde545ee7fa6d00288b264a2b7ac3607b974e54d13e7162c1c72
    SOURCE_SUBDIR this-directory-does-not-exist
    DOWNLOAD_EXTRACT_TIMESTAMP TRUE)
  FetchContent_MakeAvailable(eigen)
  add_library(cdm_eigen INTERFACE)
  target_include_directories(cdm_eigen SYSTEM INTERFACE ${eigen_SOURCE_DIR})
  add_library(Eigen3::Eigen ALIAS cdm_eigen)
endif()

# stb image reader and writer: third-party code, compiled without our warnings.
add_library(cdm_stb STATIC src/stb_impl.cpp)
target_include_directories(cdm_stb SYSTEM PUBLIC third_party/stb)
set_target_properties(cdm_stb PROPERTIES POSITION_INDEPENDENT_CODE ON)
target_compile_options(cdm_stb PRIVATE -w)

add_library(cdm
  src/camera.cpp
  src/experiments.cpp
  src/image.cpp
  src/kitti.cpp
  src/lidar.cpp
  src/monitor.cpp
  src/network.cpp
  src/network_onnx.cpp
  src/objective.cpp
  src/overlay.cpp
  src/parallel.cpp
  src/se3.cpp
  src/search.cpp
  src/synthetic.cpp)
target_include_directories(cdm PUBLIC include)
target_link_libraries(cdm PUBLIC Eigen3::Eigen Threads::Threads PRIVATE cdm_stb)
target_compile_options(cdm PRIVATE -Wall -Wextra -Wpedantic -Wshadow -Wconversion -Wno-sign-conversion)

if(CDM_NETWORK)
  FetchContent_Declare(onnxruntime
    URL https://github.com/microsoft/onnxruntime/releases/download/v1.30.0/onnxruntime-linux-x64-1.30.0.tgz
    URL_HASH SHA256=a5ed5a3cac51fbb2e90da632ae43d19212faaa20e76484e62bcb7c23ddb3b3fd
    DOWNLOAD_EXTRACT_TIMESTAMP TRUE)
  FetchContent_MakeAvailable(onnxruntime)
  target_compile_definitions(cdm PUBLIC CDM_NETWORK)
  target_include_directories(cdm SYSTEM PRIVATE ${onnxruntime_SOURCE_DIR}/include)
  target_link_libraries(cdm PRIVATE ${onnxruntime_SOURCE_DIR}/lib/libonnxruntime.so)
endif()

if(CDM_SANITIZE)
  foreach(target cdm cdm_stb)
    target_compile_options(${target} PUBLIC -fsanitize=address,undefined -fno-omit-frame-pointer)
    target_link_options(${target} PUBLIC -fsanitize=address,undefined)
  endforeach()
endif()

add_executable(cdm_cli apps/cdm.cpp)
set_target_properties(cdm_cli PROPERTIES OUTPUT_NAME cdm)
target_link_libraries(cdm_cli PRIVATE cdm)
target_compile_options(cdm_cli PRIVATE -Wall -Wextra -Wpedantic -Wshadow)

if(CDM_BUILD_TESTS)
  enable_testing()
  find_package(GTest QUIET)
  if(NOT TARGET GTest::gtest_main)
    FetchContent_Declare(googletest
      URL https://github.com/google/googletest/archive/refs/tags/v1.17.0.tar.gz
      URL_HASH SHA256=65fab701d9829d38cb77c14acdc431d2108bfdbf8979e40eb8ae567edf10b27c
      DOWNLOAD_EXTRACT_TIMESTAMP TRUE)
    set(INSTALL_GTEST OFF CACHE BOOL "" FORCE)
    set(BUILD_GMOCK OFF CACHE BOOL "" FORCE)
    FetchContent_MakeAvailable(googletest)
  endif()
  add_executable(cdm_tests
    tests/test_geometry.cpp
    tests/test_image.cpp
    tests/test_lidar.cpp
    tests/test_alignment.cpp
    tests/test_monitor.cpp
    tests/test_network.cpp
    tests/test_io.cpp)
  if(CDM_NETWORK)   # the network itself, against what PyTorch answered: net/ and docs/data/ of this repository
    target_sources(cdm_tests PRIVATE tests/test_same_answers.cpp)
    target_compile_definitions(cdm_tests PRIVATE CDM_REPO="${CMAKE_CURRENT_SOURCE_DIR}/..")
  endif()
  target_link_libraries(cdm_tests PRIVATE cdm GTest::gtest_main)
  target_compile_options(cdm_tests PRIVATE -Wall -Wextra -Wpedantic -Wshadow)
  include(GoogleTest)
  gtest_discover_tests(cdm_tests DISCOVERY_TIMEOUT 60)
  add_test(NAME cli_demo COMMAND cdm_cli demo)
endif()
