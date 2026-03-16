"""
Dell Bulk Warranty Lookup — Streamlit App
------------------------------------------
Run with:
    pip install streamlit requests pandas
    streamlit run dell_warranty_app.py
"""

import time
import json
import io
from datetime import datetime, date

import requests
import pandas as pd
import streamlit as st

# ── Page Config ──────────────────────────────────────────────────────────────

st.set_page_config(
    page_title="Dell Warranty Lookup",
    page_icon="🖥️",
    layout="wide",
    initial_sidebar_state="collapsed",
)

# ── Custom CSS ───────────────────────────────────────────────────────────────

st.markdown("""
<style>
@import url('https://fonts.googleapis.com/css2?family=IBM+Plex+Mono:wght@400;600&family=IBM+Plex+Sans:wght@300;400;600&display=swap');

html, body, [class*="css"] {
    font-family: 'IBM Plex Sans', sans-serif;
}

/* Page background */
.stApp {
    background-color: #0f1117;
    color: #e0e0e0;
}

/* Header */
.app-header {
    border-bottom: 1px solid #00b4d8;
    padding-bottom: 1rem;
    margin-bottom: 2rem;
}
.app-title {
    font-family: 'IBM Plex Mono', monospace;
    font-size: 1.8rem;
    font-weight: 600;
    color: #00b4d8;
    letter-spacing: -0.02em;
    margin: 0;
}
.app-subtitle {
    font-size: 0.85rem;
    color: #666;
    margin-top: 0.25rem;
    font-family: 'IBM Plex Mono', monospace;
}

/* Stat cards */
.stat-grid {
    display: grid;
    grid-template-columns: repeat(4, 1fr);
    gap: 1rem;
    margin-bottom: 2rem;
}
.stat-card {
    background: #1a1d27;
    border: 1px solid #2a2d3a;
    border-radius: 6px;
    padding: 1.2rem 1.4rem;
}
.stat-card.active { border-left: 3px solid #2ecc71; }
.stat-card.expired { border-left: 3px solid #e74c3c; }
.stat-card.expiring { border-left: 3px solid #f39c12; }
.stat-card.total { border-left: 3px solid #00b4d8; }
.stat-label {
    font-family: 'IBM Plex Mono', monospace;
    font-size: 0.7rem;
    color: #666;
    text-transform: uppercase;
    letter-spacing: 0.08em;
    margin-bottom: 0.4rem;
}
.stat-value {
    font-family: 'IBM Plex Mono', monospace;
    font-size: 2rem;
    font-weight: 600;
    color: #e0e0e0;
    line-height: 1;
}

/* Tag input area */
.stTextArea textarea {
    font-family: 'IBM Plex Mono', monospace !important;
    font-size: 0.85rem !important;
    background-color: #1a1d27 !important;
    border: 1px solid #2a2d3a !important;
    color: #e0e0e0 !important;
    border-radius: 6px !important;
}
.stTextArea textarea:focus {
    border-color: #00b4d8 !important;
    box-shadow: none !important;
}

/* Buttons */
.stButton > button {
    font-family: 'IBM Plex Mono', monospace !important;
    font-weight: 600 !important;
    font-size: 0.85rem !important;
    letter-spacing: 0.05em !important;
    text-transform: uppercase !important;
    background-color: #00b4d8 !important;
    color: #0f1117 !important;
    border: none !important;
    border-radius: 4px !important;
    padding: 0.5rem 1.5rem !important;
    transition: background-color 0.2s !important;
}
.stButton > button:hover {
    background-color: #0096c7 !important;
}

/* Download button */
.stDownloadButton > button {
    font-family: 'IBM Plex Mono', monospace !important;
    font-size: 0.8rem !important;
    letter-spacing: 0.05em !important;
    background-color: transparent !important;
    color: #00b4d8 !important;
    border: 1px solid #00b4d8 !important;
    border-radius: 4px !important;
}

/* Status badges inline */
.badge-active {
    background-color: #1a3a2a;
    color: #2ecc71;
    padding: 2px 8px;
    border-radius: 3px;
    font-size: 0.75rem;
    font-family: 'IBM Plex Mono', monospace;
}
.badge-expired {
    background-color: #3a1a1a;
    color: #e74c3c;
    padding: 2px 8px;
    border-radius: 3px;
    font-size: 0.75rem;
    font-family: 'IBM Plex Mono', monospace;
}
.badge-expiring {
    background-color: #3a2a1a;
    color: #f39c12;
    padding: 2px 8px;
    border-radius: 3px;
    font-size: 0.75rem;
    font-family: 'IBM Plex Mono', monospace;
}
.badge-error {
    background-color: #2a2a2a;
    color: #888;
    padding: 2px 8px;
    border-radius: 3px;
    font-size: 0.75rem;
    font-family: 'IBM Plex Mono', monospace;
}

/* Dataframe */
.stDataFrame {
    border: 1px solid #2a2d3a !important;
    border-radius: 6px !important;
}

/* Section labels */
.section-label {
    font-family: 'IBM Plex Mono', monospace;
    font-size: 0.7rem;
    color: #666;
    text-transform: uppercase;
    letter-spacing: 0.1em;
    margin-bottom: 0.5rem;
}

/* Info/warning boxes */
.stAlert {
    border-radius: 6px !important;
    font-family: 'IBM Plex Sans', sans-serif !important;
}

/* Progress bar */
.stProgress > div > div {
    background-color: #00b4d8 !important;
}

/* File uploader */
.stFileUploader {
    background-color: #1a1d27 !important;
    border: 1px dashed #2a2d3a !important;
    border-radius: 6px !important;
}

/* Expander */
.streamlit-expanderHeader {
    font-family: 'IBM Plex Mono', monospace !important;
    font-size: 0.8rem !important;
    color: #888 !important;
}
</style>
""", unsafe_allow_html=True)


