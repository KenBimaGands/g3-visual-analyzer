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
