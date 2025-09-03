import io
import os
import streamlit as st
import pandas as pd

from process_minimal import run_pipeline
from sql_function import fetch_client_data
from helper import txt_to_excel

# -----------------------------
# Page config
# -----------------------------
st.set_page_config(
    page_title="Titan PO Generation",
    page_icon="💎",
    layout="wide",
    initial_sidebar_state="collapsed",
)

# -----------------------------
# Import external CSS
# -----------------------------
with open("styles.css") as f:
    st.markdown(f"<style>{f.read()}</style>", unsafe_allow_html=True)

# -----------------------------
# Header / Hero
# -----------------------------
st.markdown(
    """
    <div class="app-hero">
        <h3 class="hero-title">💎 Titan PO Generation</h3>
        <div class="hero-sub">
            Seamlessly upload Main Order & Batch BOM, and generate a polished, ready-to-use Excel output to be uploaded in Gati✨.
        </div>
    </div>
    """,
    unsafe_allow_html=True,
)
st.write("")

# -----------------------------
# Environment & initial SQL check
# -----------------------------
server = os.getenv("AURA_DB_SERVER", "192.168.5.11")
database = os.getenv("AURA_DB_NAME", "AURESJEP")
username = os.getenv("AURA_DB_USER", "aiusrread")
password = os.getenv("AURA_DB_PASSWORD", "aiusrread@1234")

try:
    df_client, df_gcmax, df_noose = fetch_client_data(
        client_name="Titan",
        server=server, database=database, username=username, password=password,
    )
except Exception as e:
    st.error(f"🚨 SQL connection failed: {e}")

st.write("")

# -----------------------------
# Step 1 · Upload Section
# -----------------------------
st.markdown('<div class="step-badge">Step 1 · Upload Excel files</div>', unsafe_allow_html=True)
st.markdown('<h3 class="section-title">Upload</h3>', unsafe_allow_html=True)

col1, col2 = st.columns(2)
with col1:
    mainorder_file = st.file_uploader(
        "Main Order Excel (required)",
        type=["xlsx", "xls", "txt"],
        help="Upload the original Main Order file from Titan.",
    )

with col2:
    batchbom_file = st.file_uploader(
        "Batch BOM Excel (required)",
        type=["xlsx", "xls", "txt"],
        help="Upload the corresponding Batch BOM file.",
    )

st.markdown('</div>', unsafe_allow_html=True)

# -----------------------------
# Step 2 · Options Section
# -----------------------------
st.markdown('<div class="step-badge">Step 2 · Processing options</div>', unsafe_allow_html=True)
st.markdown('<h3 class="section-title">Options</h3>', unsafe_allow_html=True)

c1, c2, c3 = st.columns([1.1, 1, 1.5])
with c1:
    client_name = st.text_input("Client name", value="Titan", help="Used in logs/queries during processing.")
with c2:
    plating_value = st.text_input("PLATING value for output", value="RHODIUM", help="Sets the PLATING field in the generated output.")
with c3:
    jo_list_text = st.text_input("Filter JO No list (comma-separated, optional)", value="", help="Example: 1001, 1002, 1003")
    jo_list_text=jo_list_text.strip()
if jo_list_text:
    try:
        chips = [str(int(x.strip())) for x in jo_list_text.split(",") if x.strip()]
    except:
        st.warning("JO list should contain numeric values separated by commas.")
st.markdown('</div>', unsafe_allow_html=True)

# -----------------------------
# Step 3 · Run Section
# -----------------------------
st.markdown('<div class="step-badge">Step 3 · Run & Download</div>', unsafe_allow_html=True)
st.markdown('<h3 class="section-title">Process</h3>', unsafe_allow_html=True)

run_btn = st.button("⚙️ Process", use_container_width=True)

if run_btn:
    if not mainorder_file or not batchbom_file:
        st.error("Please upload both Main Order and Batch BOM Excel files.")
    else:
        try:
            progress = st.progress(5, text="Initializing…")
            status = st.empty()

            with st.spinner("Reading uploads…"):
                mainorder_df = pd.read_excel(mainorder_file)
                batchbom_df = pd.read_excel(batchbom_file)
            progress.progress(25, text="Files loaded")
            status.info("✅ Uploaded files read successfully")

            jo_list = None
            if jo_list_text.strip():
                jo_list = [int(x.strip()) for x in jo_list_text.split(",") if x.strip()]

            with st.spinner("Fetching master data from SQL…"):
                clientmaster_df, gcmax_df, noosebuffer_df = fetch_client_data(
                    client_name=client_name,
                    server=server, database=database, username=username, password=password
                )
            progress.progress(60, text="Master data fetched")
            status.info("✅ Master data fetched")

            with st.spinner("Processing…"):
                out_filename, out_bytes = run_pipeline(
                    mainorder_df=mainorder_df,
                    batchbom_df=batchbom_df,
                    clientmaster_df=clientmaster_df,
                    gcmax_df=gcmax_df,
                    noosebuffer_df=noosebuffer_df,
                    plating_value=plating_value,
                    jo_list=jo_list,
                    file_name=mainorder_file.name
                )
            progress.progress(85, text="Processing complete")
            status.success("✅ Processing complete")

            st.success("🎉 Done! Download your processed Excel below.")
            progress.progress(100, text="Ready to download")
            st.download_button(
                label="⬇️ Download processed Excel",
                data=out_bytes,
                file_name=out_filename,
                mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                use_container_width=True,
            )

        except Exception as e:
            st.exception(e)
            try:
                progress.empty()
            except:
                pass
            status.error("❌ Pipeline failed")

st.markdown('</div>', unsafe_allow_html=True)

# -----------------------------
# Footer
# -----------------------------
st.write("")
st.write("")
st.write("")
st.write("")
st.write("")
st.write("")
st.caption("Built by Afzal Asar & Ruchir Powar")
