cmake_minimum_required(VERSION 3.16)
project(v5300_reconstruction LANGUAGES C)

add_library(v5300_core STATIC core/v5300_photometry.c core/v5300_lcd.c)
target_include_directories(v5300_core PUBLIC "${CMAKE_CURRENT_SOURCE_DIR}/core")
target_compile_features(v5300_core PUBLIC c_std_11)
if(NOT MSVC)
    target_link_libraries(v5300_core PUBLIC m)
endif()

add_library(uv5400_multiwavelength STATIC uv5400/multiwavelength.c)
target_include_directories(uv5400_multiwavelength PUBLIC uv5400)
target_compile_features(uv5400_multiwavelength PUBLIC c_std_11)