# ── Constants ────────────────────────────────────────────────────────────────

DELL_API_URL = "https://apigtwb2c.us.dell.com/PROD/sbil/eapi/v5/asset-entitlements"
HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/120.0.0.0 Safari/537.36"
    ),
    "Accept": "application/json",
    "Referer": "https://www.dell.com/support/home/",
}
BATCH_SIZE = 10
REQUEST_DELAY = 0.8
EXPIRING_DAYS = 90


# ── API & Parsing ─────────────────────────────────────────────────────────────

def fetch_warranty_batch(tags: list[str]) -> list[dict]:
    try:
        resp = requests.get(
            DELL_API_URL,
            params={"servicetags": ",".join(tags), "Method": "GET"},
            headers=HEADERS,
            timeout=15,
        )
        resp.raise_for_status()
        return resp.json()
    except Exception:
        return []


def parse_entitlement(entry: dict) -> dict:
    tag = entry.get("serviceTag", "").upper()
    product = entry.get("productLineDescription", "")
    model = entry.get("productLobDescription", "")
    ship_date = (entry.get("shipDate") or "")[:10]
    entitlements = entry.get("entitlements", [])
    today = date.today()
    best = None
    all_lines = []

    for ent in entitlements:
        desc = ent.get("serviceLevelDescription", "")
        start = (ent.get("startDate") or "")[:10]
        end = (ent.get("endDate") or "")[:10]
        all_lines.append(f"{desc} ({start} → {end})")
        if end:
            try:
                end_dt = datetime.strptime(end, "%Y-%m-%d").date()
                if best is None or end_dt > datetime.strptime(best["Warranty End"], "%Y-%m-%d").date():
                    days_left = (end_dt - today).days
                    if days_left < 0:
                        status = "Expired"
                    elif days_left <= EXPIRING_DAYS:
                        status = "Expiring Soon"
                    else:
                        status = "Active"
                    best = {
                        "Warranty Type": desc,
                        "Warranty Start": start,
                        "Warranty End": end,
                        "Status": status,
                        "Days Remaining": days_left,
                    }
            except ValueError:
                pass

    if not best:
        best = {
            "Warranty Type": "—",
            "Warranty Start": "—",
            "Warranty End": "—",
            "Status": "Unknown",
            "Days Remaining": None,
        }

    return {
        "Service Tag": tag,
        "Product Line": product,
        "Model": model,
        "Ship Date": ship_date,
        **best,
        "All Entitlements": " | ".join(all_lines),
        "Lookup Status": "OK",
    }


