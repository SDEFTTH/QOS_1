from __future__ import annotations

from io import BytesIO
from pathlib import Path
from datetime import datetime
import calendar
import re
import zipfile

import pandas as pd
import streamlit as st
from reportlab.lib.pagesizes import A4
from reportlab.lib.units import mm
from reportlab.lib import colors
from reportlab.pdfgen import canvas
from reportlab.lib.utils import ImageReader
from pypdf import PdfWriter

APP_DIR = Path(__file__).resolve().parent
LOGO_PATH = APP_DIR / "assets" / "BSNL_Logo.png"

st.set_page_config(page_title="BSNL FTTH QoS Certificate Generator", page_icon="📄", layout="wide")

REQUIRED_COLUMNS = ["Franchisee_Name", "BBM_Name", "BBM_Designation", "AGM_Name", "AGM_Designation"]
OPTIONAL_COLUMNS = ["Penalty", "Remarks", "BBM_Signature_File", "AGM_Signature_File"]


def clean(value, default=""):
    if pd.isna(value):
        return default
    value = str(value).strip()
    return default if value.lower() in ("", "nan", "none") else value


def safe_name(value):
    value = clean(value, "Unknown")
    value = re.sub(r'[<>:"/\\\\|?*]+', "_", value)
    value = re.sub(r"\s+", " ", value)
    return value[:90] or "Unknown"


def month_dates(year: int, month: int):
    last_day = calendar.monthrange(year, month)[1]
    return datetime(year, month, 1), datetime(year, month, last_day)


def fit_image(c, image_bytes, x, y, max_w, max_h):
    if not image_bytes:
        return
    try:
        img = ImageReader(BytesIO(image_bytes))
        iw, ih = img.getSize()
        scale = min(max_w / iw, max_h / ih)
        w, h = iw * scale, ih * scale
        c.drawImage(img, x + (max_w - w) / 2, y + (max_h - h) / 2,
                    width=w, height=h, preserveAspectRatio=True, mask="auto")
    except Exception:
        pass


def wrap_text(c, text, x, y, max_width, font="Helvetica", size=11.5, line_gap=7 * mm):
    c.setFont(font, size)
    lines, current = [], ""
    for word in str(text).split():
        candidate = (current + " " + word).strip()
        if c.stringWidth(candidate, font, size) <= max_width:
            current = candidate
        else:
            if current:
                lines.append(current)
            current = word
    if current:
        lines.append(current)
    for line in lines:
        c.drawString(x, y, line)
        y -= line_gap
    return y


def signature_for(row_value, uploaded_signatures):
    # Excel stores a filename (or relative path); uploaded file is matched by basename.
    filename = Path(clean(row_value)).name.lower()
    return uploaded_signatures.get(filename)


