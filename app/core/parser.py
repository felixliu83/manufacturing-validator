# app/core/parser.py

import pandas as pd
import json
import re
import streamlit as st
from io import BytesIO

# =========================================================
# HELPER FUNCTIONS AND ROBUST EXCEL READER
# =========================================================
def normalize_cols(df, mapping=None):
    if df is None: return df
    df = df.copy()
    norm = {c: re.sub(r"_+", "_", re.sub(r"\W+", "_", str(c).strip().lower())).strip("_") for c in df.columns}
    df = df.rename(columns=norm)
    if mapping: df = df.rename(columns=mapping)
    return df

def get_config_code(x):
    if pd.isna(x): return pd.NA
    s = str(x).strip()
    if len(s) == 18: return s[-7:]
    if len(s) == 17: return s[11:15]
    return pd.NA

def coalesce_duplicate_name(df, name):
    cols = [i for i, c in enumerate(df.columns) if c == name]
    if len(cols) <= 1: return df
    block  = df.iloc[:, cols]
    series = block.bfill(axis=1).iloc[:, 0]
    df.iloc[:, cols[0]] = series
    df.drop(columns=[df.columns[i] for i in cols[1:]], inplace=True)
    return df

def read_spec_sheet_with_fallback(file_obj: BytesIO, sheet_name: str, fallback_index: int, header_row: int):
    try:
        df = pd.read_excel(file_obj, sheet_name=sheet_name, header=header_row, engine='calamine').dropna(how='all')
        st.info(f"✅ Successfully loaded sheet by name: '{sheet_name}'")
        return df
    except ValueError as e:
        if "Worksheet named" in str(e) and "not found" in str(e):
            st.warning(f"⚠️ Sheet '{sheet_name}' not found. Falling back to reading sheet at position {fallback_index + 1}.")
            file_obj.seek(0)
            df = pd.read_excel(file_obj, sheet_name=fallback_index, header=header_row, engine='calamine').dropna(how='all')
            st.info(f"✅ Successfully loaded sheet by position: {fallback_index + 1}")
            return df
        else: raise e

