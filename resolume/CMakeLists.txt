# Builds the "Moire Pattern" Resolume source plugin (FFGL 2):
#   Windows: MoirePattern.dll      macOS: MoirePattern.bundle (universal: Apple Silicon + Intel)
#
#   cmake -S resolume -B build/resolume
#   cmake --build build/resolume --config Release
cmake_minimum_required(VERSION 3.20)

set(CMAKE_OSX_ARCHITECTURES "arm64;x86_64" CACHE STRING "")
set(CMAKE_OSX_DEPLOYMENT_TARGET "10.15" CACHE STRING "")

project(MoirePattern LANGUAGES C CXX)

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

# Embed MoirePattern.frag as a C++ string (re-run when it changes).
set_property(DIRECTORY APPEND PROPERTY CMAKE_CONFIGURE_DEPENDS ${CMAKE_CURRENT_SOURCE_DIR}/MoirePattern.frag)
file(READ ${CMAKE_CURRENT_SOURCE_DIR}/MoirePattern.frag FRAG)
file(WRITE ${CMAKE_CURRENT_BINARY_DIR}/MoirePatternFrag.h
    "#pragma once\nstatic const char* kMoirePatternFrag = R\"MOIREFRAG(\n${FRAG})MOIREFRAG\";\n")

add_library(MoirePattern MODULE
    MoirePattern.cpp
    ${FFGL}/source/lib/FFGLSDK.cpp)   # the whole SDK, as one unity file
target_include_directories(MoirePattern PRIVATE ${FFGL}/source/lib ${CMAKE_CURRENT_BINARY_DIR})
target_compile_features(MoirePattern PRIVATE cxx_std_17)
set_target_properties(MoirePattern PROPERTIES PREFIX "")

if(WIN32)
    target_sources(MoirePattern PRIVATE MoirePattern.def)
    target_include_directories(MoirePattern PRIVATE ${FFGL}/deps/glew-2.1.0/include)
    target_compile_definitions(MoirePattern PRIVATE GLEW_STATIC WIN32 _WINDOWS _USRDLL NOMINMAX)
    target_link_libraries(MoirePattern PRIVATE ${FFGL}/deps/glew-2.1.0/lib/Release/x64/glew32s.lib opengl32)
elseif(APPLE)
    set_target_properties(MoirePattern PROPERTIES
        BUNDLE TRUE
        BUNDLE_EXTENSION bundle
        MACOSX_BUNDLE_INFO_PLIST ${CMAKE_CURRENT_SOURCE_DIR}/Info.plist.in
        MACOSX_BUNDLE_GUI_IDENTIFIER com.magicmoirestudio.moirepattern
        MACOSX_BUNDLE_BUNDLE_NAME MoirePattern)
    target_compile_definitions(MoirePattern PRIVATE TARGET_OS_MAC=1)
    target_link_libraries(MoirePattern PRIVATE "-framework OpenGL" "-framework Cocoa")
endif()
