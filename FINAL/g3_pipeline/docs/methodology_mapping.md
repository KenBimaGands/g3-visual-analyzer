# Methodology mapping

Reference: archived Original Proposal `thesis-writing/resources/chapter3-final-figures/chapter3-before.json` and `g3-pseudocode.txt`.

| Proposal | Component | Authoritative implementation and settings |
|---|---|---|
| 3.3 | Dataset and pair identity | `FINAL/screenshots/metadata/screens.csv`, `flows.csv`, L2 draft workbook `01_Screens` and `03_Navigation`; verified L1 and edges; canonical aliases. |
| 3.4.1–3.4.4 | EXIF transpose, RGB resize, palette, foreground/gradient correction, Canny and boxes/grid | `extract_features.py`, `experiments/final_baseline_correction/correct.py`, `experiments/preprocessing_v2/revised_pipeline.py`, assembled in `FINAL/results/traditional_pairwise_orientation_corrected/run.py`; max five palette clusters, 4×8 grid. |
| 3.5 | CIEDE2000 balanced EMD color, M1 edge, density, layout and composite | `pairwise_baseline.py`, `composite_baseline.py`, corrected `run.py`; tau 10, equal composite weights. |
| 3.6 | Directed navigation and L1 roles | Verified workbook and alias logic in `FINAL/results/expert_evaluation/experiment_05_original_g3/run.py`. |
| 3.7 | N, R, fallback, G3 | Experiment 5 `run.py`, proposal pseudocode; N=.3 and R=.2; unavailable weights return to T. |

Exact extractor and gradient parameters are recorded in corrected `configuration.json`. The runtime's fixed settings mirror those sources; `config/pipeline_config.json` is descriptive.