def build_error_row(tag: str, reason: str) -> dict:
    return {
        "Service Tag": tag,
        "Product Line": "—",
        "Model": "—",
        "Ship Date": "—",
        "Warranty Type": "—",
        "Warranty Start": "—",
        "Warranty End": "—",
        "Status": "Error",
        "Days Remaining": None,
        "All Entitlements": "—",
        "Lookup Status": reason,
    }


def run_lookup(tags: list[str]) -> pd.DataFrame:
    results = []
    found = set()
    batches = [tags[i:i+BATCH_SIZE] for i in range(0, len(tags), BATCH_SIZE)]
    total = len(batches)

    progress_bar = st.progress(0, text="Starting lookup...")
    status_text = st.empty()

    for i, batch in enumerate(batches):
        status_text.markdown(
            f'<p style="font-family:\'IBM Plex Mono\',monospace;font-size:0.8rem;color:#666;">'
            f'Querying batch {i+1}/{total}: {", ".join(batch)}</p>',
            unsafe_allow_html=True
        )
        raw = fetch_warranty_batch(batch)
        if raw:
            for entry in raw:
                row = parse_entitlement(entry)
                results.append(row)
                found.add(row["Service Tag"])
        else:
            for tag in batch:
                results.append(build_error_row(tag, "API error"))
                found.add(tag)

        progress_bar.progress((i + 1) / total, text=f"Batch {i+1} of {total} complete")
        if i < total - 1:
            time.sleep(REQUEST_DELAY)

    for tag in tags:
        if tag not in found:
            results.append(build_error_row(tag, "Not found"))

    progress_bar.empty()
    status_text.empty()

    return pd.DataFrame(results)


def parse_input_tags(raw_text: str) -> list[str]:
    tags = []
    for line in raw_text.strip().splitlines():
        tag = line.strip().upper()
        if tag and not tag.startswith("#"):
            tags.append(tag)
    seen = set()
    return [t for t in tags if not (t in seen or seen.add(t))]


# ── Header ───────────────────────────────────────────────────────────────────

st.markdown("""
<div class="app-header">
    <p class="app-title">◈ DELL WARRANTY LOOKUP</p>
    <p class="app-subtitle">bulk service tag checker — no account required</p>
</div>
""", unsafe_allow_html=True)


# ── Input Section ─────────────────────────────────────────────────────────────

col_input, col_upload = st.columns([2, 1], gap="large")

with col_input:
    st.markdown('<p class="section-label">Paste Service Tags</p>', unsafe_allow_html=True)
    raw_tags = st.text_area(
        label="tags",
        label_visibility="collapsed",
        placeholder="ABC1234\nXYZ5678\nDEF9012\n...",
        height=200,
        key="tag_input",
    )