def make_certificate(row, start_date, end_date, generated_at, logo_bytes, signatures):
    buffer = BytesIO()
    page_w, page_h = A4
    c = canvas.Canvas(buffer, pagesize=A4)
    left, right = 20 * mm, page_w - 20 * mm

    # BSNL logo at top-left on every certificate page.
    fit_image(c, logo_bytes, left, page_h - 38 * mm, 29 * mm, 26 * mm)

    c.setFont("Helvetica-Bold", 16)
    c.drawCentredString(page_w / 2, page_h - 28 * mm, "QoS Certificate")
    c.setFont("Helvetica", 10)
    c.drawRightString(right, page_h - 28 * mm, generated_at.strftime("%d-%m-%Y %H:%M"))

    franchisee = clean(row.get("Franchisee_Name"))
    sentence = (
        f"It is to certify that the services provided by {franchisee}, "
        f"from {start_date.strftime('%d-%m-%Y')} to {end_date.strftime('%d-%m-%Y')} "
        f"is satisfactory."
    )
    y = wrap_text(c, sentence, left, page_h - 51 * mm, page_w - 2 * left)
    y -= 5 * mm

    penalty = clean(row.get("Penalty"), "NIL")
    c.setFont("Helvetica", 11.5)
    c.drawString(left, y, f"Penalty: {penalty}")

    remarks = clean(row.get("Remarks"))
    if remarks:
        y -= 8 * mm
        y = wrap_text(
    c, f"Remarks: {remarks}",
    left, y, page_w - 2 * left,
    font="Helvetica", size=10, line_gap=5 * mm
        )
        y -= 5 * mm

    # Left signatory: BBM
    # Position signatures dynamically below the certificate text
    signature_y = max(55 * mm, y - 35 * mm)
    bbm_sig = signature_for(row.get("BBM_Signature_File"), signatures)
    fit_image(c, bbm_sig, left, signature_y + 2 * mm, 48 * mm, 16 * mm)
    c.setStrokeColor(colors.black)
    c.setLineWidth(0.7)
    c.line(left, signature_y, left + 48 * mm, signature_y)
    c.setFont("Helvetica-Bold", 10)
    c.drawString(left, signature_y - 7 * mm, clean(row.get("BBM_Name"), "BBM"))
    c.setFont("Helvetica", 9)
    c.drawString(left, signature_y - 13 * mm, clean(row.get("BBM_Designation"), "BBM"))

    # Right signatory: AGM. MT signatory is intentionally not included.
    agm_x = page_w - 75 * mm
    agm_sig = signature_for(row.get("AGM_Signature_File"), signatures)
    fit_image(c, agm_sig, agm_x, signature_y + 2 * mm, 48 * mm, 16 * mm)
    c.line(agm_x, signature_y, agm_x + 48 * mm, signature_y)
    c.setFont("Helvetica-Bold", 10)
    c.drawString(agm_x, signature_y - 7 * mm, clean(row.get("AGM_Name"), "AGM"))
    c.setFont("Helvetica", 9)
    c.drawString(agm_x, signature_y - 13 * mm, clean(row.get("AGM_Designation"), "AGM(FTTH)"))

    c.setFont("Helvetica-Oblique", 8.5)
    c.drawString(left, 17 * mm, f"Generated: {generated_at.strftime('%d-%m-%Y %H:%M')}")
    c.save()
    buffer.seek(0)
    return buffer.getvalue()



def generate_bbms(df, year, month, logo_bytes, signatures):
    start_date, end_date = month_dates(year, month)
    generated_at = datetime.now()
    output_files = {}

    for (agm, bbm), group in df.groupby(
        ["AGM_Name", "BBM_Name"],
        sort=True,
        dropna=False
    ):
        writer = PdfWriter()

        for _, row in group.iterrows():
            pdf_bytes = make_certificate(
                row,
                start_date,
                end_date,
                generated_at,
                logo_bytes,
                signatures
            )

            writer.append(BytesIO(pdf_bytes))

        final_buffer = BytesIO()
        writer.write(final_buffer)
        final_buffer.seek(0)

        filename = (
            f"QoS_{safe_name(bbm)}_"
            f"{start_date.strftime('%b_%Y')}.pdf"
        )

        archive_path = f"{safe_name(agm)}/{filename}"

        output_files[archive_path] = final_buffer.getvalue()

    return output_files, start_date, end_date



def make_zip(files):
    zipped = BytesIO()
    with zipfile.ZipFile(zipped, "w", zipfile.ZIP_DEFLATED) as zf:
        for filename, data in files.items():
            zf.writestr(filename, data)
    zipped.seek(0)
    return zipped.getvalue()


st.title("BSNL FTTH – Monthly QoS Certificate Generator")
st.caption("Upload the franchisee-to-BBM/AGM Excel mapping and authorized signature images. Generates one merged PDF per BBM.")

with st.sidebar:
    st.header("Certificate period")
    today = datetime.today()
    selected_month = st.selectbox("Month", list(range(1, 13)), index=today.month - 1,
                                  format_func=lambda m: calendar.month_name[m])
    selected_year = st.number_input("Year", min_value=2020, max_value=2100, value=today.year, step=1)
    st.divider()
    st.markdown("**Signature arrangement**")
    st.write("BBM: left side")
    st.write("AGM: right side")
    st.write("MT signature: not included")

