# app/core/parser.py

import pandas as pd
import json
import streamlit as st
from io import BytesIO
import re # <-- ADD THIS IMPORT AT THE TOP

# --- Helper Functions ---


def normalize_cols(df):
    """
    Intelligently standardizes column names to snake_case.
    This version correctly handles all cases by applying transformations in the right order.
    """
    if df.empty:
        return df
    
    new_cols = {}
    for col in df.columns:
        s = str(col)
        # First, handle camelCase by inserting underscores
        s = re.sub(r'(.)([A-Z][a-z]+)', r'\1_\2', s)
        s = re.sub(r'([a-z0-9])([A-Z])', r'\1_\2', s)
        # Then, replace any spaces, dots, or dashes with a single underscore
        s = re.sub(r'[ .-]+', '_', s)
        # Finally, convert to lowercase
        new_cols[col] = s.lower()
        
    df = df.rename(columns=new_cols)
    return df

def get_config_code(series, start=10, end=12):
    """Extracts a configuration code from a serial number series."""
    return series.str[start:end]

# --- Main Parsing Functions ---

@st.cache_data(show_spinner="Loading specification files...")
def load_spec_files(_ts_file: BytesIO, _p_file: BytesIO):
    """
    Loads spec files from uploaded file objects into DataFrames.
    Using BytesIO allows pandas to read the file from memory.
    """
    try:

        kpsl = pd.read_excel(_ts_file, sheet_name='FATP KPSL', engine='calamine')
        por_station = pd.read_excel(_ts_file, sheet_name='Stations', engine='calamine')
        por_attribute = pd.read_excel(_ts_file, sheet_name='Attributes', engine='calamine')
        p_spec = pd.read_excel(_p_file, sheet_name='Pdata List', engine='calamine')

        # Normalize column names in spec files immediately
        kpsl = normalize_cols(kpsl)
        por_station = normalize_cols(por_station)
        por_attribute = normalize_cols(por_attribute)
        p_spec = normalize_cols(p_spec)

        return kpsl, por_station, por_attribute, p_spec
    except Exception as e:
        st.error(f"Error reading specification files: {e}")
        return None, None, None, None

@st.cache_data(show_spinner="Parsing and preparing raw data...")
def parse_and_prepare_data(uploaded_files: list, kpsl: pd.DataFrame):
    """
    Parses a list of uploaded JSON files, enriches the data, and prepares it for validation.
    """
    sdata_details_list, pdata_list, sdata_yield_list, adata_list = [], [], [], []

    for uploaded_file in uploaded_files:
        try:
            file_content = uploaded_file.getvalue()
            data = json.loads(file_content)
        except (json.JSONDecodeError, AttributeError):
            st.warning(f"Skipping corrupt or unreadable file: {uploaded_file.name}")
            continue
        if 'sendResultDetails' in data:
            station_type = data.get('sendResultDetails', {}).get('station_type')
            serial_number = data.get('test_attributes', {}).get('unit_serial_number')
            if not station_type or not serial_number:
                st.warning(f"Skipping file with missing station or serial number: {uploaded_file.name}")
                continue
            s_df = pd.json_normalize(data['sendResultDetails'])
            s_df['unit_serial_number'] = serial_number
            sdata_details_list.append(s_df)
            if 'results' in data and data['results']:
                p_df = pd.json_normalize(data['results'])
                p_df['station_type'] = station_type
                p_df['unit_serial_number'] = serial_number
                pdata_list.append(p_df)
            attributes = {**data.get('test_attributes', {}), **data.get('test_station_attributes', {}), **data.get('uut_attributes', {})}
            if attributes:
                a_df = pd.DataFrame([attributes])
                a_df['station_type'] = station_type
                adata_list.append(a_df)
        elif 'sendYieldData' in data and data['sendYieldData']:
            sdata_yield_list.append(pd.json_normalize(data['sendYieldData']))

    # --- Step 1: Concatenate ---
    sdata_details = pd.concat(sdata_details_list, ignore_index=True) if sdata_details_list else pd.DataFrame()
    sdata_yield = pd.concat(sdata_yield_list, ignore_index=True) if sdata_yield_list else pd.DataFrame()
    all_pdata = pd.concat(pdata_list, ignore_index=True) if pdata_list else pd.DataFrame()
    all_adata_wide = pd.concat(adata_list, ignore_index=True) if adata_list else pd.DataFrame()


    # --- Step 2: Standardize column names for ALL dataframes ---
    # The new normalize_cols is smart enough to handle all cases.
    sdata_details = normalize_cols(sdata_details)
    sdata_yield = normalize_cols(sdata_yield)
    all_pdata = normalize_cols(all_pdata)
    all_adata_wide = normalize_cols(all_adata_wide)


    # --- Step 3: Enrich with Module Description ---
    data_frames_to_enrich = [sdata_details, sdata_yield, all_pdata, all_adata_wide]
    processed_frames = []
    
    for df in data_frames_to_enrich:
        # Create a copy to avoid SettingWithCopyWarning
        df_copy = df.copy()
        if not df_copy.empty and 'unit_serial_number' in df_copy.columns:
            if not kpsl.empty and 'config_code' in kpsl.columns and 'module_description' in kpsl.columns:
                df_copy['config_code'] = get_config_code(df_copy['unit_serial_number'])
                df_copy = df_copy.merge(kpsl[['config_code', 'module_description']], on='config_code', how='left')
        processed_frames.append(df_copy)

    sdata_details, sdata_yield, all_pdata, all_adata_wide = processed_frames
    
    # --- Step 4: Final Reshaping for Attribute Data ---
    if not all_adata_wide.empty:
        if 'module_description' not in all_adata_wide.columns:
            all_adata_wide['module_description'] = 'N/A'
        all_adata_wide['module_description'].fillna('N/A', inplace=True)
        
        id_vars = ['unit_serial_number', 'station_type', 'module_description']
        id_vars_exist = [v for v in id_vars if v in all_adata_wide.columns]
        value_vars = [col for col in all_adata_wide.columns if col not in id_vars_exist]
        
        all_adata_long = all_adata_wide.melt(
            id_vars=id_vars_exist, value_vars=value_vars,
            var_name='attribute_name', value_name='value'
        )
    else:
        all_adata_long = pd.DataFrame()

    return sdata_details, sdata_yield, all_pdata, all_adata_long
