"""
Dell Bulk Warranty Lookup — Streamlit App (Playwright / Web Scrape edition)
----------------------------------------------------------------------------
No Dell account required. Uses a headless browser to load Dell's public
warranty pages and intercepts the JSON responses the page fetches internally.

Setup (one time):
    pip install streamlit playwright pandas
    playwright install chromium

Run:
    streamlit run dell_warranty_app.py

Notes:
    - Each tag takes 5-15 seconds (full page load). Plan accordingly for large lists.
    - Headless Chromium runs locally — nothing is proxied through a third party.
    - If Dell changes their internal API shape, update the INTERCEPT_PATTERNS list.
"""

import io
import json
import time
from datetime import datetime, date

import pandas as pd
import streamlit as st

# ── Page Config ───────────────────────────────────────────────────────────────

st.set_page_config(
    page_title="Dell Warranty Lookup",
    page_icon="🖥️",
    layout="wide",
    initial_sidebar_state="collapsed",
)

# ── CSS ───────────────────────────────────────────────────────────────────────

st.markdown("""
<style>
@import url('https://fonts.googleapis.com/css2?family=IBM+Plex+Mono:wght@400;600&family=IBM+Plex+Sans:wght@300;400;600&display=swap');

html, body, [class*="css"] { font-family: 'IBM Plex Sans', sans-serif; }
.stApp { background-color: #0f1117; color: #e0e0e0; }

.app-header { border-bottom: 1px solid #00b4d8; padding-bottom: 1rem; margin-bottom: 2rem; }
.app-title { font-family: 'IBM Plex Mono', monospace; font-size: 1.8rem; font-weight: 600; color: #00b4d8; letter-spacing: -0.02em; margin: 0; }
.app-subtitle { font-size: 0.85rem; color: #666; margin-top: 0.25rem; font-family: 'IBM Plex Mono', monospace; }

.stat-grid { display: grid; grid-template-columns: repeat(4, 1fr); gap: 1rem; margin-bottom: 2rem; }
.stat-card { background: #1a1d27; border: 1px solid #2a2d3a; border-radius: 6px; padding: 1.2rem 1.4rem; }
.stat-card.active  { border-left: 3px solid #2ecc71; }
.stat-card.expired { border-left: 3px solid #e74c3c; }
.stat-card.expiring{ border-left: 3px solid #f39c12; }
.stat-card.total   { border-left: 3px solid #00b4d8; }
.stat-label { font-family: 'IBM Plex Mono', monospace; font-size: 0.7rem; color: #666; text-transform: uppercase; letter-spacing: 0.08em; margin-bottom: 0.4rem; }
.stat-value { font-family: 'IBM Plex Mono', monospace; font-size: 2rem; font-weight: 600; color: #e0e0e0; line-height: 1; }

.stTextArea textarea { font-family: 'IBM Plex Mono', monospace !important; font-size: 0.85rem !important; background-color: #1a1d27 !important; border: 1px solid #2a2d3a !important; color: #e0e0e0 !important; border-radius: 6px !important; }
.stTextArea textarea:focus { border-color: #00b4d8 !important; box-shadow: none !important; }
.stButton > button { font-family: 'IBM Plex Mono', monospace !important; font-weight: 600 !important; font-size: 0.85rem !important; letter-spacing: 0.05em !important; text-transform: uppercase !important; background-color: #00b4d8 !important; color: #0f1117 !important; border: none !important; border-radius: 4px !important; }
.stButton > button:hover { background-color: #0096c7 !important; }
.stDownloadButton > button { font-family: 'IBM Plex Mono', monospace !important; font-size: 0.8rem !important; background-color: transparent !important; color: #00b4d8 !important; border: 1px solid #00b4d8 !important; border-radius: 4px !important; }
.stProgress > div > div { background-color: #00b4d8 !important; }
.section-label { font-family: 'IBM Plex Mono', monospace; font-size: 0.7rem; color: #666; text-transform: uppercase; letter-spacing: 0.1em; margin-bottom: 0.5rem; }
</style>
""", unsafe_allow_html=True)


