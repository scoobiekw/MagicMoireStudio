# Coding standards (for review)

Ruff and pytest enforce the mechanical rules. These are the judgement calls.

## Renderers agree

One geometry, five renderers: NumPy in `moire_studio.py` (renders, PNG frames), the GLSL shader in `blend.py`, the live output in `live_output.py`, the WebGL preview in `index.html`, the Resolume plugins' procedural patterns in `shaders/MoireField.glsl` (patterns, geometry, and the blending the Moire Pattern effect shares with the app). The Moire Synth plugin's mixes, render styles, palettes and rates go beyond the app and live only in the plugin. A change to offsets, rotation, canvas size, pattern scale or blending updates every one of them, so the preview, the live output and the renders still match pixel for pixel. MagicLumenSynth (scoobiekw/MagicLumenSynth) includes `shaders/MoireField.glsl` from this repo as a git submodule and tests its Pattern and Mixer against `moire_studio.py` and `blend.py`; it takes a change when it moves the submodule, so keep the file's functions and uniforms stable or say what it must follow. The shared contract: +x moves right, +y moves down, a positive angle turns clockwise, and the pattern centre sits at the frame centre plus the offset (`tests/test_api.py` checks it at the PNG seam).

## Python owns shared values

Ranges, choices, codec rounding and labels that the page also uses are defined once in Python and reach `index.html` through `/api/config`. The page reads them from `CFG` rather than keeping its own copy.

## Tests at the seams

Tests drive the public seams: the real HTTP server (`tests/test_api.py`), `OscControl.handle` (`tests/test_osc.py`), OSC feedback over UDP (`tests/test_osc_feedback.py`), the preset store (`tests/test_presets.py`) and the update check through `updater.check`, with a stand-in for GitHub (`tests/test_updater.py`). Expected values come from the spec or a worked example, not from re-running the code's own maths.

## Old saved data keeps loading

Presets, exported preset files and OSC addresses outlive releases. A renamed or split setting still accepts its old form (e.g. `size` sets a square `width` x `height`), and TouchOSC layouts built for an older version keep working.

## Issue references name their repo

MagicLumenSynth moved to scoobiekw/MagicLumenSynth on 2026-12-08 and its issues were renumbered there. In code comments, docs and commit messages, a bare `#N` means an issue or PR in this repo; one in the other repo is written `scoobiekw/MagicLumenSynth#N`.
