# app/main.py

import streamlit as st
import pandas as pd
from io import BytesIO
import zipfile
import traceback

# Your backend logic remains UNCHANGED! It's perfectly reusable.
from core.parser import run_full_parser_pipeline
from core.validator import run_station_coverage_report, run_parametric_validation, run_attribute_validation

# --- Page Configuration (set this first) ---
st.set_page_config(
    page_title="Manufacturing Data Validator",
    page_icon="✅",
    layout="wide"
)

# --- Initialize Session State ---
if 'data_loaded' not in st.session_state:
    st.session_state.data_loaded = False
    st.session_state.parsed_data = None
    st.session_state.debug_data = None
    st.session_state.found_json_paths = []

# --- UI Layout ---
st.title("✅ Manufacturing Data Validator")
st.write(
    "A robust tool to validate manufacturing data. "
    "First, load and preview your data, then run the validation."
)

with st.sidebar:
    st.header("Controls")
    
    # --- Stage 1: File Uploads ---
    with st.expander("1. Upload Files", expanded=True):
        ts_spec_file = st.file_uploader("Traceability Spec (*.xlsx)", type=["xlsx"])
        p_spec_file = st.file_uploader("Parametric Spec (*.xlsx)", type=["xlsx"])
        data_zip_file = st.file_uploader("Raw Data Folder (*.zip archive)", type=["zip"])

    # --- Stage 2: Actions ---
    st.header("2. Actions")
    load_button = st.button("Load & Preview Data", use_container_width=True)
    
    validate_button = st.button(
        "🚀 Run Validation", 
        type="primary", 
        use_container_width=True, 
        disabled=not st.session_state.data_loaded
    )
    
    st.session_state.download_placeholder = st.empty()

# --- Logic for "Load & Preview" Button ---
if load_button:
    if not all([ts_spec_file, p_spec_file, data_zip_file]):
        st.error("⚠️ Please upload all three required files.")
    else:
        try:
            with st.spinner("Unpacking archive and parsing all files..."):
                raw_files_list = []
                found_paths = []
                with zipfile.ZipFile(data_zip_file) as z:
                    for file_info in z.infolist():
                        if file_info.filename.endswith('.json') and not file_info.is_dir() and not file_info.filename.startswith('__MACOSX'):
                            found_paths.append(file_info.filename)
                            raw_files_list.append(BytesIO(z.read(file_info.filename)))
                
                if not raw_files_list:
                    st.error("The uploaded ZIP file does not contain any `.json` files.")
                    st.stop()

                pipeline_results, debug_data = run_full_parser_pipeline(ts_spec_file, p_spec_file, raw_files_list)

                if pipeline_results:
                    st.session_state.parsed_data = pipeline_results
                    st.session_state.debug_data = debug_data
                    st.session_state.found_json_paths = found_paths
                    st.session_state.data_loaded = True
                    st.success(f"Successfully loaded and parsed {len(found_paths)} JSON files. You can now preview the data or run the validation.")
                else:
                    st.session_state.data_loaded = False
                    st.error("Data loading failed. Check the error messages from the pipeline.")

        except Exception as e:
            st.error(f"A critical error occurred during loading: {e}")
            st.code(traceback.format_exc())
            st.session_state.data_loaded = False

# --- Display Preview Tabs if Data is Loaded ---
if st.session_state.data_loaded:
    st.divider()
    st.header("Data Previews")
    
    preview_tab1, preview_tab2 = st.tabs(["📄 Spec Previews", "🗂️ Parsed Data Previews"])

    with preview_tab1:
        st.subheader("First 10 Rows of Each Loaded Spec DataFrame")
        for name, df in st.session_state.debug_data.items():
            if isinstance(df, pd.DataFrame):
                st.write(f"**DataFrame: `{name}`**")
                st.dataframe(df, use_container_width=True)

    with preview_tab2:
        st.subheader("JSON File Summary")
        st.metric("Total JSON Files Found in ZIP", len(st.session_state.found_json_paths))
        with st.expander("Click to see all found file paths"):
            st.code('\n'.join(sorted(st.session_state.found_json_paths)))
        
        st.subheader("First 20 Rows of Combined & Parsed Data")
        s_det, s_yld, p_data, a_long, _, _, _, _ = st.session_state.parsed_data
        
        st.write("**Final Parsed Station Details (`sdata_details`)**")
        if not s_det.empty: st.dataframe(s_det.head(20), use_container_width=True)
        else: st.info("No `sendResultDetails` data was found.")

        st.write("**Final Parsed Station Yield (`sdata_yield`)**")
        if not s_yld.empty: st.dataframe(s_yld.head(20), use_container_width=True)
        else: st.info("No `sendYieldData` data was found.")
            
        st.write("**Final Parsed Parametric Data (`pdata`)**")
        if not p_data.empty: st.dataframe(p_data.head(20), use_container_width=True)
        else: st.info("No parametric data was found.")

        st.write("**Final Parsed Attribute Data (`adata_long`)**")
        if not a_long.empty: st.dataframe(a_long.head(20), use_container_width=True)
        else: st.info("No attribute data was found.")

# --- Logic for "Run Validation" Button ---
if validate_button:
    if not st.session_state.data_loaded:
        st.error("Please load data first before running validation.")
    else:
        try:
            sdata_details, sdata_yield, pdata, adata_long, kpsl, por_station, por_attribute, p_spec = st.session_state.parsed_data

            with st.spinner("Sanitizing, validating, and generating reports..."):
                if not pdata.empty: pdata['parametric_key'] = pdata['parametric_key'].astype(str)
                if not p_spec.empty: p_spec['parametric_key_name'] = p_spec['parametric_key_name'].astype(str)
                if not adata_long.empty: adata_long['attribute_name'] = adata_long['attribute_name'].astype(str)
                if not por_attribute.empty: por_attribute['attribute_name'] = por_attribute['attribute_name'].astype(str)

                station_report = run_station_coverage_report(sdata_details, sdata_yield, por_station)
                param_report = run_parametric_validation(pdata, p_spec, por_station, kpsl)
                attr_report = run_attribute_validation(adata_long, por_attribute, kpsl)

            st.divider()
            st.header("Validation Reports")
            report_tab1, report_tab2, report_tab3 = st.tabs(["📊 Station Coverage", "🔬 Parametric Validation", "📋 Attribute Validation"])

            # --- THIS IS THE UPDATED SECTION ---
            # We set a height of 750 pixels, which is enough for ~20 rows + header.
            with report_tab1:
                st.dataframe(station_report, use_container_width=True, height=750)
            with report_tab2:
                st.dataframe(param_report, use_container_width=True, height=750)
            with report_tab3:
                st.dataframe(attr_report, use_container_width=True, height=750)
            # --- END OF UPDATED SECTION ---

            output = BytesIO()
            with pd.ExcelWriter(output, engine='openpyxl') as writer:
                if hasattr(station_report, 'data'): station_report.data.to_excel(writer, sheet_name='Station_Coverage', index=False)
                if hasattr(param_report, 'data'): param_report.data.to_excel(writer, sheet_name='Parametric_Validation', index=False)
                if hasattr(attr_report, 'data'): attr_report.data.to_excel(writer, sheet_name='Attribute_Validation', index=False)
            
            st.session_state.download_placeholder.download_button(
                label="📥 Download Full Report",
                data=output.getvalue(),
                file_name="validation_report.xlsx",
                mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                use_container_width=True
            )
        
        except Exception as e:
            st.error(f"A critical error occurred during validation: {e}")
            st.code(traceback.format_exc())