# ── Constants ─────────────────────────────────────────────────────────────────

DELL_WARRANTY_URL  = "https://www.dell.com/support/home/en-us/product-support/servicetag/{tag}/warranty"
PAGE_TIMEOUT_MS    = 30_000   # 30s max per page
INTERCEPT_TIMEOUT  = 20       # seconds to wait for the XHR we want
REQUEST_DELAY      = 2.0      # seconds between tags
EXPIRING_DAYS      = 90

# Fragments of Dell's internal XHR URLs that carry warranty JSON.
INTERCEPT_PATTERNS = [
    "asset-entitlements",
    "getassetwarranty",
    "warrantyinfo",
    "contractinfo",
    "entitlements",
]


# ── Playwright check ──────────────────────────────────────────────────────────

def _check_playwright() -> tuple[bool, str]:
    try:
        from playwright.sync_api import sync_playwright  # noqa: F401
        return True, ""
    except ImportError:
        return False, "not installed"


# ── Scraper ───────────────────────────────────────────────────────────────────

def scrape_tag(tag: str) -> dict:
    """
    Open Dell's warranty page for `tag` in headless Chromium.
    Strategy 1: intercept the internal XHR JSON response.
    Strategy 2: fall back to reading rendered DOM text.
    """
    from playwright.sync_api import sync_playwright, TimeoutError as PWTimeout

    captured: list[dict] = []

    def handle_response(response):
        if any(p in response.url.lower() for p in INTERCEPT_PATTERNS):
            try:
                data = response.json()
                captured.append({"url": response.url, "data": data})
            except Exception:
                pass

    with sync_playwright() as pw:
        browser = pw.chromium.launch(headless=True)
        ctx = browser.new_context(
            user_agent=(
                "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                "AppleWebKit/537.36 (KHTML, like Gecko) "
                "Chrome/120.0.0.0 Safari/537.36"
            ),
            viewport={"width": 1280, "height": 800},
        )
        page = ctx.new_page()
        page.on("response", handle_response)

        target_url = DELL_WARRANTY_URL.format(tag=tag.upper())

        try:
            page.goto(target_url, timeout=PAGE_TIMEOUT_MS, wait_until="domcontentloaded")

            # Wait up to INTERCEPT_TIMEOUT seconds for an XHR match
            deadline = time.time() + INTERCEPT_TIMEOUT
            while not captured and time.time() < deadline:
                time.sleep(0.4)
                try:
                    page.evaluate("() => window.scrollBy(0, 200)")
                except Exception:
                    break

            if captured:
                result = _parse_xhr(tag, captured)
            else:
                result = _parse_dom(tag, page)

        except PWTimeout:
            result = _error_row(tag, "Page timed out")
        except Exception as e:
            result = _error_row(tag, f"Error: {str(e)[:100]}")
        finally:
            try:
                browser.close()
            except Exception:
                pass

    return result


def _parse_xhr(tag: str, captured: list[dict]) -> dict:
    raw = captured[0]["data"]

    # Normalise to list of asset dicts
    assets = []
    if isinstance(raw, list):
        assets = raw
    elif isinstance(raw, dict):
        for key in ("AssetWarrantyResponse", "assetWarrantyResponse", "assets", "data", "response"):
            if key in raw and isinstance(raw[key], list):
                assets = raw[key]
                break
        if not assets:
            assets = [raw]

    entry = next(
        (a for a in assets if str(a.get("serviceTag", "")).upper() == tag.upper()),
        assets[0] if assets else {},
    )

    if not entry:
        return _error_row(tag, "Tag not in XHR response")

    return _build_row(tag, entry)


def _parse_dom(tag: str, page) -> dict:
    """Pull visible warranty text from the rendered page as a fallback."""
    selectors = [
        "[data-testid*='warranty']",
        "[class*='warranty']",
        "[class*='Warranty']",
        "[class*='entitlement']",
        ".support-contract",
    ]
    texts = []
    for sel in selectors:
        try:
            for el in page.query_selector_all(sel)[:8]:
                t = (el.inner_text() or "").strip()
                if t:
                    texts.append(t)
        except Exception:
            pass

    if texts:
        summary = " | ".join(texts[:4])[:200]
        return _error_row(tag, f"DOM fallback – manual check needed: {summary}")

    return _error_row(tag, "No warranty data found on page")


