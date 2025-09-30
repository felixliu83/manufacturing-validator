# app/main.py

from nicegui import ui, app
from typing import List
from io import BytesIO
import pandas as pd
import zipfile
import traceback
import os
import secrets

from core.parser import run_full_parser_pipeline
from core.validator import (
    run_station_coverage_report,
    run_parametric_validation,
    run_attribute_validation,
)

STORAGE_SECRET = os.getenv('STORAGE_SECRET') or secrets.token_urlsafe(32)

@ui.page('/')
def main_page() -> None:
    # lazy-init
    s = app.storage.user
    for k in ('ts_spec', 'p_spec', 'data_zip', 'report_bytes'):
        s.setdefault(k, None)

    def handle_upload(e, key: str, label_element):
        """
        NiceGUI's UploadEvent.content can be:
          - bytes (small files), or
          - SpooledTemporaryFile (large files)
        Normalize to bytes and store.
        """
        content = e.content
        if hasattr(content, 'read'):  # SpooledTemporaryFile-like
            try:
                content.seek(0)
            except Exception:
                pass
            data = content.read()
        else:
            data = content  # already bytes
        if not isinstance(data, (bytes, bytearray)):
            raise TypeError(f'Unexpected upload content type: {type(data)}')
        app.storage.user[key] = bytes(data)

        label_element.set_text(f'✔️ {e.name}')
        label_element.classes(remove='text-gray-400', add='text-green-400')
        ui.notification(f'Loaded {e.name}', type='positive')

    async def run_validation():
        try:
            s = app.storage.user
            if not all([s.get('ts_spec'), s.get('p_spec'), s.get('data_zip')]):
                ui.notification('Please upload all three required files.', type='negative')
                return

            # Unpack JSONs from ZIP (wrap stored bytes)
            raw_files_list: List[BytesIO] = []
            with zipfile.ZipFile(BytesIO(s['data_zip'])) as z:
                for info in z.infolist():
                    if info.is_dir():
                        continue
                    name = info.filename
                    if name.startswith('__MACOSX'):
                        continue
                    if name.endswith('.json'):
                        raw_files_list.append(BytesIO(z.read(name)))

            if not raw_files_list:
                ui.notification('The uploaded ZIP file does not contain any .json files.', type='negative')
                return

            with ui.notification(
                message='Running full validation pipeline...',
                spinner=True,
                timeout=None,
                color='primary',
            ) as note:
                # Wrap spec bytes for the parser
                ts_spec_io = BytesIO(s['ts_spec'])
                p_spec_io  = BytesIO(s['p_spec'])

                pipeline_results, _ = run_full_parser_pipeline(
                    ts_spec_io, p_spec_io, raw_files_list,
                )
                if pipeline_results is None:
                    ui.notification('Pipeline failed during parsing. Check server logs.', type='negative')
                    return

                (sdata_details, sdata_yield, pdata, adata_long,
                 kpsl, por_station, por_attribute, p_spec) = pipeline_results

                # Light sanitization
                if not pdata.empty:
                    pdata['parametric_key'] = pdata['parametric_key'].astype(str)
                if not p_spec.empty:
                    p_spec['parametric_key_name'] = p_spec['parametric_key_name'].astype(str)
                if not adata_long.empty:
                    adata_long['attribute_name'] = adata_long['attribute_name'].astype(str)
                if not por_attribute.empty:
                    por_attribute['attribute_name'] = por_attribute['attribute_name'].astype(str)

                # HTML reports
                station_html = run_station_coverage_report(sdata_details, sdata_yield, por_station).to_html()
                param_html   = run_parametric_validation(pdata, p_spec, por_station, kpsl).to_html()
                attr_html    = run_attribute_validation(adata_long, por_attribute, kpsl).to_html()

                # Excel export (from HTML)
                out = BytesIO()
                with pd.ExcelWriter(out, engine='openpyxl') as writer:
                    pd.read_html(BytesIO(station_html.encode()))[0].to_excel(writer, 'Station_Coverage', index=False)
                    pd.read_html(BytesIO(param_html.encode()))[0].to_excel(writer, 'Parametric_Validation', index=False)
                    pd.read_html(BytesIO(attr_html.encode()))[0].to_excel(writer, 'Attribute_Validation', index=False)
                s['report_bytes'] = out.getvalue()

                # Render UI
                results_area.clear()
                with results_area:
                    with ui.tabs().classes('w-full') as tabs:
                        one = ui.tab('📊 Station Coverage')
                        two = ui.tab('🔬 Parametric Validation')
                        three = ui.tab('📋 Attribute Validation')
                    with ui.tab_panels(tabs, value=one).classes('w-full'):
                        with ui.tab_panel(one):
                            ui.html(station_html).classes('w-full overflow-x-auto')
                        with ui.tab_panel(two):
                            ui.html(param_html).classes('w-full overflow-x-auto')
                        with ui.tab_panel(three):
                            ui.html(attr_html).classes('w-full overflow-x-auto')

                download_button.visible = True
                note.message = 'Validation complete!'
                note.spinner = False
                note.timeout = 3

        except Exception as e:
            ui.notification(f"A critical error occurred: {e}", type='negative', multi_line=True, close_button=True)
            print('--- A CRITICAL ERROR OCCURRED ---')
            print(traceback.format_exc())

    # ===== UI LAYOUT =====
    ui.dark_mode().enable()
    with ui.header(elevated=True).classes('bg-gray-800 text-white items-center justify-between'):
        ui.label('Manufacturing Test Data Validator').classes('text-2xl font-semibold')

    with ui.row().classes('w-full h-screen no-wrap'):
        with ui.column().classes('w-1/4 bg-gray-900 p-4 shadow-lg'):
            ui.label('Controls').classes('text-2xl font-bold mb-4 text-white')

            with ui.card().classes('w-full bg-gray-800'):
                ui.label('1. Upload Files').classes('text-lg font-semibold text-white')

                ts_label   = ui.label('Waiting for TS Spec...').classes('text-gray-400')
                p_label    = ui.label('Waiting for Parametric Spec...').classes('text-gray-400')
                data_label = ui.label('Waiting for Data ZIP...').classes('text-gray-400')

                ui.upload(
                    label='Traceability Spec (*.xlsx)',
                    on_upload=lambda e: handle_upload(e, 'ts_spec', ts_label),
                    auto_upload=True,
                ).props('accept=".xlsx" flat bordered color=primary')

                ui.upload(
                    label='Parametric Spec (*.xlsx)',
                    on_upload=lambda e: handle_upload(e, 'p_spec', p_label),
                    auto_upload=True,
                ).props('accept=".xlsx" flat bordered color=primary')

                ui.upload(
                    label='Raw Data Folder (*.zip)',
                    on_upload=lambda e: handle_upload(e, 'data_zip', data_label),
                    auto_upload=True,
                ).props('accept=".zip" flat bordered color=primary')

            ui.separator().classes('my-4')

            ui.button('🚀 Run Validation', on_click=run_validation).props('color=primary size=lg').classes('w-full')

            nonlocal_download = ui.button(
                '📥 Download Full Report',
                on_click=lambda: ui.download(app.storage.user.get('report_bytes'), 'validation_report.xlsx'),
            ).props('color=green size=md').classes('w-full mt-2')
            nonlocal_download.visible = False

        with ui.column().classes('w-3/4 p-4'):
            with ui.card().classes('w-full h-full shadow-xl bg-gray-800'):
                nonlocal_results = ui.element('div').classes('w-full h-full')
                global results_area, download_button
                results_area = nonlocal_results
                download_button = nonlocal_download

                with results_area:
                    with ui.column().classes('w-full h-full items-center justify-center'):
                        ui.icon('upload_file', size='10rem').classes('text-gray-600')
                        ui.label("Please upload your files and click 'Run Validation' to begin.").classes('text-xl text-gray-500 mt-4')

ui.run(
    title='Manufacturing Validator',
    tailwind={
        'theme': {
            'extend': {
                'colors': {
                    'primary': '#3874c8',
                    'secondary': '#5c6ac4',
                    'accent': '#ffc107',
                    'positive': '#28a745',
                    'negative': '#dc3545',
                },
            },
        },
    },
    storage_secret=STORAGE_SECRET,
)
