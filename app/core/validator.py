# app/core/validator.py

import pandas as pd

# =========================================================
# AESTHETIC COLOR PALETTE & CONFIGURATION
# =========================================================
COLOR_SUCCESS_BG = '#155724' # Light Green Background
COLOR_WARNING_BG = '#FFF3CD' # Soft Yellow Background
COLOR_TEXT_SUCCESS = '#155724' # Dark Green Text
COLOR_TEXT_FAILURE = '#ffc107' # Amber/Orange Text

# =========================================================
# STATION COVERAGE REPORT (This function is correct and unchanged)
# =========================================================
def run_station_coverage_report(sdata_details, sdata_yield, por_station):
    if sdata_details.empty and sdata_yield.empty: return pd.DataFrame([{"Message": "No station data found."}]).style
    if por_station.empty: return pd.DataFrame([{"Message": "Station Spec (POR) is empty."}]).style
    need_cols = ['unit_serial_number', 'station_type', 'module_description']
    det_sub = sdata_details[[c for c in need_cols if c in sdata_details.columns]].copy()
    yld_sub = sdata_yield[[c for c in need_cols if c in sdata_yield.columns]].copy()
    for df in (det_sub, yld_sub):
        for c in need_cols:
            if c not in df.columns: df[c] = pd.NA
    data_sample = pd.concat([det_sub, yld_sub], ignore_index=True).dropna(subset=['unit_serial_number']).drop_duplicates(subset=['unit_serial_number', 'station_type'])
    data_spec = por_station.copy()
    unique_sn_md = data_sample[['unit_serial_number', 'module_description']].drop_duplicates().reset_index(drop=True)
    unique_sn_md['Column Name'] = unique_sn_md['module_description'] + '_' + (unique_sn_md.index + 1).astype(str)
    sn_to_col = dict(zip(unique_sn_md['unit_serial_number'], unique_sn_md['Column Name']))
    station_sn = data_sample[['station_type', 'unit_serial_number']].drop_duplicates().copy()
    station_sn['Column Name'] = station_sn['unit_serial_number'].map(sn_to_col)
    station_sn = station_sn.dropna(subset=['Column Name'])
    pivot_table_md = station_sn.pivot_table(index='station_type', columns='Column Name', aggfunc=lambda x: '✓', fill_value='')
    if isinstance(pivot_table_md.columns, pd.MultiIndex): pivot_table_md.columns = pivot_table_md.columns.get_level_values(-1)
    pivot_table_md = pivot_table_md.reset_index()
    merged_md_df = data_spec.merge(pivot_table_md, how='left', on='station_type')
    sort_cols = [c for c in ['test_level', 'comments', 'station_type'] if c in merged_md_df.columns]
    result_df = merged_md_df.sort_values(sort_cols).fillna('').copy()
    META_COLS = [c for c in ['test_level', 'comments', 'station_type'] if c in result_df.columns]
    STATION_COLS = [c for c in result_df.columns if c not in META_COLS]
    def style_check(val): return f'color: {COLOR_TEXT_SUCCESS}; font-weight: bold; text-align: center;' if val == '✓' else 'text-align: center;'
    def style_missing_row(row): return [f'background-color: {COLOR_WARNING_BG}; color: {COLOR_TEXT_FAILURE}; font-weight: bold;'] * len(row) if not (row[STATION_COLS] == '✓').any() else [''] * len(row)
    return result_df.style.map(style_check, subset=STATION_COLS).apply(style_missing_row, axis=1).set_properties(**{'text-align': 'center'})

