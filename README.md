# BSNL FTTH Monthly QoS Certificate Generator

A GitHub-ready Streamlit application for generating monthly BSNL FTTH QoS certificates.

## What it does

- Reads the franchisee / BBM / AGM mapping from an Excel workbook uploaded through the app.
- Accepts authorized BBM and AGM signature image uploads.
- Places the BSNL logo on every certificate page.
- Places BBM signature on the left and AGM signature on the right.
- Does not include an MT signature block.
- Creates one combined PDF per BBM (one page per franchisee).
- Keeps BBM PDFs grouped under the AGM folder inside the ZIP download.
- Automatically calculates the first and last date of the selected month.
- Prints the actual PDF generation date and time.

## Excel format

Required columns (use these exact column headings):

| Column | Example |
|---|---|
| `Franchisee_Name` | DNET COMMUNICATIONS |
| `BBM_Name` | E. KIRAN KUMAR |
| `BBM_Designation` | BBM |
| `AGM_Name` | AGM NAME |
| `AGM_Designation` | AGM(FTTH) |

Optional columns:

| Column | Purpose |
|---|---|
| `Penalty` | Defaults to NIL if blank |
| `Remarks` | Optional remarks |
| `BBM_Signature_File` | Signature image filename, e.g. `BBM_Kiran.png` |
| `AGM_Signature_File` | Signature image filename, e.g. `AGM_Name.jpg` |

One row per franchisee. If the same BBM or AGM signs for multiple franchisees, repeat the same signature filename in the relevant rows.

## Signature image matching

1. Enter the image filename in the Excel signature column, including extension.
2. In the Streamlit app, upload all those image files in the signature upload field.
3. The uploaded filename must match the Excel filename (case-insensitive).
4. Supported formats: PNG, JPG, JPEG.
5. If a signature image is not uploaded, the PDF retains the signatory name/designation and a blank signature area for physical signing.

Use only signature images authorized for official certificate use. The app inserts signature images as visible pictures; it does not create a cryptographic digital signature or independently approve certificates.

## Run locally

Python 3.10 or later is recommended.

```bash
pip install -r requirements.txt
streamlit run app.py
```

Open the local URL printed by Streamlit (usually http://localhost:8501).

## Publish on GitHub and deploy

1. Create a new GitHub repository, for example `bsnl-qos-certificate-generator`.
2. Upload `app.py`, `requirements.txt`, `README.md`, `.gitignore`, and the `assets/BSNL_Logo.png` file.
3. Commit and push the files.
4. For a browser-based deployment, connect the repository to Streamlit Community Cloud and set the main file path to `app.py`.
5. Open the deployed app URL and upload the mapping Excel and signature images each month.

GitHub stores the source code; it does not run the Streamlit application by itself. Streamlit Community Cloud (or another Python hosting service) runs the app.

## Output

The app downloads a ZIP such as `BSNL_QoS_Nov_2026.zip`. Inside it:

```text
AGM Name/
    QoS_BBM Name_Nov_2026.pdf
    QoS_Another BBM_Nov_2026.pdf
```

Each BBM PDF contains one certificate page per franchisee mapped to that BBM under that AGM.

## Privacy / official use

Signature images are sensitive official materials. Upload them only to a hosting environment approved by your organization. A public GitHub repository should contain the application code and BSNL logo only; do not commit the franchisee Excel workbook or signature images. Prefer a private repository and an approved deployment environment for operational use.