with col_upload:
    st.markdown('<p class="section-label">Or Upload CSV / TXT</p>', unsafe_allow_html=True)
    uploaded_file = st.file_uploader(
        label="upload",
        label_visibility="collapsed",
        type=["csv", "txt"],
        key="file_upload",
    )
    if uploaded_file:
        if uploaded_file.name.endswith(".csv"):
            try:
                df_upload = pd.read_csv(uploaded_file)
                col_match = next(
                    (c for c in df_upload.columns
                     if c.lower().replace(" ", "") in ["servicetag", "tag", "servicetags"]),
                    None
                )
                if col_match:
                    file_tags = "\n".join(df_upload[col_match].dropna().astype(str).str.strip().tolist())
                    st.success(f"✓ Loaded {len(df_upload)} tags from **{uploaded_file.name}**")
                    if not raw_tags.strip():
                        raw_tags = file_tags
                else:
                    st.error(f"No service tag column found. Columns: {list(df_upload.columns)}")
            except Exception as e:
                st.error(f"Error reading CSV: {e}")
        else:
            content = uploaded_file.read().decode("utf-8")
            file_tags = "\n".join([l.strip() for l in content.splitlines() if l.strip()])
            count = len([l for l in content.splitlines() if l.strip() and not l.strip().startswith("#")])
            st.success(f"✓ Loaded {count} tags from **{uploaded_file.name}**")
            if not raw_tags.strip():
                raw_tags = file_tags

    st.markdown('<p class="section-label" style="margin-top:1rem;">CSV must have a column named<br><code>ServiceTag</code>, <code>service_tag</code>, or <code>Tag</code></p>', unsafe_allow_html=True)

# ── Run Button ────────────────────────────────────────────────────────────────

tags = parse_input_tags(raw_tags) if raw_tags.strip() else []

col_btn, col_info = st.columns([1, 3])
with col_btn:
    run = st.button("▶  Run Lookup", disabled=len(tags) == 0, use_container_width=True)
with col_info:
    if tags:
        st.markdown(
            f'<p style="font-family:\'IBM Plex Mono\',monospace;font-size:0.8rem;color:#666;margin-top:0.6rem;">'
            f'{len(tags)} tag(s) queued · {len(tags)//BATCH_SIZE + (1 if len(tags)%BATCH_SIZE else 0)} batch(es)</p>',
            unsafe_allow_html=True
        )

st.markdown("---")

# ── Results ───────────────────────────────────────────────────────────────────

if run and tags:
    with st.spinner(""):
        df = run_lookup(tags)
    st.session_state["results_df"] = df

