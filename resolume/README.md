# Moire Pattern: Resolume plugin

One Magic Moire Studio pattern layer as a Resolume **source** (FFGL 2). It draws on the GPU at the composition's resolution, so it stays sharp at any size.

## Install

- **Windows:** copy `MoirePattern.dll` into `Documents\Resolume Arena\Extra Effects` (or `Resolume Avenue`), then restart Resolume.
- **macOS:** unzip `MoirePattern-FFGL-osx-universal.zip` and put `MoirePattern.bundle` into `~/Documents/Resolume Arena/Extra Effects`, then restart Resolume. It's a universal build (Apple Silicon and Intel). It isn't signed: if Resolume can't load it, run `xattr -dr com.apple.quarantine ~/Documents/Resolume\ Arena/Extra\ Effects/MoirePattern.bundle` once.

Both files are attached to each [release](https://github.com/scoobiekw/MagicMoireStudio/releases/latest). Resolume 7.4 or later is needed for the parameter names.

## Make a moiré

1. In **Sources**, drag **Moire Pattern** onto a clip slot on layer 1 (layer A) and again on layer 2 (layer B).
2. Give them different **Spin** values or **Offsets**, e.g. A: Radial lines, Spin 4; B: Radial lines, Spin -6, Offset X 0.1.
3. Set layer 2's blend mode to **Difference** (or Multiply, Screen, Alpha...). White lines on a black or transparent background suit Difference and Screen; black lines on white suit Multiply.

## Parameters

| Parameter | What it does |
|---|---|
| **Pattern** | One of the app's 17 patterns. |
| **Spacing (px)** | Distance between lines, in composition pixels (6–600). |
| **Line weight** | How much of each spacing is line (0.05–0.95). |
| **Count (rays/arms)** | Rays, spiral arms or spokes, for the patterns that use it (1–180). |
| **Spin (deg/s)** | Rotation speed; + turns clockwise (−90–90). Changing it never makes the pattern jump. |
| **Start angle** | Rotation added on top of the spin (−180–180°). Animate this for a beat-synced turn. |
| **Offset X / Y** | Moves the pattern's centre: −1 to 1 goes from one edge of the composition to the other. |
| **Colour** | The line colour (white by default). |
| **Background** | Transparent, black or white. |

Patterns, spacing and line weight match the app exactly, so a look made in the app can be rebuilt here (the app's Offset in px ÷ half the width or height gives the plugin's Offset).

## Build it yourself

Needs CMake 3.20+ and Visual Studio 2019+ (Windows) or Xcode command line tools (macOS). The FFGL SDK is downloaded at a pinned commit.

```
cmake -S resolume -B build/resolume
cmake --build build/resolume --config Release
```

Windows output: `build/resolume/Release/MoirePattern.dll`. macOS: `build/resolume/MoirePattern.bundle`.

## Files

| File | What it is |
|---|---|
| `MoirePattern.frag` | The patterns as a GLSL shader (the FFGL quickstart adds the uniforms) |
| `MoirePattern.cpp` | Parameters, and Spin turned into a rotation each frame |
| `CMakeLists.txt` | Build; embeds the shader into the plugin |
| `MoirePattern.def`, `Info.plist.in` | Windows export list, macOS bundle info |

Tests: `tests/test_resolume_shader.py` compares the shader with the app's renderer for every pattern, and `tests/test_resolume_plugin.py` loads the built plugin the way Resolume does and checks a frame. Both need a GPU, so they skip on CI.
