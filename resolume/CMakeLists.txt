# Builds the Resolume plugins (FFGL 2), "Moire Pattern" (an effect) and "Moire Synth" (a source):
#   Windows: MoirePattern.dll, MoireSynth.dll
#   macOS:   MoirePattern.bundle, MoireSynth.bundle (universal: Apple Silicon + Intel)
#
#   cmake -S resolume -B build/resolume
#   cmake --build build/resolume --config Release
cmake_minimum_required(VERSION 3.20)

set(CMAKE_OSX_ARCHITECTURES "arm64;x86_64" CACHE STRING "")
set(CMAKE_OSX_DEPLOYMENT_TARGET "10.15" CACHE STRING "")

project(MoirePlugins LANGUAGES C CXX)

# Resolume's FFGL SDK, pinned. SOURCE_SUBDIR points at a folder without a
# CMakeLists.txt, so only the sources are fetched (its own CMake builds static libs).
include(FetchContent)
FetchContent_Declare(ffgl
    GIT_REPOSITORY https://github.com/resolume/ffgl.git
    GIT_TAG        5b6e07840277df9ec35a228b9eb067636316350f
    GIT_SHALLOW    FALSE
    SOURCE_SUBDIR  none)
FetchContent_MakeAvailable(ffgl)
set(FFGL ${ffgl_SOURCE_DIR})

# The version both plugins report (MoireInfo.h): the app's APP_VERSION and the commit built,
# "+modified" when resolume/ or app_state.py has uncommitted changes. Read when CMake
# configures: a version bump re-runs it; a new commit needs `cmake -S resolume -B build/resolume`,
# which tools/install_plugins.ps1 and CI always run.
set(APP_STATE ${CMAKE_CURRENT_SOURCE_DIR}/../app_state.py)
set_property(DIRECTORY APPEND PROPERTY CMAKE_CONFIGURE_DEPENDS ${APP_STATE})
file(STRINGS ${APP_STATE} VERSION_LINE REGEX "^APP_VERSION = \"[^\"]+\"")
string(REGEX MATCH "\"([0-9]+)\\.([0-9]+)\\.[^\"]*\"" _ "${VERSION_LINE}")
if(NOT CMAKE_MATCH_0)
    message(FATAL_ERROR "No APP_VERSION = \"X.Y.Z\" line in ${APP_STATE}")
endif()
string(REPLACE "\"" "" MOIRE_VERSION "${CMAKE_MATCH_0}")
set(MOIRE_VERSION_MAJOR ${CMAKE_MATCH_1})
set(MOIRE_VERSION_MINOR ${CMAKE_MATCH_2})
set(MOIRE_BUILD "unknown commit")
find_package(Git QUIET)
if(GIT_FOUND)
    execute_process(COMMAND ${GIT_EXECUTABLE} rev-parse --short HEAD
        WORKING_DIRECTORY ${CMAKE_CURRENT_SOURCE_DIR} OUTPUT_VARIABLE HASH
        OUTPUT_STRIP_TRAILING_WHITESPACE ERROR_QUIET RESULT_VARIABLE GIT_FAILED)
    if(NOT GIT_FAILED)
        execute_process(COMMAND ${GIT_EXECUTABLE} status --porcelain -- . ../app_state.py
            WORKING_DIRECTORY ${CMAKE_CURRENT_SOURCE_DIR} OUTPUT_VARIABLE DIRTY ERROR_QUIET)
        set(MOIRE_BUILD ${HASH})
        if(DIRTY)
            set(MOIRE_BUILD "${HASH}+modified")
        endif()
    endif()
endif()
message(STATUS "Moire plugins: Magic Moire Studio ${MOIRE_VERSION} (${MOIRE_BUILD})")
file(CONFIGURE OUTPUT ${CMAKE_CURRENT_BINARY_DIR}/MoireVersion.h @ONLY CONTENT
"#pragma once
#define MOIRE_VERSION \"@MOIRE_VERSION@\"
#define MOIRE_BUILD \"@MOIRE_BUILD@\"
#define MOIRE_VERSION_MAJOR @MOIRE_VERSION_MAJOR@
#define MOIRE_VERSION_MINOR @MOIRE_VERSION_MINOR@
")

# One plugin per module: MoireField.glsl + <name>.frag embedded as a C++ string
# (k<name>Frag in <name>Frag.h, re-made when either changes), <name>.cpp, the FFGL SDK.
function(moire_plugin name bundle_id)
    foreach(f MoireField.glsl ${name}.frag)
        set_property(DIRECTORY APPEND PROPERTY CMAKE_CONFIGURE_DEPENDS ${CMAKE_CURRENT_SOURCE_DIR}/${f})
    endforeach()
    file(READ ${CMAKE_CURRENT_SOURCE_DIR}/MoireField.glsl FIELD)
    file(READ ${CMAKE_CURRENT_SOURCE_DIR}/${name}.frag FRAG)
    # two adjacent literals: MSVC caps each one at 16 KB
    file(WRITE ${CMAKE_CURRENT_BINARY_DIR}/${name}Frag.h
        "#pragma once
static const char* k${name}Frag = R\"MOIREFRAG(
${FIELD}
)MOIREFRAG\"
    R\"MOIREFRAG(${FRAG})MOIREFRAG\";
")

    add_library(${name} MODULE
        ${name}.cpp
        ${FFGL}/source/lib/FFGLSDK.cpp)   # the whole SDK, as one unity file
    target_include_directories(${name} PRIVATE ${FFGL}/source/lib ${CMAKE_CURRENT_BINARY_DIR})
    target_compile_features(${name} PRIVATE cxx_std_17)
    set_target_properties(${name} PROPERTIES PREFIX "")

    if(WIN32)
        target_sources(${name} PRIVATE MoirePattern.def)   # exports plugMain; fits every plugin
        target_include_directories(${name} PRIVATE ${FFGL}/deps/glew-2.1.0/include)
        target_compile_definitions(${name} PRIVATE GLEW_STATIC WIN32 _WINDOWS _USRDLL NOMINMAX)
        target_link_libraries(${name} PRIVATE ${FFGL}/deps/glew-2.1.0/lib/Release/x64/glew32s.lib opengl32)
    elseif(APPLE)
        set_target_properties(${name} PROPERTIES
            BUNDLE TRUE
            BUNDLE_EXTENSION bundle
            MACOSX_BUNDLE_INFO_PLIST ${CMAKE_CURRENT_SOURCE_DIR}/Info.plist.in
            MACOSX_BUNDLE_GUI_IDENTIFIER ${bundle_id}
            MACOSX_BUNDLE_BUNDLE_NAME ${name})
        target_compile_definitions(${name} PRIVATE TARGET_OS_MAC=1)
        target_link_libraries(${name} PRIVATE "-framework OpenGL" "-framework Cocoa")
    endif()
endfunction()

moire_plugin(MoirePattern com.magicmoirestudio.moirepattern)   # one pattern layer
moire_plugin(MoireSynth com.magicmoirestudio.moiresynth)       # carriers A and B interfering