if "results_df" in st.session_state:
    df = st.session_state["results_df"]
    today = date.today()

    total = len(df)
    active = len(df[df["Status"] == "Active"])
    expiring = len(df[df["Status"] == "Expiring Soon"])
    expired = len(df[df["Status"] == "Expired"])

    # Stats
    st.markdown(f"""
    <div class="stat-grid">
        <div class="stat-card total">
            <div class="stat-label">Total Devices</div>
            <div class="stat-value">{total}</div>
        </div>
        <div class="stat-card active">
            <div class="stat-label">Active Warranty</div>
            <div class="stat-value">{active}</div>
        </div>
        <div class="stat-card expiring">
            <div class="stat-label">Expiring ≤90 Days</div>
            <div class="stat-value">{expiring}</div>
        </div>
        <div class="stat-card expired">
            <div class="stat-label">Expired</div>
            <div class="stat-value">{expired}</div>
        </div>
    </div>
    """, unsafe_allow_html=True)

    # Filter controls
    col_f1, col_f2, col_search = st.columns([1, 1, 2])
    with col_f1:
        status_filter = st.selectbox(
            "Filter by status",
            ["All", "Active", "Expiring Soon", "Expired", "Unknown", "Error"],
            key="status_filter"
        )
    with col_f2:
        sort_col = st.selectbox(
            "Sort by",
            ["Warranty End", "Service Tag", "Days Remaining", "Status"],
            key="sort_col"
        )
    with col_search:
        search = st.text_input("Search service tag / model", key="search", placeholder="e.g. ABC1234 or Latitude")

    # Apply filters
    display_df = df.copy()
    if status_filter != "All":
        display_df = display_df[display_df["Status"] == status_filter]
    if search:
        mask = (
            display_df["Service Tag"].str.contains(search.upper(), na=False) |
            display_df["Model"].str.contains(search, case=False, na=False) |
            display_df["Product Line"].str.contains(search, case=False, na=False)
        )
        display_df = display_df[mask]

    # Sort
    if sort_col == "Days Remaining":
        display_df = display_df.sort_values("Days Remaining", na_position="last")
    elif sort_col == "Warranty End":
        display_df = display_df.sort_values("Warranty End", na_position="last")
    else:
        display_df = display_df.sort_values(sort_col)

    # Display columns (drop verbose columns for the table)
    show_cols = ["Service Tag", "Product Line", "Model", "Ship Date",
                 "Warranty Type", "Warranty Start", "Warranty End",
                 "Status", "Days Remaining", "Lookup Status"]

    # Style the dataframe
    def color_status(val):
        colors = {
            "Active": "color: #2ecc71",
            "Expiring Soon": "color: #f39c12",
            "Expired": "color: #e74c3c",
            "Unknown": "color: #888888",
            "Error": "color: #888888",
        }
        return colors.get(val, "")

    def color_days(val):
        if val is None or (isinstance(val, float) and pd.isna(val)):
            return "color: #888888"
        try:
            v = int(val)
            if v < 0:
                return "color: #e74c3c"
            elif v <= 90:
                return "color: #f39c12"
            else:
                return "color: #2ecc71"
        except Exception:
            return ""

    styled = (
        display_df[show_cols]
        .style
        .applymap(color_status, subset=["Status"])
        .applymap(color_days, subset=["Days Remaining"])
        .set_properties(**{
            "font-family": "'IBM Plex Mono', monospace",
            "font-size": "12px",
        })
    )

    st.markdown(f'<p class="section-label">Results — {len(display_df)} of {total} shown</p>', unsafe_allow_html=True)
    st.dataframe(styled, use_container_width=True, height=450)

    # Expanders for devices needing attention
    expiring_df = df[df["Status"] == "Expiring Soon"].sort_values("Days Remaining")
    if not expiring_df.empty:
        with st.expander(f"⚠️  {len(expiring_df)} device(s) expiring within 90 days"):
            for _, row in expiring_df.iterrows():
                st.markdown(
                    f'`{row["Service Tag"]}` — **{row["Model"]}** — expires **{row["Warranty End"]}** '
                    f'({int(row["Days Remaining"])} days)'
                )

    # Export
    st.markdown("---")
    col_dl1, col_dl2, _ = st.columns([1, 1, 3])

    csv_buffer = io.StringIO()
    df.to_csv(csv_buffer, index=False)
    with col_dl1:
        st.download_button(
            label="⬇  Download Full CSV",
            data=csv_buffer.getvalue(),
            file_name=f"dell_warranty_{datetime.now().strftime('%Y%m%d_%H%M')}.csv",
            mime="text/csv",
            use_container_width=True,
        )

    if not expiring_df.empty:
        exp_buffer = io.StringIO()
        expiring_df.to_csv(exp_buffer, index=False)
        with col_dl2:
            st.download_button(
                label="⬇  Download Expiring Only",
                data=exp_buffer.getvalue(),
                file_name=f"dell_expiring_{datetime.now().strftime('%Y%m%d_%H%M')}.csv",
                mime="text/csv",
                use_container_width=True,
            )

    # Reset
    st.markdown("")
    if st.button("↺  Clear Results"):
        del st.session_state["results_df"]
        st.rerun()

# ── Footer ────────────────────────────────────────────────────────────────────
st.markdown("""
<div style="margin-top:3rem;padding-top:1rem;border-top:1px solid #2a2d3a;">
    <p style="font-family:'IBM Plex Mono',monospace;font-size:0.7rem;color:#444;text-align:center;">
        Uses Dell's public entitlements API · No account required · Rate-limited to be polite
    </p>
</div>
""", unsafe_allow_html=True)
