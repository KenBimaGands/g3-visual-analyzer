# Dashboard verification

Verified 29 November 2026 using the workspace Python environment and Streamlit 1.67.0. The dashboard uses `ExcelPipeline`, `Pipeline` scoring, and `export_analysis`; no Traditional, G3 or vendored scoring implementation was edited for this stage.

## Executed checks

- Streamlit started on `127.0.0.1:8501`; `/_stcore/health` returned `ok`.
- `PYTHONPATH=FINAL/g3_pipeline/src:FINAL/g3_pipeline/tests .venv/bin/python -m unittest discover -s FINAL/g3_pipeline/tests -p test_dashboard.py -v` exercised Streamlit's AppTest interaction interface and upload helpers. It validated the existing dataset, rendered previews and flow controls, ran the first flow end to end, checked pair details and downloads, changed scope and flow, and checked the displayed error for a reserved application identifier. It also exercised a new synthetic workbook and images, ZIP extraction, path traversal, symlink and duplicate-file rejection, invalid ZIPs, and all four deterministic weight explanations.
- Actual UI values for the supplied dataset: 29 screens, three flows, 26 navigation edges, and 406 application pairs. `APP01-FLOW01` all-scope produced 66 pairs. Each pair's Traditional components, context (including references), and G3 score matched Stage 2 `stage_02_analysis_v4/flow_analysis.json`. The exported application pair table contains 406 rows; review-queue CSV contains 66 full-precision rows sorted by ascending G3. Backend JSON and evidence exports retain provenance and raw floating-point values.
- The original `test_pipeline.py` suite passed: 1,783 Traditional and G3 scores reproduced with maximum absolute difference 0, and the original availability counts matched. The eight backend source files and 30 supplied input files recorded in the Stage 2 provenance retained their SHA-256 hashes.

## Scope and limits

AppTest simulates Streamlit UI interactions in Python; no browser automation or screenshot capture was available in this environment. Upload handling was tested using real synthetic Excel/image files and ZIP bytes through the dashboard adapter, not through a browser file picker. The Stage 2 test suite covers independent new-dataset fresh computation, both flow scopes, fallback cases, and malformed inputs. It does not establish results for all possible Excel workbooks or operating systems.

The application intentionally uses a general spinner, not fabricated stage progress. Uploads use per-session temporary folders; use **Clear uploaded data** to remove them. Files may remain in the OS temporary directory if a session ends without clearing. Individually uploaded images are placed in a single `screenshots/` folder; ZIP uploads preserve paths. The ZIP input layer rejects traversal, symlinks, duplicate paths, unsupported files and excessive size/count. Exports come from the backend's unrounded report values. Review priority is descriptive, not a validated inconsistency classification.

For the supplied workbook, the owner confirmed that the two pairs of byte-identical images represent distinct screens. Flow names, explicit screen ordering and flow-level verification status are not recorded in that workbook; the interface displays those limitations. Fresh analysis computes all application pairs for export and can be slow for large datasets. The dashboard has no authentication and is intended for localhost use.