def _build_row(tag: str, entry: dict) -> dict:
    product   = entry.get("productLineDescription") or entry.get("SystemDescription") or "—"
    model     = entry.get("productLobDescription")  or entry.get("LOB") or "—"
    ship_raw  = entry.get("shipDate") or entry.get("ShipDate") or ""
    ship_date = ship_raw[:10]

    entitlements = (
        entry.get("entitlements")
        or entry.get("AssetEntitlementData")
        or []
    )

    today = date.today()
    best  = None
    lines = []

    for ent in entitlements:
        desc  = ent.get("serviceLevelDescription") or ent.get("ServiceLevelDescription") or ""
        start = (ent.get("startDate") or ent.get("StartDate") or "")[:10]
        end   = (ent.get("endDate")   or ent.get("EndDate")   or "")[:10]

        if desc or end:
            lines.append(f"{desc} ({start} → {end})")

        if end:
            try:
                end_dt    = datetime.strptime(end, "%Y-%m-%d").date()
                days_left = (end_dt - today).days
                if best is None or end_dt > datetime.strptime(best["Warranty End"], "%Y-%m-%d").date():
                    if days_left < 0:
                        status = "Expired"
                    elif days_left <= EXPIRING_DAYS:
                        status = "Expiring Soon"
                    else:
                        status = "Active"
                    best = {
                        "Warranty Type":  desc,
                        "Warranty Start": start,
                        "Warranty End":   end,
                        "Status":         status,
                        "Days Remaining": days_left,
                    }
            except ValueError:
                pass

    if not best:
        best = {
            "Warranty Type":  "—",
            "Warranty Start": "—",
            "Warranty End":   "—",
            "Status":         "Unknown",
            "Days Remaining": None,
        }

    return {
        "Service Tag":      tag.upper(),
        "Product Line":     product,
        "Model":            model,
        "Ship Date":        ship_date,
        **best,
        "All Entitlements": " | ".join(lines) or "—",
        "Lookup Status":    "OK",
    }


def _error_row(tag: str, reason: str) -> dict:
    return {
        "Service Tag":      tag.upper(),
        "Product Line":     "—",
        "Model":            "—",
        "Ship Date":        "—",
        "Warranty Type":    "—",
        "Warranty Start":   "—",
        "Warranty End":     "—",
        "Status":           "Error",
        "Days Remaining":   None,
        "All Entitlements": "—",
        "Lookup Status":    reason,
    }


# ── Input helpers ─────────────────────────────────────────────────────────────

def parse_input_tags(raw: str) -> list[str]:
    tags, seen = [], set()
    for line in raw.strip().splitlines():
        t = line.strip().upper()
        if t and not t.startswith("#") and t not in seen:
            tags.append(t)
            seen.add(t)
    return tags


# ── Lookup runner ─────────────────────────────────────────────────────────────

def run_lookup(tags: list[str]) -> pd.DataFrame:
    results  = []
    total    = len(tags)
    prog_bar = st.progress(0, text="Starting…")
    stat_txt = st.empty()

    for i, tag in enumerate(tags):
        stat_txt.markdown(
            f'<p style="font-family:\'IBM Plex Mono\',monospace;font-size:0.8rem;color:#888;">'
            f'[{i+1}/{total}]  Loading warranty page for <b style="color:#00b4d8">{tag}</b>…</p>',
            unsafe_allow_html=True,
        )
        results.append(scrape_tag(tag))
        prog_bar.progress((i + 1) / total, text=f"{i+1} of {total} complete")
        if i < total - 1:
            time.sleep(REQUEST_DELAY)

    prog_bar.empty()
    stat_txt.empty()
    return pd.DataFrame(results)


# ── UI ────────────────────────────────────────────────────────────────────────

st.markdown("""
<div class="app-header">
    <p class="app-title">◈ DELL WARRANTY LOOKUP</p>
    <p class="app-subtitle">playwright / web scrape edition — no account required</p>
</div>
""", unsafe_allow_html=True)

