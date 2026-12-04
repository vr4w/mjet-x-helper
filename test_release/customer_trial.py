"""Private, synthetic machine paths for testing the full Helper entry point."""
from pathlib import Path
import csv
import xml.etree.ElementTree as ET


def fixture(base, *, resume=False):
    from main import ColorTableManager,DEFAULT_CONFIG,HelperLogger,COLOR_NS
    root = Path(base)
    single = root/'Einzelfarben'
    single.mkdir(exist_ok=resume)
    master_dir = root/'Maschinenfarben'
    master_dir.mkdir(exist_ok=resume)
    config = dict(DEFAULT_CONFIG, single_color_dir=str(single), master_cct=str(master_dir/'master.cct'),
                  color_root=str(master_dir),backup_dir=str(root/'Sicherung'),
                  color_overview_csv=str(root/'overview.csv'),color_overview_html=str(root/'overview.html'),
                  color_export_json=str(root/'export.json'),hidden_colors_json=str(root/'hidden.json'),
                  prepress_notes_json=str(root/'notes.json'),cmyk_orders_json=str(root/'orders.json'),
                  color_picker_session_path=str(root/'proof.json'),legacy_color_overview_csv='',
                  update_check_enabled=False,color_request_server_enabled=False,auto_clean_output_printdata=False,
                  colorgate_jobdir=str(root))
    for key in ('nas_root','colorgate_root','colorgate_ini','colorgate_cos','expected_master_path','output_printdata_dir'):
        config[key] = str(root/key)
    if resume and Path(config['color_overview_csv']).is_file():
        return config,ColorTableManager(config,HelperLogger(config))
    if resume and any(single.iterdir()):
        raise ValueError('Prüfdaten sind unvollständig. Bitte einen frisch entpackten Testordner verwenden.')
    with Path(config['color_overview_csv']).open('w',encoding='utf-8-sig',newline='') as handle:
        writer=csv.writer(handle,delimiter=';')
        writer.writerow(['color_id','Kunde','Farbbezeichnung'])
        for index,customer in enumerate(('Muster Nord','Muster Süd'),1):
            name = customer+' Orange'
            writer.writerow([f'MP-{index:06d}',customer,name])
            table = ET.Element('{'+COLOR_NS+'}ColorTable',Name=name,Version='3')
            entry = ET.SubElement(table,'ColorEntry',Name=name,ReplacementEnabled='true')
            out = ET.SubElement(entry,'ColorOut',ColorModel='Custom')
            ET.SubElement(out,'ComponentValues').text='0 36 96 22'
            ET.ElementTree(table).write(single/(name+'.cct'),encoding='utf-8',xml_declaration=True)
    logger=HelperLogger(config)
    return config,ColorTableManager(config,logger)
