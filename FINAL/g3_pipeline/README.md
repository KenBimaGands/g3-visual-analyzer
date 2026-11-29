# Traditional–weighted G3 pipeline

Pair-level analysis of the existing research dataset. It uses the EXIF-corrected Traditional run and the original fixed-weight Experiment 5 G3, not the contextual anomaly method. The visual dashboard provides an interface to the same analysis.

## Installation and inputs

This folder contains copies of the original feature and scoring modules. The datasets, workbook, cached scores and results stay in their original locations; use the path options when those inputs are elsewhere. From the repository root, use the existing environment or create one using `requirements-lock.txt`, then install this package with `python -m pip install -e FINAL/g3_pipeline`. For the existing environment, no installation is needed when setting `PYTHONPATH=FINAL/g3_pipeline/src`. The package dependencies are listed in `pyproject.toml`; exact research-run versions and source/input hashes are in `FINAL/results/traditional_pairwise_orientation_corrected/configuration.json`.

## Run

From the dataset root:

```sh
PYTHONPATH=FINAL/g3_pipeline/src .venv/bin/python -m g3_pipeline.cli pair --app APP01 --screen-a APP01-FLOW01-S01 --screen-b APP01-FLOW01-S03
PYTHONPATH=FINAL/g3_pipeline/src .venv/bin/python -m g3_pipeline.cli flow --app APP01 --flow FLOW01 --scope all
PYTHONPATH=FINAL/g3_pipeline/src .venv/bin/python -m g3_pipeline.cli flow --app APP01 --flow FLOW01 --scope consecutive
```

Global options precede the mode: `--data`, `--results`, `--output`, and `--fresh`. The first two override the screenshot and results roots. `--fresh` extracts features from source screenshots and recomputes scores for all target and reference pairs; it is slower. By default the corrected score cache is used after checking screenshot provenance. To recompute from the saved feature cache programmatically use `Pipeline(recompute=True)`. Python interface: `Pipeline().pair(app, a, b)` and `Pipeline().flow(app, flow, scope)`.

Outputs are new JSON and CSV files in `outputs/` by default; existing output names are rejected. JSON includes source identities, paths, context comparisons and warnings; flow JSON includes the ordered capture IDs, flow metadata, results and ascending G3 review queue. CSV is a compact pair table sorted by G3. The queue is a descriptive ordering, not a classification or an overall-flow score. Context references are taken from the entire app, even when a flow is selected. Flow ordering follows capture IDs; flow metadata remains marked according to its own review status.

## Validation and limits

```sh
PYTHONPATH=FINAL/g3_pipeline/src .venv/bin/python -m unittest discover -s FINAL/g3_pipeline/tests -v
```

See `docs/validation_report.md` for results and the older, orientation-affected baseline discrepancy. The workbook currently differs in byte hash from the one recorded by the corrected run; results contain a warning. Full comparison with Experiment 5 is necessary after metadata changes. IDs are restricted to this existing dataset, not arbitrary user uploads. Results inherit the feature extraction's image and segmentation limits and the experimental status of weighted G3. `config/pipeline_config.json` is a descriptive record of fixed methodology, not a runtime tuning interface; the authoritative implementation fixes these values.

## Stage 2: analyze a new Excel dataset

The adapter accepts **one application per dataset** and always performs fresh extraction; it does not read the research feature or pair-score caches. The application ID is supplied with `--app`; identifiers of the form `APP` followed by digits are reserved for the research applications, so use an ID such as `MYAPP`. Existing screen IDs are preserved. All navigation and role references are selected across the application, including other flows.

For a new workbook, create these three sheets with the following exact column names in the first row (case-insensitive). A `Navigation` sheet with its headers and no data rows is valid.

| Sheet | Required columns | Optional columns |
|---|---|---|
| `Screens` | `screen_id`, `flow_id`, `role_l1`, `filename` | `screen_name`, `screen_description`, `screen_order`, `role_l2`, `app_id` |
| `Navigation` | `source_screen`, `target_screen` | `action`, `navigation_evidence`, `notes`, `app_id`, `source_app`, `target_app` |
| `Flows` | `flow_id`, `flow_name` | `flow_description`, `task_goal` |

