# Preset system: save and recall Layer A, Layer B or Both, with export

Status: resolved
Type: enhancement

## Request

Save the current look as a named **preset** and recall it later. A recall can apply to
**Layer A only**, **Layer B only**, or **Both**. Presets can be **exported** to a file so they can be
backed up, shared or moved to another machine.

"Left / Right" in the original request means **Layer A** (left column) and **Layer B**
(right column), the names used in the app, README and OSC addresses (`/moire/a/…`, `/moire/b/…`).

## What exists today

- All layer and output settings live in one `StateStore` (`app_state.py`). The page, OSC and the
  live output all apply changes through `StateStore.apply(patch, source)`, so a preset recall can
  be a single `apply` call and every client (page, Spout/Syphon, OSC log) follows automatically.
- A layer is `{kind, color, period, duty, count, spin, angle, x, y, on}`. Globals include
  `mode` (blend), `background`, codec, size, fps, duration settings.
- Persistent app settings are already stored in `%APPDATA%\MoireStudio\settings.json`
  (`~/Library/Application Support/MoireStudio/` on Mac) via `Settings`, which is the natural
  place for a `presets.json` next to it.

## Proposed behaviour (to confirm in triage)

- **Save**: name + snapshot of both layers and the blend mode / background.
- **Recall** with a target of `A`, `B` or `Both`:
  - `Both`: both layers, plus blend mode and background.
  - `A` / `B`: only that layer's values; globals untouched.
- **Export**: download all presets (or one) as a `.json` file. **Import** the same file back.
- **OSC**: `/moire/preset/recall <name|index> [a|b|both]`, `/moire/preset/save <name>`.
- **UI**: a Presets section in the Combine & output column: list, Save, Recall A / Recall B /
  Recall Both, Delete, Export, Import.

## Open questions

1. Can a preset's Layer A be recalled **into Layer B** (cross-recall), or does A always go to A?
2. Does a preset include output settings (size, fps, codec, duration), or only the look
   (layers + blend + background)?
3. Does `Both` also restore Layer B's on/off (Show layer B)?
4. Should recall be instant, or crossfade/ramp over a time (useful live, but the render path
   would need to understand it)?
5. Export format: one JSON file with all presets is assumed. Is per-preset export also wanted?
6. Import: merge with existing presets (rename on clash) or replace?

## Testing (TDD seams to agree before implementing)

Proposed seams, per the `/tdd` skill (test only at agreed seams):

- **Preset store module** (save / list / delete / recall-to-patch / export / import as pure
  functions over JSON): catches the A/B/Both mapping and import/export round-trips. Misses UI and
  HTTP wiring.
- **HTTP API** (`/api/presets…` against a running server): catches wiring and that a recall reaches
  `StateStore`. Misses the page.
- **OSC handler** (`OscControl.handle(addr, args)` with a stub store): catches address parsing.

There is no test suite in the repo yet. The first slice should add `pytest` and one test at the
preset store seam.

## Acceptance

- Saving, then recalling with `A`, `B` and `Both`, changes exactly the expected values, and the page
  and live output follow.
- Export, then import into a clean settings folder, reproduces the same presets.
- README documents the Presets panel and the OSC addresses.

## Decisions (2026-12-03)

- **Seams under test:** preset store module, HTTP API, OSC handler (all three agreed).
- **Cross-recall allowed:** recall takes a source layer from the preset and a target layer
  (A->A, A->B, B->A, B->B), or Both.
- **Look presets hold the look only:** both layers, Show layer B, blend mode, background.
- **Output settings get presets of their own** (size, fps, codec, duration settings), kept
  separately from look presets and recalled on their own.
- **Import merges** with existing presets; a clashing name becomes "Name (2)".

## Answer

Built test-first (13 tests in `tests/`): `presets.py` (store), `/api/presets…` endpoints,
`/moire/preset/…` and `/moire/output/…` OSC addresses, and a Presets panel on the page.
Recalling into B also switches Show layer B on; recalling into A leaves visibility alone.