# Playwright check gate
pw_ok, _ = _check_playwright()
if not pw_ok:
    st.error(
        "**Playwright not installed.** Run these two commands, then restart the app:\n\n"
        "```\npip install playwright\nplaywright install chromium\n```"
    )
    st.stop()

# ── Input area ────────────────────────────────────────────────────────────────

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
    uploaded = st.file_uploader(
        label="upload",
        label_visibility="collapsed",
        type=["csv", "txt"],
    )
    if uploaded:
        if uploaded.name.endswith(".csv"):
            try:
                df_up = pd.read_csv(uploaded)
                col_m = next(
                    (c for c in df_up.columns
                     if c.lower().replace(" ", "") in ["servicetag", "tag", "servicetags"]),
                    None,
                )
                if col_m:
                    file_tags = "\n".join(df_up[col_m].dropna().astype(str).str.strip().tolist())
                    st.success(f"✓ {len(df_up)} tags loaded from {uploaded.name}")
                    if not raw_tags.strip():
                        raw_tags = file_tags
                else:
                    st.error(f"No service tag column found. Columns: {list(df_up.columns)}")
            except Exception as e:
                st.error(f"CSV error: {e}")
        else:
            content   = uploaded.read().decode("utf-8")
            file_tags = "\n".join(l.strip() for l in content.splitlines() if l.strip())
            count     = len([l for l in content.splitlines() if l.strip() and not l.strip().startswith("#")])
            st.success(f"✓ {count} tags loaded from {uploaded.name}")
            if not raw_tags.strip():
                raw_tags = file_tags

    st.markdown(
        '<p class="section-label" style="margin-top:1rem;">CSV column name:<br>'
        '<code>ServiceTag</code>, <code>service_tag</code>, or <code>Tag</code></p>',
        unsafe_allow_html=True,
    )

tags = parse_input_tags(raw_tags) if raw_tags.strip() else []

if len(tags) > 10:
    est = round(len(tags) * 10 / 60, 1)
    st.warning(
        f"⏱  {len(tags)} tags × ~10s each ≈ **{est} minutes**. "
        "Consider splitting into smaller batches."
    )

col_btn, col_info = st.columns([1, 3])
with col_btn:
    run = st.button("▶  Run Lookup", disabled=len(tags) == 0, use_container_width=True)
with col_info:
    if tags:
        st.markdown(
            f'<p style="font-family:\'IBM Plex Mono\',monospace;font-size:0.8rem;'
            f'color:#666;margin-top:0.65rem;">{len(tags)} tag(s) queued</p>',
            unsafe_allow_html=True,
        )

st.markdown("---")

# ── Run ───────────────────────────────────────────────────────────────────────

if run and tags:
    df = run_lookup(tags)
    st.session_state["results_df"] = df

# ── Results ───────────────────────────────────────────────────────────────────