Every screen and flow ID must be unique, each screen's flow must exist in `Flows`, and each directed navigation edge must reference two distinct existing screens. Duplicate directed edges are rejected; reverse edges are never inferred. `role_l1` is required, normalized by trimming and case-folding as in the verified method; `unknown`, `ambiguous`, `none` and `n/a` are accepted as unknown and cannot supply role context. `role_l2` is retained as metadata and is not used in scoring. If `screen_order` is used in a flow, supply a unique numeric value for every screen in that flow; otherwise workbook row order is used and reported as a warning.

The `filename` is a path relative to the screenshots directory, must remain inside it, and must identify a readable image. By default the adapter uses `<dataset-root>/screenshots` if it exists, otherwise the dataset root; `--screenshots` overrides that choice. It validates the image bytes and records SHA-256 hashes. Byte-identical files with different screen IDs remain distinct identities and trigger a warning; decide explicitly whether this is appropriate for the dataset.

The supplied legacy workbook format is also supported when it contains `01_Screens` and `03_Navigation` with the original research headers. It requires verified role and navigation records and exactly one image whose filename stem equals each `Screen ID`, searched under the screenshot root. It reads the recorded `flow_id` and source application, but the workbook does not contain flow names: those are exported as null, with a warning. Row order is used when no explicit order exists. The external `--app` ID names the new analysis and does not rename the source screenshot IDs. Source role and flow metadata are not inferred from the image.

From the dataset root, global options must precede `pair` or `flow`. Choose a **new, non-existing** output directory for each run:

```sh
PYTHONPATH=FINAL/g3_pipeline/src .venv/bin/python -m g3_pipeline.cli \
  --dataset-root FINAL/g3_pipeline/my_application \
  --workbook 'FINAL/g3_pipeline/my_application/App_01_Mobile UI Dataset — Screens & Navigation.xlsx' \
  --output FINAL/g3_pipeline/my_application/my_flow_output \
  flow --app MYAPP --flow APP01-FLOW01 --scope all

PYTHONPATH=FINAL/g3_pipeline/src .venv/bin/python -m g3_pipeline.cli \
  --dataset-root /path/to/new_application --workbook /path/to/new_application/application_metadata.xlsx \
  --output /path/to/new_application/pair_output \
  pair --app MYAPP --screen-a S01 --screen-b S02
```

Use `--scope consecutive` for documented within-flow directed edges or `--scope all` for all unordered pairs. Navigation can include documented cross-flow edges, which supply application-wide context but do not become within-flow target transitions. Pair and flow commands both export validation, normalized metadata, fresh screen features, all application Traditional and G3 pair scores, the selected analysis JSON/CSV, and an execution log. No flow-level score is produced. Larger applications take longer because all application pairs are computed.

Traditional and G3 are similarities: higher values indicate greater similarity according to these computational descriptors, not a validated consistency classification. G3 blends Traditional with the available navigation and role contexts. If either context is unavailable its weight returns to Traditional, and the output records a warning. The review queue sorts ascending by G3 for descriptive inspection only.

Errors in new-dataset analysis are written to stderr as JSON with `status`, `code`, and `message`, and exit status 2. For example, `MISSING_SHEET` means a required sheet is absent, `INVALID_COLUMNS` identifies missing headers, `MISSING_SCREENSHOT` or `UNREADABLE_SCREENSHOT` identifies an image to fix, `INVALID_FLOW` indicates an undeclared flow, and `DUPLICATE_NAVIGATION` or `UNKNOWN_NAVIGATION_SCREEN` identifies an edge to correct. `OUTPUT_EXISTS` requires a new directory; the adapter never overwrites an earlier result. The verified vendor modules and existing Traditional/G3 functions are reused without numerical changes.

## Visual dashboard

Install the project dependencies in the workspace environment (`.venv/bin/python -m pip install -e FINAL/g3_pipeline`), then start the dashboard from the dataset root:

```sh
PYTHONPATH=FINAL/g3_pipeline/src .venv/bin/streamlit run FINAL/g3_pipeline/dashboard/app.py --server.address 127.0.0.1
```

