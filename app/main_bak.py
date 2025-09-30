# app/main.py

import streamlit as st
import pandas as pd
from io import BytesIO

# Import your refactored core logic functions
from core.parser import load_spec_files, parse_and_prepare_data
from core.validator import run_station_coverage_report, run_parametric_validation, run_attribute_validation

# --- Page Configuration (Do this first) ---
st.set_page_config(
    page_title="Manufacturing Data Validator",
    page_icon="✅",
    layout="wide"
)

# --- Main App UI ---
st.title("✅ Manufacturing Test Data Validator")
st.write(
    "This tool validates raw JSON test data against a predefined specification. "
    "Upload your spec files and data to check for completeness and generate reports."
)

# --- File Uploaders in the Sidebar ---
with st.sidebar:
    st.header("1. Upload Specification Files")
    ts_spec_file = st.file_uploader("Traceability Spec (TS.xlsx)", type=["xlsx"])
    p_spec_file = st.file_uploader("Parametric Spec (P.xlsx)", type=["xlsx"])

    st.header("2. Upload Raw Data")
    raw_data_files = st.file_uploader(
        "JSON Test Records", 
        type=["json"], 
        accept_multiple_files=True
    )

    # The main action button
    run_button = st.button("🚀 Run Validation", type="primary", use_container_width=True)

# --- Main Application Logic ---
# This block runs only when the "Run Validation" button is clicked.
if run_button:
    # 1. Validate that all necessary files have been uploaded
    if ts_spec_file and p_spec_file and raw_data_files:
        
        # Use a spinner to show the user that work is being done
        with st.spinner("Processing files... This may take a moment."):
            
            # --- Step 1: Load Specs ---
            kpsl, por_station, por_attribute, p_spec = load_spec_files(ts_spec_file, p_spec_file)
            
            # Check if spec loading failed by seeing if the first DataFrame is None
            if kpsl is None: # <-- CORRECTED LINE
                st.error("Stopping execution because spec files could not be loaded.")
                st.stop()



            # --- Step 2: Parse and Prepare Raw Data ---
            sdata_details, sdata_yield, pdata, adata_long = parse_and_prepare_data(raw_data_files, kpsl)

            # --- Step 3: Generate Reports using Validator Functions ---
            station_report = run_station_coverage_report(sdata_details, sdata_yield, por_station)
            param_report = run_parametric_validation(pdata, p_spec, por_station)
            attr_report = run_attribute_validation(adata_long, por_attribute, por_station)

        # --- Step 4: Display Reports in Tabs ---
        # --- Step 4: Display Reports in Tabs ---
        st.success("Validation complete! See the results below.")

        tab1, tab2, tab3 = st.tabs(["📊 Station Coverage", "🔬 Parametric Validation", "📋 Attribute Validation"])

        with tab1:
            st.header("Station Coverage Matrix")
            st.markdown(
                "Checks if each unit visited all required stations. "
                "**Orange rows** indicate stations from the spec that were not visited by any unit."
            )
            # Add check for empty spec
            if por_station.empty:
                st.info("Station Spec (Stations sheet) is empty. Showing visited stations without a coverage check.")
            
            # Add check for no data to process
            if station_report.data.empty and (not sdata_details.empty or not sdata_yield.empty):
                 st.warning("No valid station visit data was found in the uploaded files to generate a report.")
            
            st.dataframe(station_report)

        with tab2:
            st.header("Parametric Data Validation")
            st.markdown(
                "Checks if all required measurements were collected at each station. "
                "**Green rows** indicate a perfect match. **Yellow rows** indicate a station not in the spec."
            )
            # Add checks for empty spec or data
            if p_spec.empty:
                st.info("Parametric Spec (P.xlsx) is empty. Skipping parametric validation.")
            elif pdata.empty:
                st.warning("No parametric data found in the uploaded JSON files to validate.")
            
            st.dataframe(param_report)

        with tab3:
            st.header("Attribute Data Validation")
            st.markdown(
                "Checks if all required attributes (e.g., software version) were collected. "
                "**Green rows** indicate a perfect match. **Yellow rows** indicate a station not in the spec."
            )
            # Add checks for empty spec or data
            if por_attribute.empty:
                st.info("Attribute Spec (POR-Attribute sheet) is empty. Skipping attribute validation.")
            elif adata_long.empty:
                st.warning("No attribute data found in the uploaded JSON files to validate.")

            st.dataframe(attr_report)

        
        # --- Step 5: Add a Download Button for the full report ---
        # Create an in-memory Excel file
        output = BytesIO()
        with pd.ExcelWriter(output, engine='openpyxl') as writer:
            # The .data attribute of a Styler object holds the original DataFrame
            if not station_report.data.empty:
                station_report.data.to_excel(writer, sheet_name='Station_Coverage', index=True)
            if not param_report.data.empty:
                param_report.data.to_excel(writer, sheet_name='Parametric_Validation', index=False)
            if not attr_report.data.empty:
                attr_report.data.to_excel(writer, sheet_name='Attribute_Validation', index=False)
        
        st.sidebar.download_button(
            label="📥 Download Full Report (Excel)",
            data=output.getvalue(),
            file_name="validation_report.xlsx",
            mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            use_container_width=True
        )

    else:
        st.error("⚠️ Please upload all required files before running the validation.")

# Add a placeholder message if the button hasn't been clicked yet
else:
    st.info("Please upload your files via the sidebar and click 'Run Validation' to begin.")

