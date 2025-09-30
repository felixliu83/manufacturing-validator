# app/core/validator.py

import pandas as pd

# --- Styling Helper Functions ---

def highlight_missing_stations(row, por_stations):
    """Highlights rows for stations in the spec that were never visited."""
    style = 'background-color: orange'
    if row.name not in por_stations:
        return [style] * len(row)
    return [''] * len(row)

def highlight_match(row):
    """Highlights rows that have zero missing keys."""
    return 'background-color: lightgreen' if row['missing_keys_count'] == 0 else ''

def highlight_not_in_por(row, por_stations):
    """Highlights rows for stations not listed in the Plan of Record."""
    return 'background-color: yellow' if row['station_type'] not in por_stations else ''

def apply_borders(df):
    """Applies a top border to visually separate groups of serial numbers."""
    styles = []
    # Find indices where the 'unit_serial_number' changes
    change_indices = df[df['unit_serial_number'].ne(df['unit_serial_number'].shift())].index
    for idx, row in df.iterrows():
        style = ''
        if idx in change_indices and idx != 0:
            style += 'border-top: 2px solid black;'
        styles.append(style)
    return styles


# --- Main Validation Functions ---

def run_station_coverage_report(sdata_details: pd.DataFrame, sdata_yield: pd.DataFrame, por_station: pd.DataFrame):
    """Generates and styles the station coverage matrix."""
    
    # **NEW ROBUST LOGIC**
    # Create a list of dataframes that are NOT empty and have the required columns.
    frames_to_concat = []
    
    if not sdata_details.empty and all(col in sdata_details.columns for col in ['unit_serial_number', 'station_type']):
        frames_to_concat.append(sdata_details[['unit_serial_number', 'station_type']])
        
    if not sdata_yield.empty and all(col in sdata_yield.columns for col in ['unit_serial_number', 'station_type']):
        frames_to_concat.append(sdata_yield[['unit_serial_number', 'station_type']])

    # If after checking, there's no data to process, return an empty styled frame.
    if not frames_to_concat:
        return pd.DataFrame().style

    # Concatenate only the valid, non-empty dataframes.
    combined_sdata = pd.concat(frames_to_concat, ignore_index=True).drop_duplicates()

    # Create the pivot table
    coverage_matrix = combined_sdata.pivot_table(
        index='station_type',
        columns='unit_serial_number',
        aggfunc=len,
        fill_value=0
    ).applymap(lambda x: '✓' if x > 0 else '')

    # Handle empty station spec gracefully
    if not por_station.empty and 'station_type' in por_station.columns:
        por_station_set = set(por_station['station_type'])
        all_stations_matrix = coverage_matrix.reindex(
            coverage_matrix.index.union(por_station_set)
        ).fillna('')
        styled_matrix = all_stations_matrix.style.apply(
            highlight_missing_stations, por_stations=set(coverage_matrix.index), axis=1
        )
        return styled_matrix
    else:
        return coverage_matrix.style




def run_parametric_validation(pdata: pd.DataFrame, p_spec: pd.DataFrame, por_station: pd.DataFrame):
    """Generates and styles the detailed parametric validation report."""
    # **NEW**: Gracefully handle empty spec file
    if p_spec.empty:
        return pd.DataFrame() # Return an empty DataFrame
    
    if pdata.empty:
        return pd.DataFrame()


    results_list = []
    por_station_set = set(por_station['station_type'])
    
    # Create the key for comparison
    p_spec['comparison_key'] = p_spec['test'].fillna('') + p_spec['sub_test'].fillna('')
    pdata['comparison_key'] = pdata['test'].fillna('') + pdata.get('sub_test', pd.Series(dtype=str)).fillna('')


    for group_keys, group_df in pdata.groupby(['unit_serial_number', 'station_type', 'module_description']):
        unit_serial_number, station_type, module_description = group_keys
        
        # Get actual keys from the data
        actual_keys = set(group_df['comparison_key'])

        # Get expected keys from the spec
        spec_subset = p_spec[
            (p_spec['module_description'] == module_description) & 
            (p_spec['station_type'] == station_type)
        ]
        expected_keys = set(spec_subset['comparison_key'])

        # Perform the validation logic
        matched_keys = actual_keys.intersection(expected_keys)
        missing_keys = expected_keys - actual_keys
        additional_keys = actual_keys - expected_keys

        results_list.append({
            'unit_serial_number': unit_serial_number,
            'station_type': station_type,
            'key_summary': f"Match: {len(matched_keys)} | Miss: {len(missing_keys)} | Add: {len(additional_keys)}",
            'missing_keys_count': len(missing_keys),
            'missing_keys': ', '.join(sorted(list(missing_keys))),
            'additional_keys': ', '.join(sorted(list(additional_keys))),
        })

    if not results_list:
        return pd.DataFrame()

    results_df = pd.DataFrame(results_list).sort_values(by=['unit_serial_number', 'station_type']).reset_index(drop=True)
    
    # Apply styling
    styled_df = results_df.style \
        .apply(highlight_match, axis=1) \
        .apply(highlight_not_in_por, por_stations=por_station_set, axis=1) \
        .apply(apply_borders, axis=0) # Axis=0 to pass the whole DataFrame to the function

    return styled_df


def run_attribute_validation(adata_long: pd.DataFrame, por_attribute: pd.DataFrame, por_station: pd.DataFrame):
    """Generates and styles the detailed attribute validation report."""
    # **NEW**: Gracefully handle empty spec file
    if por_attribute.empty:
        return pd.DataFrame()

    if adata_long.empty:
        return pd.DataFrame()

    results_list = []
    por_station_set = set(por_station['station_type'])

    for group_keys, group_df in adata_long.groupby(['unit_serial_number', 'station_type', 'module_description']):
        unit_serial_number, station_type, module_description = group_keys

        actual_keys = set(group_df['attribute_name'])
        
        spec_subset = por_attribute[
            (por_attribute['module_description'] == module_description) & 
            (por_attribute['station_type'] == station_type)
        ]
        expected_keys = set(spec_subset['attribute_name'])

        matched_keys = actual_keys.intersection(expected_keys)
        missing_keys = expected_keys - actual_keys
        additional_keys = actual_keys - expected_keys

        results_list.append({
            'unit_serial_number': unit_serial_number,
            'station_type': station_type,
            'key_summary': f"Match: {len(matched_keys)} | Miss: {len(missing_keys)} | Add: {len(additional_keys)}",
            'missing_keys_count': len(missing_keys),
            'missing_keys': ', '.join(sorted(list(missing_keys))),
            'additional_keys': ', '.join(sorted(list(additional_keys))),
        })

    if not results_list:
        return pd.DataFrame()

    results_df = pd.DataFrame(results_list).sort_values(by=['unit_serial_number', 'station_type']).reset_index(drop=True)

    styled_df = results_df.style \
        .apply(highlight_match, axis=1) \
        .apply(highlight_not_in_por, por_stations=por_station_set, axis=1) \
        .apply(apply_borders, axis=0)

    return styled_df
