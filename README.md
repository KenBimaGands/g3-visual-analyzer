# G3 Visual Analyzer

A Streamlit dashboard for comparing the visual features of mobile UI screenshots and reviewing contextual G3 scores.

## Run locally

```sh
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
streamlit run FINAL/g3_pipeline/dashboard/app.py
```

Upload an Excel metadata workbook and screenshots, either separately or together in a ZIP file. See [dataset requirements](FINAL/g3_pipeline/README.md#stage-2-analyze-a-new-excel-dataset) and the app’s **Prepare a dataset** guidance. No research dataset is included in this repository.

Scores below 0.50 are flagged for review using an illustrative, unvalidated threshold. See **How scoring works** in the app for methodology and limitations.

Uploaded files and generated results are processed on the server. Avoid uploading sensitive material to an untrusted deployment.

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
