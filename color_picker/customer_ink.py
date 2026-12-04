"""Write the selected recipe to the Helper's existing, customer-owned machine source."""
from dataclasses import dataclass
from hashlib import sha256
from pathlib import Path
import math
import os
import re
import tempfile
import uuid
import xml.etree.ElementTree as ET


@dataclass(frozen=True)
class CustomerInk:
    color_id: str
    customer: str
    name: str
    machine: str

    @property
    def label(self):
        return f'{self.customer}  ·  {self.name}  ·  {self.color_id}'


def local(node):
    return node.tag.rsplit('}', 1)[-1] if isinstance(node.tag, str) else ''


class CustomerInkStore:
    def __init__(self, manager):
        self.manager = manager

    def rows(self):
        rows, fields = self.manager._read_color_overview(self.manager._overview_csv_path())
        if not {'color_id', 'Farbbezeichnung', 'Kunde'} <= set(fields):
            raise ValueError('Kundenfarben fehlen. Bitte die Farbübersicht im Helper prüfen.')
        return rows

    def choices(self):
        return [self.record(row) for row in self.rows() if all(str(row.get(k, '')).strip()
                for k in ('color_id', 'Kunde', 'Farbbezeichnung'))]

    @staticmethod
    def record(row):
        return CustomerInk(row.get('color_id', ''), row.get('Kunde', ''), row['Farbbezeichnung'],
                           row.get('machine_color_name') or row['Farbbezeichnung'])

    def resolve(self, target):
        m = self.manager
        rows = self.rows()
        key = m._normalized_color_key
        hits = [row for row in rows if row.get('color_id') == target.color_id]
        if len(hits) != 1 or self.record(hits[0]) != target or not target.customer.strip():
            raise ValueError('Farb-ID oder Kundenzuordnung hat sich geändert. Zuordnung neu wählen.')
        # rebuild_master groups display names globally. Duplicate rows would be merged
        # even when the edited record was a different color.
        display = [key(row['Farbbezeichnung']) for row in rows if row.get('Farbbezeichnung')]
        if len(set(display)) != len(display):
            raise ValueError('Gleiche Anzeigenamen in der Farbdatenbank. Vor dem globalen Abgleich im Helper klären.')
        def names(row):
            return {key(v) for v in (row.get('Farbbezeichnung'), row.get('machine_color_name'),
                                     *m._color_alias_names(row)) if v}
        owned = names(hits[0])
        for row in rows:
            if row is hits[0]:
                continue
            other = names(row)
            # The overview can also match version suffixes to an alias family.
            def family(row):
                return bool(m._color_alias_names(row) or (row.get('machine_color_name') and
                            key(row['machine_color_name']) != key(row['Farbbezeichnung'])))
            version_collision = (family(hits[0]) or family(row)) and (
                {m._machine_color_base_key(x) for x in owned} &
                {m._machine_color_base_key(x) for x in other})
            if owned & other or version_collision:
                raise ValueError('Maschinenname oder Alias gehört zu mehreren Datensätzen. Zuordnung im Helper trennen.')
        folder = Path(m.config['single_color_dir'])
        files = m._find_color_files(folder, Path(m.config['master_cct']))
        sources = [f for f in files if key(m._target_color_name_from_file(f)) in owned]
        if len(sources) > 1:
            raise ValueError('Mehrere Einzel-CCT/CT zur Kundenfarbe. Maschinenquelle im Helper eindeutig zuordnen.')
        machine = sources[0].stem if sources else target.machine
        if not machine.strip() or re.search(r'[<>:"/\\|?*\x00-\x1f]', machine) or machine.endswith(('.', ' ')) or (
                machine.split('.')[0].upper() in {'CON','NUL','AUX','PRN',*(f'COM{i}' for i in range(1,10)),*(f'LPT{i}' for i in range(1,10))}):
            raise ValueError('Ungültiger Maschinenfarbname.')
        path = sources[0] if sources else folder / (machine + '.cct')
        if path.is_symlink() or path.resolve().parent != folder.resolve() or path.resolve()==Path(m.config['master_cct']).resolve():
            raise ValueError('Die Einzelquelle ist nicht eindeutig vom Master getrennt.')
        if not sources and (path.exists() or m._is_ignored_file(path)):
            raise ValueError('Ziel für die neue Einzelfarbe ist belegt oder vom Farbabgleich ausgeschlossen.')
        if not sources and any(key(n) in owned for n in m._master_entries_by_name(Path(m.config['master_cct']))):
            raise ValueError('Bestehender Mastereintrag ohne Einzelquelle. Den Originalexport zuerst zuordnen.')
        return path, hits[0]

    def snapshot(self, target):
        with self.manager.overview_lock:
            path, _ = self.resolve(target)
            return path.name, sha256(path.read_bytes()).hexdigest() if path.exists() else ''

    def describe(self,target):
        with self.manager.overview_lock:
            _, row = self.resolve(target)
            return self.snapshot(target), row.get('CMYK') or 'bisher ohne eingetragene Rezeptur'

    @staticmethod
    def matches(display,recipe):
        fields = re.fullmatch(r'C ([-\d.,]+) / M ([-\d.,]+) / Y ([-\d.,]+) / K ([-\d.,]+)',display)
        return bool(fields and tuple(float(v.replace(',', '.')) for v in fields.groups())==tuple(recipe))

    def save(self, target, recipe, expected):
        if len(recipe)!=4 or not all(type(v) in (int,float) and math.isfinite(v) and 0<=v<=100 for v in recipe):
            raise ValueError('Vier gültige CMYK-Prozentwerte erforderlich.')
        with self.manager.overview_lock:
            path, _ = self.resolve(target)
            before = path.read_bytes() if path.exists() else None
            previous = sha256(before).hexdigest() if before is not None else ''
            if tuple(expected) != (path.name, previous):
                raise ValueError('Einzelfarbe seit der Auswahl verändert. Bitte Ziel und Rezeptur erneut vergleichen.')
            if before is None:
                namespace = '{urn:schemas-colorgate-com:colortable}'
                root = ET.Element(namespace+'ColorTable', Name=path.stem, Version='3')
                entry = ET.SubElement(root, namespace+'ColorEntry', Name=path.stem)
                output = ET.SubElement(entry, namespace+'ColorOut', ColorModel='CMYK')
                values = ET.SubElement(output, namespace+'ComponentValues')
            else:
                parser = ET.XMLParser(target=ET.TreeBuilder(insert_comments=True,insert_pis=True))
                root = ET.fromstring(before, parser=parser)
                entries = [e for e in root.iter() if local(e)=='ColorEntry' and
                           self.manager._normalized_color_key(self.manager._color_entry_name(e))==
                           self.manager._normalized_color_key(path.stem)]
                if len(entries)!=1:
                    raise ValueError('Kein eindeutiger ColorEntry für die ausgewählte Einzeldatei.')
                entry = entries[0]
                outputs = [e for e in entry if local(e)=='ColorOut']
                if len(outputs)!=1 or outputs[0].get('ColorModel','').casefold() not in ('custom','cmyk','none'):
                    raise ValueError('Die bestehende Ersatzfarbe besitzt keine eindeutige CMYK-Ausgabe.')
                output = outputs[0]
                nodes = [e for e in output.iter() if local(e)=='ComponentValues']
                model = output.get('ColorModel','').casefold()
                if model=='none' and not nodes and not len(output):
                    namespace = output.tag[:-len('ColorOut')]
                    values = ET.SubElement(output,namespace+'ComponentValues')
                    output.set('ColorModel','CMYK')
                elif len(nodes)==1 and model in ('cmyk','custom') and re.fullmatch(
                        r'\s*\d+(?:[.,]\d+)?(?:\s+\d+(?:[.,]\d+)?){3}\s*', nodes[0].text or ''):
                    values = nodes[0]
                else:
                    raise ValueError('Kanalanzahl oder CMYK-Datenformat ist nicht eindeutig.')
                # Keep explicit nonstandard channel layouts out of a CMYK write.
                for part in output.iter():
                    for label, value in [(local(part),part.text or ''), *part.attrib.items()]:
                        if label.casefold() in ('componentnames','channelnames','colorantnames'):
                            if re.findall('[a-z]+',value.casefold()) not in (
                                    ['c','m','y','k'],['cyan','magenta','yellow','black']):
                                raise ValueError('Kanalreihenfolge ist nicht CMYK.')
            values.text = ' '.join(f'{v:g}' for v in recipe)
            entry.set('ReplacementEnabled','true')
            with tempfile.NamedTemporaryFile(dir=path.parent,suffix='.tmp',delete=False) as handle:
                tmp = Path(handle.name)
            try:
                ET.ElementTree(root).write(tmp,encoding='utf-8',xml_declaration=True)
                ET.parse(tmp)
                digest = sha256(tmp.read_bytes()).hexdigest()
                if before is None:
                    if os.name == 'nt':
                        os.rename(tmp,path)  # Windows refuses to replace an existing target.
                    else:
                        os.link(tmp,path)
                else:
                    backup = Path(self.manager.config['backup_dir'])
                    backup.mkdir(parents=True,exist_ok=True)
                    with (backup / f'{path.stem}_vor_Picker_{uuid.uuid4().hex}{path.suffix}').open('xb') as copy:
                        copy.write(before)
                    if path.read_bytes()!=before:
                        raise ValueError('Einzeldatei während der Bearbeitung verändert.')
                    os.replace(tmp,path)
                return path.name, digest
            finally:
                tmp.unlink(missing_ok=True)

    def commit_overview(self,target,recipe,written):
        m = self.manager
        with m.overview_lock:
            if self.snapshot(target)!=tuple(written):
                raise ValueError('Einzelfarbe oder Kundenzuordnung wurde zwischenzeitlich geändert.')
            warning = m.refresh_color_overview()
            if warning:
                raise ValueError(warning)
            _, row = self.resolve(target)
            if not self.matches(row.get('CMYK',''),recipe):
                raise ValueError('Rezeptur im ausgewählten Kunden-Datensatz nicht bestätigt.')

    def sync(self,target,recipe,written):
        m = self.manager
        with m.overview_lock:
            if self.snapshot(target)!=tuple(written):
                raise ValueError('CCT oder Zuordnung hat sich geändert. Abgleich angehalten.')
            if m.inspect_single_color_issues():
                raise ValueError('Offene CCT-Konflikte. Bitte im regulären Helper-Farbabgleich klären und erneut versuchen.')
            result = m.rebuild_master(write_master=True)
            if result.severity=='red' or result.errors:
                raise ValueError('\n'.join([result.message,*result.errors]))
            path,row = self.resolve(target)
            master = m._master_entries_by_name(Path(m.config['master_cct']))
            entry = master.get(m._normalized_color_key(path.stem))
            if (entry is None or m._entry_without_replacement(entry)
                    or not self.matches(m._color_entry_cmyk(entry),recipe)
                    or not self.matches(row.get('CMYK',''),recipe)):
                raise ValueError('Rezeptur im Master oder in der Kundenübersicht nicht bestätigt.')
            return result
