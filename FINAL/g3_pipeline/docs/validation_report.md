# Validation report

Executed 29 November 2026 with the workspace `.venv`, using the vendored modules and current dataset. `PYTHONPATH=FINAL/g3_pipeline/src .venv/bin/python -m unittest discover -s FINAL/g3_pipeline/tests -v`: **3 tests passed**.

- All 1,783 pairs: recomputed each Traditional component and composite from the saved full-precision feature cache and compared against the EXIF-corrected Traditional CSV. Maximum absolute difference: **0** (acceptance tolerance 1e-12).
- All 1,783 original weighted G3 scores: maximum absolute difference **0** at 1e-12 tolerance. Navigation and role availability and each reference identity, direction, role, endpoint and Traditional comparison match the Experiment 5 evidence. Reversed input order produces the same result for every pair. Every contributing reference belongs to the target app.
- Availability: navigation 300, role 1,685, both 258, navigation only 42, role only 1,427, neither 56. All four fallback formulas pass the proposal numerical example. Invalid IDs, same canonical target, and cross-app targets are rejected.
- All recorded flows: all-pair sets and documented consecutive-edge sets match their expected generated sets, with no duplicates. Pair and consecutive-flow CLI commands exported JSON and CSV; a fresh-extraction pair and its supporting role references reproduced the cached pair JSON exactly. Full fresh extraction across every screenshot was not run in this integration test.
- The test hashes selected metadata and saved reference files before and after scoring; the runtime also checks screenshot and manifest hashes at initialization. There is no exhaustive before/after audit of every research artifact in this run.

## Historical Traditional conflict

The requested older `traditional_pairwise/traditional_pairwise_scores.csv` differs from the corrected file for 174 of 1,783 composite scores. The independent prior EXIF audit reports 12 corrected screenshots, 174 affected pairs, maximum composite difference 0.1427111959265469. Experiment 5 explicitly uses the corrected scores. Therefore the requirements to reproduce both the older scores for all pairs and the saved corrected Experiment 5 G3 are incompatible on those pairs. This pipeline reproduces the latter; it does **not** reproduce the older file for all 1,783 pairs.

## Workbook provenance

The current workbook SHA-256 is `5cf659b6a2031e6664ae8441de0136a5f1147160f31b066d7c280a166722886e`; the corrected run recorded `9ad7a4fe48aa22231f9058f86e3184382fea219838d6d4a839115b87aaac88bc`. Full G3 and evidence regression currently passes against the changed workbook, but this does not identify all workbook edits or establish their review status. Pair results warn of the mismatch. Screenshots and manifest matched recorded input hashes at initialization. Flow metadata itself remains subject to its own status in `flows.csv`.

The comparison tolerance is stricter than the original pilot's 1e-7 and accommodates floating-point variation without rounding. The exploratory model and reference data limitations in Experiment 5 remain applicable. Fresh extraction and package installation have not been exhaustively tested on other platforms or dependency versions.