# =========================================================
# MAIN PIPELINE FUNCTION (with debug data collection)
# =========================================================
def run_full_parser_pipeline(ts_file: BytesIO, p_file: BytesIO, raw_data_files: list):
    debug_data = {}
    try:
        # --- Spec File Loading ---
        kpsl = read_spec_sheet_with_fallback(ts_file, sheet_name='FATP KPSL', fallback_index=0, header_row=7)
        por_station = read_spec_sheet_with_fallback(ts_file, sheet_name='Stations', fallback_index=2, header_row=7)
        por_attribute = read_spec_sheet_with_fallback(ts_file, sheet_name='Attributes', fallback_index=3, header_row=7)
        p_spec = read_spec_sheet_with_fallback(p_file, sheet_name='Pdata List', fallback_index=0, header_row=4)
        
        # --- Normalize Spec Columns ---
        kpsl, por_station, por_attribute, p_spec = [normalize_cols(df) for df in [kpsl, por_station, por_attribute, p_spec]]
        
        # --- DEBUG: Capture spec dataframes for display ---
        debug_data['kpsl_spec'] = kpsl.head(10)
        debug_data['por_station_spec'] = por_station.head(10)
        debug_data['por_attribute_spec'] = por_attribute.head(10)
        debug_data['p_spec'] = p_spec.head(10)
        
        # --- Enrich Spec DataFrames ---
        SN_module_for_spec = kpsl.dropna(subset=['config_code', 'module_description'])[['config_code', 'module_description']].drop_duplicates()
        if not p_spec.empty and not SN_module_for_spec.empty and 'config_code' in p_spec.columns:
            p_spec = p_spec.merge(SN_module_for_spec, on='config_code', how='left')
        if not por_attribute.empty and not SN_module_for_spec.empty and 'config_code' in por_attribute.columns:
            por_attribute = por_attribute.merge(SN_module_for_spec, on='config_code', how='left')

        # --- JSON Parsing ---
        all_sdata_details_list, all_sdata_yield_list, all_pdata_list, all_adata_wide_list = [], [], [], []
        for uploaded_file in raw_data_files:
            file_content = uploaded_file.getvalue()
            data = json.loads(file_content)
            if 'sendResultDetails' in data:
                test_data = pd.json_normalize(data)
                all_sdata_details_list.append(test_data.drop(columns=['results'], errors='ignore'))
                if 'results' in data and data['results']:
                    pdata_df = pd.json_normalize(data, record_path=['results'])
                    pdata_df['unit_serial_number'] = test_data.get('test_attributes.unit_serial_number', pd.Series([None]*len(pdata_df)))
                    pdata_df['station_type'] = test_data.get('sendResultDetails.station_type', pd.Series([None]*len(pdata_df)))
                    all_pdata_list.append(pdata_df)
                adata_cols = {**data.get('test_attributes', {}), **data.get('test_station_attributes', {}), **data.get('uut_attributes', {})}
                if adata_cols:
                    a_df = pd.DataFrame([adata_cols])
                    a_df['station_type'] = test_data.get('sendResultDetails.station_type', pd.Series([None]*len(a_df)))
                    all_adata_wide_list.append(a_df)
            elif 'sendYieldData' in data and data['sendYieldData']:
                test_data = pd.json_normalize(data, record_path=['sendYieldData'])
                all_sdata_yield_list.append(test_data)
        
        sdata_details = pd.concat(all_sdata_details_list, ignore_index=True) if all_sdata_details_list else pd.DataFrame()
        sdata_yield = pd.concat(all_sdata_yield_list, ignore_index=True) if all_sdata_yield_list else pd.DataFrame()
        pdata = pd.concat(all_pdata_list, ignore_index=True) if all_pdata_list else pd.DataFrame()
        adata_wide = pd.concat(all_adata_wide_list, ignore_index=True) if all_adata_wide_list else pd.DataFrame()
        
        # --- Clean and Normalize Parsed Data ---
        sdata_details.columns = [c.split('.')[-1] for c in sdata_details.columns]
        sdata_yield.columns = [c.split('.')[-1] for c in sdata_yield.columns]
        adata_wide.columns = [c.split('.')[-1] for c in adata_wide.columns]
        if not pdata.empty: pdata[['unit_serial_number', 'station_type']] = pdata[['unit_serial_number', 'station_type']].ffill()
        
        # Run the generic normalization first
        sdata_details, sdata_yield, pdata, adata_wide = [normalize_cols(df) for df in [sdata_details, sdata_yield, pdata, adata_wide]]
        
        # --- THIS IS THE FIX ---
        # Now, explicitly rename the specific columns in sdata_yield to match sdata_details
        if not sdata_yield.empty:
            sdata_yield = sdata_yield.rename(columns={'stage': 'station_type', 'unitserialnumber': 'unit_serial_number'})
        
        # --- Enrich Parsed Data ---
        sdata_details = enrich_with_module_description(sdata_details, kpsl)
        sdata_yield = enrich_with_module_description(sdata_yield, kpsl)
        pdata = enrich_with_module_description(pdata, kpsl)
        adata_wide = enrich_with_module_description(adata_wide, kpsl)
        
        # --- Final Reshape ---
        if not adata_wide.empty:
            id_vars = [c for c in ['unit_serial_number', 'station_type', 'module_description'] if c in adata_wide.columns]
            value_vars = [c for c in adata_wide.columns if c not in id_vars]
            adata_long = adata_wide.melt(id_vars=id_vars, value_vars=value_vars, var_name='attribute_name', value_name='value')
        else:
            adata_long = pd.DataFrame()

        final_data = (sdata_details, sdata_yield, pdata, adata_long, kpsl, por_station, por_attribute, p_spec)
        return final_data, debug_data

    except Exception as e:
        st.error(f"An error occurred in the data processing pipeline: {e}")
        st.code(traceback.format_exc())
        return (None, debug_data) if 'debug_data' in locals() else (None, {})

def enrich_with_module_description(df: pd.DataFrame, kpsl: pd.DataFrame):
    if df.empty or kpsl.empty:
        if 'module_description' not in df.columns: df['module_description'] = 'N/A'
        return df
    if 'config_code' not in df.columns:
        if 'unit_serial_number' in df.columns: df['config_code'] = df['unit_serial_number'].apply(get_config_code)
        else:
            if 'module_description' not in df.columns: df['module_description'] = 'N/A'
            return df
    lookup_table = kpsl.dropna(subset=['config_code', 'module_description'])[['config_code', 'module_description']].drop_duplicates()
    lookup_table['config_code'] = lookup_table['config_code'].astype(str)
    df['config_code'] = df['config_code'].astype(str)
    enriched_df = df.merge(lookup_table, on='config_code', how='left')
    if 'module_description' not in enriched_df.columns: enriched_df['module_description'] = 'N/A'
    else: enriched_df['module_description'].fillna('N/A', inplace=True)
    return enriched_df