col1, col2 = st.columns(2)
with col1:
    excel_upload = st.file_uploader("1. Upload Franchisee Mapping Excel (.xlsx)", type=["xlsx"])
with col2:
    signature_uploads = st.file_uploader(
        "2. Upload all BBM and AGM signature images",
        type=["png", "jpg", "jpeg"],
        accept_multiple_files=True,
        help="Filenames must match the signature filenames entered in the Excel sheet."
    )

logo_bytes = LOGO_PATH.read_bytes() if LOGO_PATH.exists() else None
if logo_bytes:
    st.image(logo_bytes, width=115)
else:
    st.error("BSNL logo is missing. Keep assets/BSNL_Logo.png in the GitHub repository.")

st.markdown("### Excel columns")
st.write("Required: `Franchisee_Name`, `BBM_Name`, `BBM_Designation`, `AGM_Name`, `AGM_Designation`.")
st.write("Optional: `Penalty`, `Remarks`, `BBM_Signature_File`, `AGM_Signature_File`.")
st.info(
    "In the two signature columns, enter the image filename, for example "
    "`BBM_Kiran.png` or `AGM_Srilatha.jpg`. Upload those exact image files above. "
    "The same signature filename can be repeated for multiple franchisees."
)

if excel_upload is not None:
    try:
        data = pd.read_excel(excel_upload, dtype=str).fillna("")
        missing = [col for col in REQUIRED_COLUMNS if col not in data.columns]
        if missing:
            st.error("Missing required Excel columns: " + ", ".join(missing))
            st.stop()
        data = data[data["Franchisee_Name"].astype(str).str.strip() != ""].copy()
        st.success(f"Loaded {len(data)} franchisee records.")
        st.dataframe(data, use_container_width=True, hide_index=True)

        signature_map = {}
        for uploaded in signature_uploads or []:
            signature_map[uploaded.name.lower()] = uploaded.getvalue()

        # Warn about signature filenames referenced in Excel but not uploaded.
        required_signature_names = set()
        for col in ("BBM_Signature_File", "AGM_Signature_File"):
            if col in data.columns:
                for val in data[col]:
                    name = Path(clean(val)).name.lower()
                    if name:
                        required_signature_names.add(name)
        missing_signatures = sorted(required_signature_names - set(signature_map))
        if missing_signatures:
            st.warning("These signature images are referenced in Excel but not uploaded: " +
                       ", ".join(missing_signatures) +
                       ". Their signature spaces will remain blank for physical signing.")

        st.write(f"Reporting period: **{month_dates(int(selected_year), int(selected_month))[0].strftime('%d-%m-%Y')} to {month_dates(int(selected_year), int(selected_month))[1].strftime('%d-%m-%Y')}**")

        if st.button("Generate BBM-wise QoS PDFs", type="primary", use_container_width=True):
            if not logo_bytes:
                st.error("Cannot generate certificates without assets/BSNL_Logo.png.")
            else:
                with st.spinner("Generating and merging BBM-wise PDFs..."):
                    pdf_files, start_date, end_date = generate_bbms(
                        data, int(selected_year), int(selected_month), logo_bytes, signature_map
                    )
                    zip_bytes = make_zip(pdf_files)
                st.success(f"Generated {len(pdf_files)} combined BBM PDF file(s).")
                st.download_button(
                    "Download all BBM-wise PDFs (ZIP)",
                    data=zip_bytes,
                    file_name=f"BSNL_QoS_{start_date.strftime('%b_%Y')}.zip",
                    mime="application/zip",
                    type="primary",
                    use_container_width=True
                )
                for filename, content in pdf_files.items():
                    st.download_button(
                        f"Download {Path(filename).name}",
                        data=content,
                        file_name=Path(filename).name,
                        mime="application/pdf",
                        key=f"download_{filename}"
                    )
    except Exception as exc:
        st.exception(exc)
else:
    st.markdown("Upload your mapping workbook to preview the franchisees and generate certificates.")