Open the local URL printed by Streamlit. Use **How scoring works** in the sidebar for the step-by-step guide. Select **Existing dataset** and **Validate dataset** to explore `my_application`, then choose a flow and scope and select **Analyze flow**. The supplied dataset's byte-identical screenshots remain separate IDs, as confirmed by the dataset owner. Flow names and explicit screen ordering are absent; the dashboard labels the displayed sequence as workbook order.

For a new dataset, select **Upload dataset**. Choose either an `.xlsx` workbook plus images, or a ZIP containing exactly one workbook and the referenced screenshots. The sheet and column contract is documented in the Stage 2 section above. Individual image uploads are placed under `screenshots/` by filename; use a ZIP when workbook paths include nested folders. ZIPs reject absolute/traversal paths, symbolic links, duplicate paths, unsupported file types, more than 2,000 entries or more than 250 MB uncompressed. Uploaded data stays in an isolated temporary directory; use **Clear uploaded data** when finished. If a session ends without clearing it, its temporary files can remain in the operating system's temporary directory.

The dashboard displays the backend's application-wide context, a descriptive ascending-G3 review queue, pair-level evidence and full-precision downloads. It does not classify consistency or calculate a flow-level score. G3 is computed with the existing fixed weights and fallback; the interface does not alter the scoring modules. Fresh analysis calculates all application pairs for the report, so larger datasets may take time. Data and results remain local to the running Streamlit server; do not expose the server publicly without adding appropriate access controls and deployment safeguards.

The dashboard flags scores below 0.50 separately for Traditional and G3, and highlights low component scores. This illustrative review threshold is not validated. The review queue ranks pairs by their measured scores, and can be sorted by G3, Traditional, color, density, or layout. Ranking is relative to the selected flow and does not establish a design violation. The downloaded review queue includes the whole flow ordered by G3, independently of on-screen filters.

## How the analyzer works

The analyzer compares **pairs of screens** in one application. It produces a visual-only Traditional similarity and a context-weighted G3 similarity. Both range from 0 to 1: higher means more similar according to the measured features. They are not direct measures of usability, design quality, or overall flow consistency.

### 1. Read and validate the dataset

The user supplies an Excel workbook and screenshots, separately or in a ZIP. The workbook describes screen IDs, flows, level-1 functional roles, and directed navigation links. The analyzer validates the workbook structure, unique identifiers, referenced images, flow membership, and navigation endpoints. An empty Navigation sheet is allowed. See the dataset format section for the full schema and supported legacy format.

After validation, the user chooses a flow and a pair scope: all distinct pairs within that flow, or only its documented consecutive transitions. For a flow with $n$ screens, the all-pairs scope has $n(n-1)/2$ unordered pairs. Context references may come from other flows in the **same application**. The new-dataset workflow extracts fresh features; it does not use the original research score cache.

### 2. Prepare each screenshot and extract features

1. Apply EXIF orientation, composite transparency on white, and resize proportionally to a maximum side of 512 pixels without enlarging the image. Images must be at least 8 pixels in each dimension after preparation.
2. Use up to five dominant colors and their proportions to represent the image palette. Colors are converted to CIELAB for perceptual comparison.
3. Estimate the background and create a foreground mask. A conditional correction can remove large smooth gradient backgrounds from that mask. Foreground coverage is the fraction of image pixels in the corrected mask.
4. Convert the image to grayscale, blur it, and apply Canny edge detection. Edge density is the fraction of image pixels identified as edges; it is computed independently of the corrected mask.
5. Find foreground components, construct their bounding boxes, and represent their coverage in a **4-column × 8-row grid**. Each screen has a 32-value layout vector. The corrected mask affects foreground coverage and layout, while the palette and edge density remain unchanged by that correction.

### 3. Calculate Traditional visual similarity

For screens $a$ and $b$, the analyzer computes three visual scores:

**Color.** Each screen's palette is a distribution of colors and proportions. The distance between palettes is balanced earth mover's distance (EMD), using CIEDE2000 as the cost of transporting color mass:

$$
d_{color} = \min_{f_{ij} \geq 0} \sum_{i,j} f_{ij}\,\Delta E_{00}(c_i,c_j),
\quad \sum_j f_{ij}=p_i,\quad \sum_i f_{ij}=q_j
$$

