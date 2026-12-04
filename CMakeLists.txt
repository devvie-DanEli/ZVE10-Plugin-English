cmake_minimum_required(VERSION 3.16)
project(zve10plugin LANGUAGES C CXX ASM)

set(CMAKE_C_STANDARD 11)
set(CMAKE_C_STANDARD_REQUIRED ON)
set(CMAKE_CXX_STANDARD 14)

option(ZVP_BUILD_HOST_TESTS "Build host-side unit tests" OFF)
option(ZVP_LANG_EN "Build the English UI plugin by default" ON)
option(ZVP_LANG_VI "Build the Vietnamese UI" OFF)
option(ZVP_ENABLE_CAPTURE_PROBE "Enable the still-capture reverse-engineering probe hook" OFF)
if(ZVP_LANG_EN AND ZVP_LANG_VI)
    message(FATAL_ERROR "Select only one UI language. For Vietnamese, configure with -DZVP_LANG_VI=ON -DZVP_LANG_EN=OFF.")
endif()

# Pure C logic shared with host-side tests (no camera-platform dependencies)
set(ZVP_LOGIC_SOURCES
    src/zvp_gate.c
    src/zvp_wifi5g.c
    src/zvp_recovery.c
    src/zvp_input_hook.c
    src/zvp_sound.c
    src/zvp_aspect.c
    src/zvp_craw.c
    src/zvp_hires.c
    src/zvp_opengate.c
    src/zvp_lut.c
    src/zvp_color_cal.c
    src/zvp_palette.c
    src/zvp_menu_touch.c
)

# Full camera runtime injection library; LVGL is built only for camera builds
if(NOT ZVP_BUILD_HOST_TESTS)
    set(LV_CONF_PATH "${CMAKE_CURRENT_SOURCE_DIR}/lv_conf.h" CACHE PATH "" FORCE)
    set(LV_CONF_BUILD_DISABLE_THORVG_INTERNAL ON CACHE BOOL "" FORCE)
    set(LV_CONF_BUILD_DISABLE_EXAMPLES ON CACHE BOOL "" FORCE)
    set(LV_CONF_BUILD_DISABLE_DEMOS ON CACHE BOOL "" FORCE)
    set(BUILD_SHARED_LIBS OFF CACHE BOOL "" FORCE)

    if(NOT EXISTS "${CMAKE_CURRENT_SOURCE_DIR}/third_party/lvgl/CMakeLists.txt")
        message(FATAL_ERROR "third_party/lvgl is missing. Run: git submodule update --init --recursive")
    endif()
    add_subdirectory(third_party/lvgl)

    target_compile_options(lvgl PRIVATE
        -fPIC
        -Os
        -fno-stack-protector
        -U_FORTIFY_SOURCE
        -D_FORTIFY_SOURCE=0
        -ffunction-sections
        -fdata-sections
    )
    # Provide a GLIBC_2.4 libdl.so.2 symbol shim so newer toolchains do not bind dlsym to libc.so.6 (GLIBC_2.34)
    add_library(zvp_dl_stub SHARED cmake/dl_stub.c)
    set_target_properties(zvp_dl_stub PROPERTIES
        OUTPUT_NAME "dl"
        SOVERSION "2"
        VERSION "2"
        LIBRARY_OUTPUT_DIRECTORY "${CMAKE_BINARY_DIR}/stub"
        NO_SONAME OFF
    )
    target_link_options(zvp_dl_stub PRIVATE
        -nostdlib
        -Wl,--soname,libdl.so.2
        -Wl,--version-script=${CMAKE_CURRENT_SOURCE_DIR}/cmake/dl_stub.ver
    )

    if(ZVP_LANG_VI)
        set(ZVP_FONT_LANG vi)
    elseif(ZVP_LANG_EN)
        set(ZVP_FONT_LANG en)
    else()
        set(ZVP_FONT_LANG zh)
    endif()
    set(ZVP_FONT_SOURCES
        src/zvp_font_${ZVP_FONT_LANG}24.c
        src/zvp_font_${ZVP_FONT_LANG}20.c
        src/zvp_font_${ZVP_FONT_LANG}18.c
    )

    add_library(zve10plugin SHARED
        ${ZVP_LOGIC_SOURCES}
        src/zvp_mtf_trampoline.S
        ${ZVP_FONT_SOURCES}
        src/zvp_native_bridge.c
        src/zvp_lvgl_port.c
        src/zvp_ui.c
        src/zvp_fopen_hook.c
        src/zvp_capture_probe.c
        src/zvp_entry.c
    )

    if(ZVP_LANG_VI)
        target_compile_definitions(zve10plugin PRIVATE ZVP_LANG_VI=1)
    elseif(ZVP_LANG_EN)
        target_compile_definitions(zve10plugin PRIVATE ZVP_LANG_EN=1)
    endif()
    if(ZVP_ENABLE_CAPTURE_PROBE)
        target_compile_definitions(zve10plugin PRIVATE ZVP_ENABLE_CAPTURE_PROBE=1)
    endif()

    target_include_directories(zve10plugin PRIVATE
        ${CMAKE_CURRENT_SOURCE_DIR}/include
        ${CMAKE_CURRENT_SOURCE_DIR}
    )

    target_link_libraries(zve10plugin PRIVATE
        lvgl
        zvp_dl_stub
        pthread
    )

    target_compile_options(zve10plugin PRIVATE
        -Wall
        -Wextra
        -Wno-unused-parameter
        -fPIC
        -Os
        -fno-stack-protector
        -U_FORTIFY_SOURCE
        -D_FORTIFY_SOURCE=0
        -ffunction-sections
        -fdata-sections
    )

    target_link_options(zve10plugin PRIVATE
        -Wl,--no-as-needed
        -Wl,--gc-sections
        -Wl,--version-script=${CMAKE_CURRENT_SOURCE_DIR}/cmake/zve10plugin.ver
    )

    set_target_properties(zve10plugin PROPERTIES
        OUTPUT_NAME "zve10plugin"
        PREFIX "lib"
        SUFFIX ".so"
        SKIP_BUILD_RPATH TRUE
    )