if "results_df" in st.session_state:
    df    = st.session_state["results_df"]
    total = len(df)

    active   = len(df[df["Status"] == "Active"])
    expiring = len(df[df["Status"] == "Expiring Soon"])
    expired  = len(df[df["Status"] == "Expired"])

    st.markdown(f"""
    <div class="stat-grid">
        <div class="stat-card total">  <div class="stat-label">Total Devices</div>  <div class="stat-value">{total}</div></div>
        <div class="stat-card active"> <div class="stat-label">Active Warranty</div><div class="stat-value">{active}</div></div>
        <div class="stat-card expiring"><div class="stat-label">Expiring ≤90 Days</div><div class="stat-value">{expiring}</div></div>
        <div class="stat-card expired"><div class="stat-label">Expired</div>         <div class="stat-value">{expired}</div></div>
    </div>
    """, unsafe_allow_html=True)

    col_f1, col_f2, col_search = st.columns([1, 1, 2])
    with col_f1:
        status_filter = st.selectbox("Filter by status",
            ["All", "Active", "Expiring Soon", "Expired", "Unknown", "Error"])
    with col_f2:
        sort_col = st.selectbox("Sort by",
            ["Warranty End", "Service Tag", "Days Remaining", "Status"])
    with col_search:
        search = st.text_input("Search tag / model", placeholder="e.g. ABC1234 or Latitude")

    disp = df.copy()
    if status_filter != "All":
        disp = disp[disp["Status"] == status_filter]
    if search:
        mask = (
            disp["Service Tag"].str.contains(search.upper(), na=False)
            | disp["Model"].str.contains(search, case=False, na=False)
            | disp["Product Line"].str.contains(search, case=False, na=False)
        )
        disp = disp[mask]
    disp = disp.sort_values(sort_col if sort_col != "Days Remaining" else sort_col, na_position="last")

    show_cols = [
        "Service Tag", "Product Line", "Model", "Ship Date",
        "Warranty Type", "Warranty Start", "Warranty End",
        "Status", "Days Remaining", "Lookup Status",
    ]

    def color_status(val):
        return {"Active": "color:#2ecc71", "Expiring Soon": "color:#f39c12",
                "Expired": "color:#e74c3c"}.get(val, "color:#888")

    def color_days(val):
        if val is None or (isinstance(val, float) and pd.isna(val)):
            return "color:#888"
        try:
            v = int(val)
            return "color:#e74c3c" if v < 0 else ("color:#f39c12" if v <= 90 else "color:#2ecc71")
        except Exception:
            return ""

    styled = (
        disp[show_cols].style
        .applymap(color_status, subset=["Status"])
        .applymap(color_days,   subset=["Days Remaining"])
        .set_properties(**{"font-family": "'IBM Plex Mono', monospace", "font-size": "12px"})
    )

    st.markdown(
        f'<p class="section-label">Results — {len(disp)} of {total} shown</p>',
        unsafe_allow_html=True,
    )
    st.dataframe(styled, use_container_width=True, height=450)

    # Expiring callout
    exp_df = df[df["Status"] == "Expiring Soon"].sort_values("Days Remaining")
    if not exp_df.empty:
        with st.expander(f"⚠️  {len(exp_df)} device(s) expiring within 90 days"):
            for _, row in exp_df.iterrows():
                st.markdown(
                    f'`{row["Service Tag"]}` — **{row["Model"]}** — '
                    f'expires **{row["Warranty End"]}** ({int(row["Days Remaining"])} days)'
                )

    # DOM fallback callout
    dom_df = df[df["Lookup Status"].str.startswith("DOM fallback", na=False)]
    if not dom_df.empty:
        with st.expander(f"🔍  {len(dom_df)} tag(s) returned DOM fallback — manual review needed"):
            for _, row in dom_df.iterrows():
                st.markdown(f'`{row["Service Tag"]}` — {row["Lookup Status"]}')

    # Downloads
    st.markdown("---")
    col_dl1, col_dl2, _ = st.columns([1, 1, 3])
    ts      = datetime.now().strftime("%Y%m%d_%H%M")
    csv_buf = io.StringIO()
    df.to_csv(csv_buf, index=False)

    with col_dl1:
        st.download_button("⬇  Download Full CSV",
            data=csv_buf.getvalue(),
            file_name=f"dell_warranty_{ts}.csv",
            mime="text/csv", use_container_width=True)

    if not exp_df.empty:
        exp_buf = io.StringIO()
        exp_df.to_csv(exp_buf, index=False)
        with col_dl2:
            st.download_button("⬇  Download Expiring Only",
                data=exp_buf.getvalue(),
                file_name=f"dell_expiring_{ts}.csv",
                mime="text/csv", use_container_width=True)

    st.markdown("")
    if st.button("↺  Clear Results"):
        del st.session_state["results_df"]
        st.rerun()

st.markdown("""
<div style="margin-top:3rem;padding-top:1rem;border-top:1px solid #2a2d3a;">
  <p style="font-family:'IBM Plex Mono',monospace;font-size:0.7rem;color:#444;text-align:center;">
    Headless Chromium · Intercepts Dell's internal warranty XHR · No credentials required
  </p>
</div>
""", unsafe_allow_html=True)