Here $p_i$ and $q_j$ are palette proportions and $f_{ij}$ is the amount transported between colors. The fixed scale $\tau=10$ converts the distance into a similarity:

$$
C(a,b)=e^{-d_{color}/10}
$$

**Density.** Let $F_a,F_b$ be foreground coverage and $E_a,E_b$ edge density. Foreground similarity uses the absolute difference. Edge similarity uses the M1 ratio, with two zero edge densities treated as identical:

$$
S_F=1-|F_a-F_b|,\qquad
S_E=\begin{cases}1,&\max(E_a,E_b)=0\\[2pt]\frac{\min(E_a,E_b)}{\max(E_a,E_b)},&\text{otherwise}\end{cases},\qquad
D(a,b)=\frac{S_F+S_E}{2}
$$

**Layout.** Let $L_{a,k}$ and $L_{b,k}$ be occupancy values in corresponding grid cells. Layout similarity is one minus their mean absolute difference:

$$
L(a,b)=1-\frac{1}{32}\sum_{k=1}^{32}|L_{a,k}-L_{b,k}|
$$

The **Traditional** composite gives color, density, and layout equal weight:

$$
T(a,b)=\frac{C(a,b)+D(a,b)+L(a,b)}{3}
$$

### 4. Calculate navigation and role context

The application metadata forms a directed navigation graph. For target pair $(a,b)$, the analyzer compares predecessors of $a$ with predecessors of $b$, and successors of $a$ with successors of $b$. A neighbor comparison is eligible only when the two neighbor screens are distinct and share the same **known level-1 role**. Let $P(a,b)$ be the resulting collection of eligible directional comparisons; their Traditional scores are averaged:

$$
N(a,b)=\frac{1}{|P(a,b)|}\sum_{(u,v)\in P(a,b)} T(u,v)
$$

If there are no eligible comparisons, navigation context is unavailable. A direct link between the target screens alone does not guarantee an eligible comparison. The same screen comparison can contribute separately for different directions if it occurs in both.

For **role context**, each target is compared with other screens in the application that have the same known level-1 role, excluding both target screens. For endpoint $x\in\{a,b\}$, let $Q_x$ be that reference set:

$$
R_x=\frac{1}{|Q_x|}\sum_{z\in Q_x}T(x,z),\qquad
R(a,b)=\frac{1}{|A|}\sum_{x\in A}R_x,\quad A=\{x\in\{a,b\}:|Q_x|>0\}
$$

If only one endpoint has references, its mean alone is used. If neither does, role context is unavailable. Level-2 roles are retained as metadata but are not used in these calculations. Context scores compare reference screens and can therefore raise **or** lower the result relative to the target pair's visual similarity.

### 5. Blend the weighted G3 score

When both context scores are available, the fixed weights are 50% Traditional, 30% navigation, and 20% role:

$$
G3(a,b)=0.50T(a,b)+0.30N(a,b)+0.20R(a,b)
$$

When a context is unavailable, its weight returns to Traditional:

| Available context | Calculation |
|---|---|
| Navigation and role | $0.50T+0.30N+0.20R$ |
| Navigation only | $0.70T+0.30N$ |
| Role only | $0.80T+0.20R$ |
| Neither | $T$ |

For example, if $T=0.5658$, $N=0.9257$, and $R=0.9101$, then $G3\approx0.7426$. A relatively high G3 does not erase a low visual component: inspect the individual scores and images together.

### 6. Review and export

The dashboard presents a review queue, individual scores, reference evidence, and side-by-side screenshots. Each available score below **0.50** receives a low-score warning; this threshold is illustrative and has not been validated as a consistency judgment. Unavailable context scores are not flagged as low. The queue can be filtered for Traditional, G3, or both warnings, among other criteria.

Exports include the full-precision pair scores, full-flow review queue, dataset validation and provenance, and context reference evidence. The downloaded queue contains the full selected flow ordered by G3; on-screen filters do not change it. The system does not calculate a single score for an entire flow. Uploaded data is processed on the server running the app; temporary files may remain after a session ends.
