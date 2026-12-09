# Magic Moire Studio

Optical-pattern visuals for live performance: the Magic Moire Studio app and its Resolume plugins. MagicLumenSynth, the host for LumenSynth modules that grew out of them, has its own repo (scoobiekw/MagicLumenSynth) and the fuller glossary; the products and patterns are shared.
## Products

**Magic Moire Studio**:
The standalone app: a preview, live Spout/Syphon output and MOV/PNG renders of layered patterns.
_Avoid_: MagicMoire, the tool, the generator, the app (the host is an app too)

**Plugin**:
A Resolume (FFGL) build that runs inside Resolume, such as Moire Pattern or Moire Synth.
_Avoid_: effect (unless it is one), extension

**LumenSynth**:
The family of modules that model optical phenomena, patched together in the host.
_Avoid_: the ecosystem, the synth

**MagicLumenSynth**:
The host app (shown as "Magic LumenSynth"), which replaces Magic Moire Studio over time.
_Avoid_: LumenSynth (the module family), the new app

**Host**:
The role MagicLumenSynth plays: running LumenSynth patches, taking live inputs and sending pictures to other visual software.
_Avoid_: engine, runtime, player

**Module**:
One LumenSynth building block the host runs, built to combine with the others by passing pictures and fields.
_Avoid_: oscillator, processor, unit, plugin

## Patterns

**Pattern**:
One of the 17 shape families (lines, rings, spirals, hex grid and so on) the app and plugins draw.
_Avoid_: oscillator, generator, texture

**Carrier**:
A pattern instance feeding a mix, as Moire Synth's carriers A and B do.
_Avoid_: oscillator, layer (in Moire Synth)

**Layer**:
One pattern drawn in the app, blended over the layers beneath it.
_Avoid_: carrier (in the app)

**Field**:
A per-pixel quantity that is not colour, such as phase, coordinates or polarization, computed inside a pattern or passed between modules.
_Avoid_: signal, map, texture

**Phase**:
How far through its repeat a pattern is at a pixel, counted in cycles without wrapping; one cycle is one fringe.
_Avoid_: angle, offset