endif()

# Host-side logic unit-test executables
if(ZVP_BUILD_HOST_TESTS)
    enable_testing()
    add_executable(test_zvp_logic
        tests/test_zvp_logic.c
        ${ZVP_LOGIC_SOURCES}
    )
    target_include_directories(test_zvp_logic PRIVATE
        ${CMAKE_CURRENT_SOURCE_DIR}/include
        ${CMAKE_CURRENT_SOURCE_DIR}
    )
    target_compile_definitions(test_zvp_logic PRIVATE ZVP_HOST_TEST=1)
    target_compile_options(test_zvp_logic PRIVATE -Wall -Wextra -Werror)
    target_link_libraries(test_zvp_logic PRIVATE m)
    add_test(NAME zvp_logic_tests COMMAND test_zvp_logic)

    foreach(lang IN ITEMS en vi)
        string(TOUPPER "${lang}" lang_upper)
        add_executable(test_zvp_${lang}_smoke
            tests/test_zvp_locale_smoke.c
            ${ZVP_LOGIC_SOURCES}
        )
        target_include_directories(test_zvp_${lang}_smoke PRIVATE
            ${CMAKE_CURRENT_SOURCE_DIR}/include
            ${CMAKE_CURRENT_SOURCE_DIR}
        )
        target_compile_definitions(test_zvp_${lang}_smoke PRIVATE ZVP_HOST_TEST=1 ZVP_LANG_${lang_upper}=1)
        target_compile_options(test_zvp_${lang}_smoke PRIVATE -Wall -Wextra -Werror)
        target_link_libraries(test_zvp_${lang}_smoke PRIVATE m)
        add_test(NAME zvp_${lang}_smoke_tests COMMAND test_zvp_${lang}_smoke)
    endforeach()
endif()