# =========================================================
# PARAMETRIC VALIDATION (A FAITHFUL TRANSLATION OF YOUR NOTEBOOK)
# =========================================================
def run_parametric_validation(all_pdata, p_spec, por_station, kpsl):
    if p_spec.empty: return pd.DataFrame([{"Message": "Parametric Spec is empty. Skipping."}]).style
    if all_pdata.empty: return pd.DataFrame([{"Message": "No parametric data found."}]).style

    # --- Options (from your notebook) ---
    compare_in_uppercase = True
    list_details = True
    MAX_DETAIL = 10

    # --- Data Copies ---
    p_copy = p_spec.copy()
    all_pdata_copy = all_pdata.copy()

    # --- Ensure columns exist (from your notebook) ---
    for col in ['sub_test', 'sub_sub_test']:
        if col not in all_pdata_copy.columns: all_pdata_copy[col] = ''
        if col not in p_copy.columns: p_copy[col] = ''
    if 'station_type' not in p_copy.columns: p_copy['station_type'] = ''
    if 'parametric_key_name' not in p_copy.columns: p_copy['parametric_key_name'] = ''

    # --- Create parametric keys (from your notebook) ---
    def create_parametric_key(row):
        parts = [str(row[c]).strip() for c in ['test', 'sub_test', 'sub_sub_test'] if c in row and pd.notna(row[c]) and str(row[c]).strip()]
        return ' '.join(parts).strip()
    all_pdata_copy['parametric_key'] = all_pdata_copy.apply(lambda r: r['parametric_key'] if ('parametric_key' in r and pd.notna(r['parametric_key']) and str(r['parametric_key']).strip()) else create_parametric_key(r), axis=1)
    p_copy['parametric_key_name'] = p_copy.apply(lambda r: r['parametric_key_name'] if (pd.notna(r['parametric_key_name']) and str(r['parametric_key_name']).strip()) else create_parametric_key(r), axis=1)

    # --- Clean & standardize (from your notebook) ---
    p_copy['parametric_key_name'] = p_copy['parametric_key_name'].astype(str).str.strip()
    p_copy = p_copy[p_copy['parametric_key_name'].notna() & (p_copy['parametric_key_name'] != '') & (p_copy['parametric_key_name'] != 'nan')]
    p_copy['station_type'] = p_copy['station_type'].astype(str).str.strip()
    all_pdata_copy['parametric_key'] = all_pdata_copy['parametric_key'].astype(str).str.strip()
    all_pdata_copy = all_pdata_copy[all_pdata_copy['parametric_key'].notna() & (all_pdata_copy['parametric_key'] != '') & (all_pdata_copy['parametric_key'] != 'nan')]
    all_pdata_copy['station_type'] = all_pdata_copy['station_type'].astype(str).str.strip()
    all_pdata_copy['unit_serial_number'] = all_pdata_copy['unit_serial_number'].astype(str).str.strip()

    if compare_in_uppercase:
        p_copy['parametric_key_name'] = p_copy['parametric_key_name'].str.upper()
        p_copy['station_type'] = p_copy['station_type'].str.upper()
        all_pdata_copy['parametric_key'] = all_pdata_copy['parametric_key'].str.upper()
        all_pdata_copy['station_type'] = all_pdata_copy['station_type'].str.upper()

    # --- Build Dictionaries and Combinations (from your notebook) ---
    expected_keys_dict = p_copy.groupby('station_type', dropna=False)['parametric_key_name'].apply(list).to_dict()
    unit_station_combinations = all_pdata_copy[['unit_serial_number', 'station_type']].drop_duplicates()

    def format_keys_multiline(keys):
        keys_sorted = sorted(keys)
        if len(keys_sorted) > MAX_DETAIL:
            return "\n".join(keys_sorted[:MAX_DETAIL] + [f"...(+{len(keys_sorted)-MAX_DETAIL} more)"])
        return "\n".join(keys_sorted)

    # --- Build Results (from your notebook) ---
    results = []
    for _, r in unit_station_combinations.iterrows():
        unit_serial_number = r['unit_serial_number']
        station_type = r['station_type']
        expected_keys = [k for k in expected_keys_dict.get(station_type, []) if k and str(k).lower() != 'nan']
        mask = (all_pdata_copy['unit_serial_number'] == unit_serial_number) & (all_pdata_copy['station_type'] == station_type)
        actual_keys = [k for k in all_pdata_copy.loc[mask, 'parametric_key'].dropna().unique().tolist() if k and str(k).lower() != 'nan']
        
        matched, missing, additional = set(expected_keys).intersection(actual_keys), set(expected_keys) - set(actual_keys), set(actual_keys) - set(expected_keys)
        
        result = {'station_type': station_type, 'unit_serial_number': unit_serial_number, 'Key Summary': f"Match: {len(matched)} | Miss: {len(missing)} | Add: {len(additional)}"}
        if list_details:
            result.update({'missing_keys': format_keys_multiline(missing), 'additional_keys': format_keys_multiline(additional)})
        results.append(result)
    results_df = pd.DataFrame(results)

    # --- Merge Metadata (from your notebook, adapted for normalized columns) ---
    if compare_in_uppercase:
        por_station['station_type_upper'] = por_station['station_type'].str.upper()
        results_df = results_df.merge(por_station[['sampling_flag', 'station_type_upper', 'test_level']], left_on='station_type', right_on='station_type_upper', how='left').drop(columns=['station_type_upper'])
    else:
        results_df = results_df.merge(por_station[['sampling_flag', 'station_type', 'test_level']], on='station_type', how='left')

    sn_map = all_pdata_copy[['unit_serial_number', 'module_description']].drop_duplicates()
    results_df = results_df.merge(sn_map, on='unit_serial_number', how='left')

    # --- Reorder and Sort (from your notebook) ---
    cols_order = ['station_type', 'sampling_flag', 'test_level', 'module_description', 'unit_serial_number', 'Key Summary']
    if list_details: cols_order.extend(['missing_keys', 'additional_keys'])
    results_df = results_df[[c for c in cols_order if c in results_df.columns]]
    results_df.sort_values(by=['module_description', 'unit_serial_number', 'station_type'], inplace=True, ignore_index=True)

    # --- Styling (from your notebook, with new colors) ---
    def highlight_matched_rows(row):
        if pd.isna(row['sampling_flag']) or str(row['sampling_flag']).lower() == 'nan':
            return [f'background-color: {COLOR_WARNING_BG}'] * len(row)
        if "Miss: 0" in row['Key Summary']:
            return [f'background-color: {COLOR_SUCCESS_BG}'] * len(row)
        return [''] * len(row)
    def add_borders(df):
        styles = pd.DataFrame('', index=df.index, columns=df.columns)
        if 'unit_serial_number' in df.columns:
            type_change = df['unit_serial_number'] != df['unit_serial_number'].shift()
            styles.loc[type_change, :] = 'border-top: 2px solid #444'
        return styles

    styled_results_df = results_df.style.apply(highlight_matched_rows, axis=1).apply(add_borders, axis=None)
    styled_results_df = styled_results_df.set_properties(subset=[c for c in ['missing_keys','additional_keys'] if c in results_df.columns], **{'white-space': 'pre-wrap', 'vertical-align': 'top', 'text-align': 'left'})
    
    return styled_results_df

# =========================================================
# ATTRIBUTE VALIDATION (Can be updated later if needed)
# =========================================================
def run_attribute_validation(adata_long, por_attribute, kpsl):
    # This function can be updated to match the parametric logic if needed.
    # For now, it will return a placeholder message.
    return pd.DataFrame([{"Message": "Attribute validation logic to be updated."}]).style
