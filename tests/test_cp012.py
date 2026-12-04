import csv
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
import xml.etree.ElementTree as ET

from color_picker.customer_ink import CustomerInkStore
from test_release.customer_trial import fixture
from main import SyncResult


class PickerIntegrationTests(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.config,self.manager = fixture(self.root)
        self.store = CustomerInkStore(self.manager)
        self.target,self.foreign = self.store.choices()
        self.source = Path(self.config['single_color_dir'])/(self.target.name+'.cct')
        self.original = self.source.read_bytes()
        self.recipe = (32,67,0,9)

    def update_rows(self,change):
        rows = self.store.rows()
        change(rows)
        fields = sorted(set.union(*(set(r) for r in rows)))
        with Path(self.config['color_overview_csv']).open('w',encoding='utf-8-sig',newline='') as h:
            writer = csv.DictWriter(h,fieldnames=fields,delimiter=';')
            writer.writeheader()
            writer.writerows(rows)

    def test_scoped_update_and_master_with_unrelated_names_and_history(self):
        other = self.source.with_name(self.foreign.name+'.cct')
        before = other.read_bytes()
        written = self.store.save(self.target,self.recipe,self.store.snapshot(self.target))
        backups = list(Path(self.config['backup_dir']).glob('*_vor_Picker_*'))
        self.assertEqual([p.read_bytes() for p in backups],[self.original])
        self.store.commit_overview(self.target,self.recipe,written)
        self.assertFalse(Path(self.config['master_cct']).exists())
        self.assertEqual(self.store.sync(self.target,self.recipe,written).severity,'green')
        self.assertEqual(other.read_bytes(),before)
        rows = {r['color_id']:r for r in self.store.rows()}
        self.assertEqual(rows[self.target.color_id]['CMYK'],'C 32 / M 67 / Y 0 / K 9')
        self.assertEqual(rows[self.foreign.color_id]['CMYK'],'C 0 / M 36 / Y 96 / K 22')
        self.assertEqual(rows[self.foreign.color_id]['Kunde'],self.foreign.customer)

    def test_existing_customer_without_cct_gets_exclusive_source(self):
        self.source.unlink()
        w = self.store.save(self.target,self.recipe,self.store.snapshot(self.target))
        self.store.commit_overview(self.target,self.recipe,w)
        self.assertEqual(self.store.sync(self.target,self.recipe,w).severity,'green')

    def test_ownership_change_or_stale_file_blocks_write(self):
        prior = self.store.snapshot(self.target)
        self.source.write_bytes(self.original+b'\n')
        with self.assertRaisesRegex(ValueError,'verändert'):
            self.store.save(self.target,self.recipe,prior)
        self.update_rows(lambda rows: rows[0].update(Kunde='Andere Firma'))
        with self.assertRaisesRegex(ValueError,'Kundenzuordnung'):
            self.store.save(self.target,self.recipe,prior)
        self.assertEqual(self.source.read_bytes(),self.original+b'\n')

    def test_duplicate_display_ambiguous_source_and_shared_alias_block(self):
        snap = self.store.snapshot(self.target)
        duplicate = self.source.with_suffix('.ct')
        duplicate.write_bytes(self.original)
        with self.assertRaisesRegex(ValueError,'Mehrere Einzel'):
            self.store.save(self.target,self.recipe,snap)
        duplicate.unlink()
        self.update_rows(lambda r:r[1].update(color_aliases='["Muster Nord Orange"]'))
        with self.assertRaisesRegex(ValueError,'mehreren'):
            self.store.save(self.target,self.recipe,snap)
        self.update_rows(lambda r:r[1].update(Farbbezeichnung=self.target.name))
        with self.assertRaisesRegex(ValueError,'Gleiche Anzeigenamen'):
            self.store.save(self.target,self.recipe,snap)
        self.assertEqual(self.source.read_bytes(),self.original)

    def test_invalid_channels_and_cmyk_block(self):
        xml = ET.fromstring(self.original)
        node = next(e for e in xml.iter() if e.tag.endswith('ColorOut'))
        node.set('ComponentNames','White Cyan Magenta Yellow')
        self.source.write_bytes(ET.tostring(xml))
        snap = self.store.snapshot(self.target)
        for recipe in [(101,0,0,0),self.recipe]:
            with self.assertRaises(ValueError):
                self.store.save(self.target,recipe,snap)
        self.assertEqual(snap,self.store.snapshot(self.target))

    def test_database_and_sync_failures_never_imply_success(self):
        w = self.store.save(self.target,self.recipe,self.store.snapshot(self.target))
        with patch.object(self.manager,'refresh_color_overview',return_value='CSV gesperrt'), self.assertRaisesRegex(ValueError,'CSV gesperrt'):
            self.store.commit_overview(self.target,self.recipe,w)
        self.store.commit_overview(self.target,self.recipe,w)
        for result,reason in [(SyncResult('red','Master gesperrt'),'Master gesperrt'),
                              (SyncResult('green','OK'),'nicht bestätigt')]:
            with patch.object(self.manager,'rebuild_master',return_value=result), self.assertRaisesRegex(ValueError,reason):
                self.store.sync(self.target,self.recipe,w)
        self.source.write_bytes(self.original)
        with self.assertRaisesRegex(ValueError,'geändert'):
            self.store.sync(self.target,self.recipe,w)
