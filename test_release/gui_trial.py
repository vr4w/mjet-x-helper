"""Drive the same click, drag, menu and primary actions as the machine operator."""
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import tkinter as tk
from unittest.mock import patch

from color_picker.dialog import ColorPickerDialog
from color_picker.session import load_session
from color_picker.workspace import configure_windows_dpi
from test_release.sample import vector_sample


def gesture(dialog, first, last=None):
    def event(pt):
        return SimpleNamespace(x=round(pt[0]*dialog.zoom-dialog.canvas.canvasx(0)),
                               y=round(pt[1]*dialog.zoom-dialog.canvas.canvasy(0)))
    dialog.begin(event(first))
    dialog.drag(event(last or first))
    dialog.finish(event(last or first))


def run():
    from main import MainApp
    from test_release.customer_trial import fixture
    configure_windows_dpi()
    root = tk.Tk()
    root.withdraw()
    errors = []
    root.report_callback_exception = lambda *exc: errors.append(exc)
    try:
        with TemporaryDirectory() as temp, patch('tkinter.messagebox.showerror',side_effect=AssertionError), patch('tkinter.messagebox.showwarning') as warning:
            folder = Path(temp)
            source = folder/'Farbprobe mit Leerzeichen.pdf'
            original = vector_sample()
            source.write_bytes(original)
            config, manager = fixture(folder)
            host = SimpleNamespace(root=root,config=config,color_manager=manager,_apply_sync_result_no_dialog=lambda r: None)
            d = MainApp.open_color_picker(host)
            root.update()
            assert d.step=='open' and d.dnd_ready and d.drop.winfo_ismapped()
            assert d.drop_pdf(SimpleNamespace(data='{a.pdf} {b.pdf}'))=='refuse_drop'
            assert d.drop_pdf(SimpleNamespace(data='{'+str(source)+'}'))=='copy'
            root.update()
            d.geometry('870x580')
            root.update()
            assert d.step=='color' and d.photo.width() <= d.canvas.winfo_width()
            d.set_zoom(3)
            anchor = SimpleNamespace(x=150,y=80,delta=120)
            x = d.canvas.canvasx(anchor.x)/d.zoom
            d.wheel_zoom(anchor)
            assert d.zoom==4 and abs(d.canvas.canvasx(anchor.x)/4-x)<1
            d.tool.set('Hand')
            left = d.canvas.canvasx(0)
            d.begin(anchor)
            d.drag(SimpleNamespace(x=70,y=30))
            d.finish(anchor)
            assert d.canvas.canvasx(0)>left and d.hit is None
            d.enable_pick()
            d.fit_page()
            gesture(d,(72,157))
            assert d.step=='area' and d.hit==0 and not d.palette.winfo_ismapped()
            with patch.object(d.pdf_pool(),'submit',side_effect=ValueError('Prüffehler')):
                gesture(d,(10,10),(250,140))
                assert d.step=='area' and d.proof_doc is None and d.info.cget('text')=='Prüffehler'
                assert str(d.primary.cget('state'))=='normal'
            ticks = []
            def heartbeat():
                if d.busy:
                    ticks.append(d.progress.winfo_ismapped())
                    d.prepare()  # a second submission must be ignored
                if not any(ticks):
                    root.after(5,heartbeat)
            root.after(5,heartbeat)
            gesture(d,(10,10),(250,140))
            assert d.step=='preview' and len(d.andruck.footprints)==24 and d.proof_doc
            assert any(ticks),ticks
            before = d.andruck.data
            with patch('tkinter.filedialog.asksaveasfilename',return_value=''):
                d.primary.invoke()
            assert d.step=='preview' and d.andruck.data==before
            target = folder/'Probe 1.pdf'
            with patch('tkinter.filedialog.asksaveasfilename',return_value=str(target)), patch.object(d,'iconify') as minimized:
                with patch('color_picker.dialog.save_session',side_effect=OSError('Sitzung gesperrt')):
                    d.primary.invoke()
                assert d.step=='preview' and target.read_bytes()==before and not minimized.called
                d.primary.invoke()
                minimized.assert_called_once()
            root.update()
            assert d.step=='printed' and not d.secondary.winfo_ismapped() and len(d.variant_tiles)==24
            assert load_session(config['color_picker_session_path'])['choice_confirmed'] is False
            area = tuple(d.preferred_area)
            d.close()
            d = MainApp.open_color_picker(host)
            root.update()
            assert d.step=='printed' and d.proof_doc and d.andruck.data==before
            b = d.andruck.footprints[3]
            gesture(d,((b.x0+b.x1)/2,(b.y0+b.y1)/2))
            root.update()
            assert d.step=='decision' and d.selected_variant.number==4 and d.secondary.winfo_ismapped()
            named = folder/'Runde.json'
            with patch('tkinter.filedialog.asksaveasfilename',return_value=str(named)):
                d.export_session()
            d.secondary.invoke()
            assert d.step=='preview' and len(d.andruck.footprints)==12 and tuple(d.preferred_area)==area
            d.correct_area()
            assert d.step=='area' and d.proof_doc is None
            gesture(d,(20,20),(200,140))
            assert d.pending_round==2 and len(d.andruck.footprints)==12
            with patch('tkinter.filedialog.asksaveasfilename',return_value=str(folder/'Probe 2.pdf')), patch.object(d,'iconify'):
                d.primary.invoke()
            root.update()
            d.variant_tiles[6].event_generate('<Button-1>',x=8,y=8)
            final = folder/'Finaler Maschinenauftrag.pdf'
            ink = d.ink_store.choices()[0]
            other = Path(config['single_color_dir'])/'Muster Süd Orange.cct'
            untouched = other.read_bytes()
            with patch('tkinter.filedialog.asksaveasfilename',return_value=str(final)), patch(
                    'color_picker.dialog.choose_customer',return_value=(ink,d.ink_store.snapshot(ink))), patch.object(
                    manager,'refresh_color_overview',side_effect=OSError('CSV gesperrt')), patch.object(
                    manager,'rebuild_master',side_effect=AssertionError('Abgleich vor der Datenbank')), patch(
                    'tkinter.messagebox.showinfo') as confirmation:
                d.primary.invoke()
                assert d.step=='retry' and final.is_file() and d.transfer['written']
                assert not d.transfer.get('database') and not confirmation.called
                assert 'CSV gesperrt' in warning.call_args.args[1]
            with patch.object(manager,'rebuild_master',side_effect=OSError('Master gesperrt')), patch(
                    'tkinter.messagebox.showinfo') as confirmation:
                d.primary.invoke()
                assert d.step=='retry' and d.transfer['database'] and not confirmation.called
                assert 'Master gesperrt' in warning.call_args.args[1]
            data = final.read_bytes()
            written = d.transfer['written']
            d.close()
            d = MainApp.open_color_picker(host)
            root.update()
            assert d.step=='retry' and list(d.transfer['written'])==list(written),d.step
            with patch.object(d.ink_store,'save',side_effect=AssertionError('Doppelte CCT-Speicherung')), patch(
                    'tkinter.filedialog.asksaveasfilename',side_effect=AssertionError('Zweite PDF')), patch(
                    'tkinter.messagebox.showinfo') as confirmation:
                d.primary.invoke()
                assert d.step=='done' and final.read_bytes()==data and other.read_bytes()==untouched,d.info.cget('text')
                report = confirmation.call_args.args[1]
                # Windows can expand a short TEMP directory to its long path on save.
                line, = [line for line in report.splitlines() if line.startswith('Druck-PDF: ')]
                reported = Path(line.removeprefix('Druck-PDF: '))
                assert reported.is_absolute() and reported.samefile(final), (reported, final)
                assert ink.customer in report and 'Master erfolgreich' in report, report
            assert not Path(config['color_picker_session_path']).exists() and source.read_bytes()==original
            with patch('tkinter.filedialog.askopenfilename',side_effect=[str(named),str(source)]):
                d.import_session()
            assert d.step=='preview' and len(d.variant_rows)==24
            d.reset_color()
            assert d.hit is None and d.step=='color'
            assert warning.call_count==4 and not errors, (warning.call_args_list,errors)
            d.close()
    finally:
        root.destroy()
    print('Geführter Ablauf bestanden: Drop, Zoom, Auswahl, Platzierung 24/12, Fehler, Speichern, Sitzung und Übernahme.')


if __name__=='__main__':
    run()
