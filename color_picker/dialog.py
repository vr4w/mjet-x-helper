"""The same read-only Tk dialog is used by the Helper and local preview."""
import argparse
import multiprocessing
from concurrent.futures import ProcessPoolExecutor, ThreadPoolExecutor
from collections import Counter
from hashlib import sha256
from pathlib import Path
import tkinter as tk
from tkinter import filedialog, messagebox, simpledialog, ttk
import fitz

from .workspace import ZOOMS, build_workspace, choose_customer
from .customer_ink import CustomerInk, CustomerInkStore
from .worker import render_proof
from .andruck import (Andruck, build_andruck, build_final_color, default_final_path,
                      default_save_path, save_andruck, save_final_color)
from .color_variants import ColorVariant, round_variants
from .vector_profile import IsolationError
from .pdf_engine import ColorResolver, PdfEngine, selection_rect
from .session import export_session as write_session, clear_session, load_session, save_session, session_path, valid_selection


class ColorPickerDialog(tk.Toplevel):
    def __init__(self, parent, initial_dir=None, config=None, color_manager=None, sync_callback=None):
        super().__init__(parent)
        self.title('Color Picker · MPRINT Helper 1.50')
        self.busy = False
        self.transfer = None
        self.pool = None
        self.ink_store = CustomerInkStore(color_manager) if color_manager is not None else None
        self.sync_callback = sync_callback
        self.engine = None
        self.source_path = None
        self.andruck = self.proof_doc = self.saved_proof_path = None
        self.hit = self.color = self.base = self.preferred_area = None
        self.selected_variant = None
        self.variant_rows = []
        self.pending_round = 1
        self.andruck_number = 0
        self.step = 'open'
        self.last_error = ''
        self.drag_start = None
        self.session_file = session_path(config)
        self.page, self.zoom = 0, 1.0
        self.initial_dir = initial_dir or str(Path.home())
        self.resolver = ColorResolver(config or {})
        self.protocol('WM_DELETE_WINDOW', self.close)
        self.fit_active = True
        self.fit_job = None
        self.selection_bounds = None
        self.tile_columns = 0
        build_workspace(self)
        self.refresh()
        self.after_idle(self.restore_saved_session)

    def register_drop(self):
        self.dnd_ready = False
        try:
            from tkinterdnd2 import DND_FILES, TkinterDnD
            TkinterDnD._require(self)
            for widget in (self.canvas, self.drop):
                widget.drop_target_register(DND_FILES)
                widget.dnd_bind('<<Drop>>', self.drop_pdf)
        except (ImportError, RuntimeError, tk.TclError):
            return
        self.dnd_ready = True
        self.drop.configure(text='PDF hier ablegen\noder zum Öffnen klicken')

    def drop_pdf(self, event):
        if self.busy:
            return 'refuse_drop'
        try:
            names = self.tk.splitlist(event.data)
            if len(names) != 1:
                raise ValueError('Bitte genau eine PDF ablegen.')
            path = Path(names[0])
            if path.suffix.lower() != '.pdf' or not path.is_file():
                raise ValueError('Bitte eine vorhandene PDF-Datei ablegen.')
        except (ValueError, OSError, tk.TclError) as exc:
            self.info.configure(text=str(exc))
            return 'refuse_drop'
        return 'copy' if self.open_pdf(path) else 'refuse_drop'

    def preview_resize(self, event=None):
        if self.engine:
            if self.fit_job:
                self.after_cancel(self.fit_job)
            self.fit_job = self.after_idle(self.resize_preview)

    def resize_preview(self):
        if self.busy:
            return
        self.fit_job = None
        if self.fit_active:
            self.fit_page()
        elif self.engine and hasattr(self, 'photo'):
            self.center_sheet(self.photo.width(), self.photo.height())

    def center_sheet(self, width, height):
        extra_x = max(0, self.canvas.winfo_width() - width)
        extra_y = max(0, self.canvas.winfo_height() - height)
        self.region = (-int(extra_x / 2), -int(extra_y / 2),
                       width + (extra_x+1)//2, height + (extra_y+1)//2)
        self.canvas.configure(scrollregion=self.region)

    def fit_page(self):
        if self.busy:
            return
        self.fit_active = True
        if self.engine:
            page = self.engine.doc[self.page].rect
            width, height = self.canvas.winfo_width(), self.canvas.winfo_height()
            if min(width, height) > 1:
                self.zoom = min(4, max(1, width - 16)/page.width, max(1, height - 16)/page.height)
            self.draw()

    def set_zoom(self, scale, anchor=None):
        if self.busy:
            return
        if not self.engine:
            return
        x, y = anchor or (self.canvas.winfo_width()/2, self.canvas.winfo_height()/2)
        px, py = self.canvas.canvasx(x)/self.zoom, self.canvas.canvasy(y)/self.zoom
        self.zoom = max(.25, min(4, scale))
        self.fit_active = False
        self.draw()
        left, top, right, bottom = self.region
        self.canvas.xview_moveto((px*self.zoom - x - left)/(right-left))
        self.canvas.yview_moveto((py*self.zoom - y - top)/(bottom-top))

    def zoom_step(self, direction, anchor=None):
        steps = [v / 100 for v in ZOOMS]
        if direction > 0:
            level = next((v for v in steps if v > self.zoom + .0001), steps[-1])
        else:
            level = next((v for v in reversed(steps) if v < self.zoom - .0001), steps[0])
        self.set_zoom(level, anchor)

    def wheel_zoom(self, event):
        sign = getattr(event, 'delta', 0)
        if not sign:
            sign = 1 if getattr(event, 'num', None) == 4 else -1
        self.zoom_step(sign, (event.x, event.y))
        return 'break'

    def tool_changed(self):
        self.canvas.configure(cursor='hand2' if self.tool.get() == 'Hand' else 'crosshair')
    def open_pdf(self, path=None, restore=False):
        if self.busy:
            return
        path = path or filedialog.askopenfilename(parent=self, initialdir=self.initial_dir,
                                                  filetypes=[('PDF', '*.pdf')])
        if not path:
            return
        try:
            engine = PdfEngine(path)
            if not len(engine.doc):
                engine.close()
                raise ValueError('PDF hat keine Seiten')
            if restore and not valid_selection(restore,engine.data,len(engine.doc)):
                engine.close()
                raise ValueError('Dateiprüfsumme oder Auswahl passt nicht zur Sitzung.')
            if self.engine:
                self.engine.close()
            self.engine, self.page = engine, 0
            self.source_path = Path(path).resolve()
            self.drop.place_forget()
            self.document.configure(text=self.source_path.name)
            self.title(f'Color Picker 1.50 · {self.source_path.name}')
            self.reset_color()
            self.fit_page()
            if restore:
                self.restore(restore)
            return True
        except Exception as exc:
            messagebox.showerror('PDF nicht geöffnet', str(exc), parent=self)

    def draw(self, pixels=None):
        if not self.engine:
            return
        try:
            document = self.proof_doc if self.proof_doc is not None else self.engine.doc
            if pixels is None:
                pixels = document[self.page].get_pixmap(matrix=fitz.Matrix(self.zoom,self.zoom),alpha=False).tobytes('ppm')
            self.photo = tk.PhotoImage(data=pixels)
            self.canvas.delete('all')
            self.canvas.create_image(0, 0, image=self.photo, anchor='nw')
            if self.preferred_area:
                area = self.preferred_area
                self.canvas.create_rectangle(area.x0 * self.zoom, area.y0 * self.zoom,
                                             area.x1 * self.zoom, area.y1 * self.zoom,
                                             outline='#38a169', dash=(7, 4), width=3,
                                             tags='preferred-area')
            if self.selection_bounds and self.proof_doc is None:
                self.canvas.create_rectangle(*(v*self.zoom for v in self.selection_bounds),
                                             outline='#00b8e4', width=2, tags='selection')
            self.center_sheet(self.photo.width(), self.photo.height())
            self.zoom_text.set('Einpassen' if self.fit_active else f'{round(self.zoom*100)} %')
            self.page_label.configure(text=f'Seite {self.page+1} / {len(self.engine.doc)}')
        except Exception as exc:
            messagebox.showerror('PDF-Vorschau', str(exc), parent=self)

    def navigate(self, delta):
        if self.busy:
            return
        if self.engine:
            target = max(0, min(len(self.engine.doc) - 1, self.page + delta))
            if target != self.page:
                self.page = target
                self.reset_color()
                if self.fit_active:
                    self.fit_page()
                else:
                    self.draw()

    def scale(self, factor):
        self.set_zoom(self.zoom * factor)

    def point(self, event):
        return self.canvas.canvasx(event.x), self.canvas.canvasy(event.y)

    def scroll_panel(self, event):
        # The toplevel bindtag receives child events; choose only the panel under the pointer.
        widget = event.widget
        while widget is not self and widget is not None:
            if widget is self.tile_canvas:
                delta = getattr(event, 'delta', 0)
                up = delta > 0 if delta else getattr(event, 'num', None) == 4
                units = max(1, abs(delta)//120) if delta else 1
                widget.yview_scroll(-units if up else units, 'units')
                return 'break'
            widget = getattr(widget, 'master', None)

    def refresh(self, notice=''):
        steps = {
            'open': ('Dokument öffnen', 'Eine PDF aus dem Explorer auf die Fläche ziehen oder per Klick öffnen.', 'PDF öffnen …', self.open_pdf),
            'color': ('Druckfarbe auswählen', 'Das gewünschte Druckobjekt direkt im Original anklicken.', 'Farbe im PDF auswählen', self.enable_pick),
            'area': ('Andruckbereich festlegen', 'Eine freie Fläche auf dem Bogen aufziehen. Die Vorschau entsteht beim Loslassen.', 'Bereich auf dem Bogen aufziehen', self.enable_pick),
            'preview': ('Platzierung prüfen', 'Die Vorschau zeigt die fertige Andruckdatei einschließlich Nummern und CMYK-Werten.', 'Andruckdatei erstellen', self.save_proof),
            'printed': ('Andruck vergleichen', 'Nach dem physischen Andruck die gedruckte Nummer unten oder auf dem Bogen anklicken.', 'Nummerierte Variante auswählen', self.focus_tiles),
            'decision': ('Variante ausgewählt', 'Farbe ins Ausgabe-PDF übernehmen oder die gewählte Rezeptur feiner abstufen.', 'Farbe übernehmen', self.take_color),
            'retry': ('Übernahme fortsetzen', 'Bereits gespeicherte Ergebnisse bleiben erhalten.', 'Offenen Schritt wiederholen', self.take_color),
            'done': ('Farbe übernommen', 'Die finale PDF wurde separat gespeichert.', 'Nächste PDF öffnen …', self.open_pdf),
        }
        heading, hint, action, fn = steps[self.step]
        if self.step == 'decision':
            heading += f' · Nr. {self.selected_variant.number:02d}'
        if self.step == 'preview':
            heading += f' · Runde {self.pending_round} · {len(self.variant_rows)} Varianten'
        if self.step == 'area' and self.color:
            heading += f' · {self.color.name or self.color.kind}'
        self.phase.configure(text=heading)
        self.info.configure(text=notice or hint)
        self.primary.configure(text=action, command=fn, state='normal')
        self.primary.grid_configure(columnspan=1 if self.step=='decision' else 2)
        if self.step == 'decision':
            self.secondary.grid(row=0,column=1,sticky='ew',padx=(6,0))
        else:
            self.secondary.grid_remove()
        if self.step in ('printed','decision'):
            self.palette.grid()
        else:
            self.palette.grid_remove()
        if self.engine:
            self.tools.grid()
        else:
            self.tools.grid_remove()
        for index, enabled in ((1,self.engine),(2,self.hit is not None),(3,self.hit is not None),
                               (4,self.session_file.is_file()),(5,bool(self.variant_rows)),(7,self.engine)):
            self.menu.entryconfigure(index,state='normal' if enabled else 'disabled')

    def enable_pick(self):
        self.tool.set('Auswahl')
        self.tool_changed()
        self.canvas.focus_set()

    def focus_tiles(self):
        if self.variant_tiles:
            self.variant_tiles[0].focus_set()

    def discard_preview(self):
        self.transfer = None
        if self.proof_doc is not None:
            self.proof_doc.close()
        self.proof_doc = self.andruck = self.saved_proof_path = self.selected_variant = None
        self.variant_rows = []
        for tile in self.variant_tiles:
            tile.destroy()
        self.variant_tiles.clear()

    def reset_color(self):
        if self.busy:
            return
        self.transfer = None
        self.discard_preview()
        self.hit = self.color = self.base = self.preferred_area = self.selection_bounds = None
        self.drag_start = None
        self.last_error = ''
        self.pending_round, self.andruck_number = 1, 0
        self.step = 'color'
        self.enable_pick()
        self.refresh()
        self.draw()

    def correct_area(self):
        if self.hit is None:
            return
        self.discard_preview()
        self.step = 'area'
        self.enable_pick()
        self.refresh()
        self.draw()

    def edit_recipe(self):
        if self.hit is None:
            return
        raw = simpledialog.askstring('Rezeptur', 'C / M / Y / K in Prozent', parent=self,
                                     initialvalue='/'.join(f'{v:g}' for v in (self.base or ())))
        if raw is not None:
            try:
                self.color = self.resolver.manual(self.color, raw)
                self.base = self.color.cmyk
                self.correct_area()
                if self.preferred_area:
                    self.prepare()
            except ValueError as exc:
                self.failure(exc)

    def begin(self,event):
        if self.busy:
            return
        if self.step=='open':
            self.open_pdf()
        elif self.tool.get()=='Hand':
            self.canvas.scan_mark(event.x,event.y)
        elif self.step in ('area','color','printed','decision'):
            self.drag_start = self.point(event)
            self.canvas.delete('drag')

    def drag(self,event):
        if self.busy:
            return
        if self.tool.get()=='Hand':
            self.canvas.scan_dragto(event.x,event.y,gain=1)
        elif self.drag_start and self.step=='area':
            self.canvas.delete('drag')
            self.canvas.create_rectangle(*self.drag_start,*self.point(event),outline='#45d3aa',
                                         width=3,dash=(6,3),tags='drag')

    def finish(self,event):
        if self.busy:
            return
        start,self.drag_start = self.drag_start,None
        if not start or self.tool.get()=='Hand':
            return
        end = self.point(event)
        point = fitz.Point(end[0]/self.zoom,end[1]/self.zoom)
        if self.step=='color':
            self.pick(point)
        elif self.step=='area':
            self.canvas.delete('drag')
            rect = selection_rect(start,end,self.zoom) & self.engine.doc[self.page].rect
            if rect.is_empty or min(rect.width,rect.height)<2:
                self.refresh('Der Bereich ist zu klein. Bitte ein Rechteck aufziehen.')
                return
            self.preferred_area = rect
            self.prepare()
        elif self.step in ('printed','decision'):
            for index, box in enumerate(self.andruck.footprints):
                if fitz.Rect(box.x0,box.y0,box.x1,box.y1).contains(point):
                    self.choose_variant(index)
                    break

    def pick(self, point):
        objects = self.engine.objects(self.page)
        candidates = [i for i,o in enumerate(objects) if o.kind!='ignore-text' and fitz.Rect(o.bounds).contains(point)]
        if len(candidates)!=1:
            self.refresh('Kein eindeutiges Objekt getroffen. Näher heranzoomen und eine freie Stelle der Farbe anklicken.')
            return
        self.hit = candidates[0]
        obj = objects[self.hit]
        self.selection_bounds = fitz.Rect(obj.bounds)
        self.color = self.resolver.resolve(obj.color)
        self.base = self.color.cmyk
        self.step = 'area'
        self.refresh()
        self.draw()
        if self.base is None:
            self.refresh('Keine eindeutige CMYK-Rezeptur. Unter Optionen Ausgangsrezeptur bearbeiten oder Farbe neu auswählen.')

    def failure(self,error):
        self.last_error = str(error)
        self.refresh(self.last_error)
        messagebox.showwarning('Color Picker · Vorgang angehalten', self.last_error, parent=self)

    def pdf_pool(self):
        if self.pool is None:
            self.pool = ProcessPoolExecutor(max_workers=1,mp_context=multiprocessing.get_context('spawn'))
        return self.pool

    def working(self, label, executor, fn, *args):
        # Tk processes native window events and the progress timer while the worker runs.
        self.busy = True
        self.primary.state(['disabled'])
        self.secondary.state(['disabled'])
        self.options.state(['disabled'])
        self.info.configure(text=label)
        self.progress.grid()
        self.progress.start(45)
        timer = None
        try:
            # Flush pending geometry before spawning the Windows worker.
            self.update_idletasks()
            done = tk.BooleanVar(self,value=False)
            job = executor.submit(fn,*args)
            def poll():
                nonlocal timer
                if job.done():
                    timer = None
                    done.set(True)
                else:
                    timer = self.after(30,poll)
            timer = self.after(1,poll)
            self.wait_variable(done)
            return job.result()
        finally:
            if timer:
                self.after_cancel(timer)
            self.progress.stop()
            self.progress.grid_remove()
            self.options.state(['!disabled'])
            self.secondary.state(['!disabled'])
            self.primary.state(['!disabled'])
            self.busy = False

    def prepare(self, rows=None):
        if self.busy:
            return
        self.discard_preview()
        self.step = 'area'
        self.primary.configure(state='disabled')
        self.info.configure(text='Platzierung wird geprüft …')
        try:
            self.update_idletasks()
            if self.base is None:
                raise ValueError('Bitte zuerst die Ausgangsrezeptur unter Optionen prüfen.')
            viewport = (self.canvas.winfo_width(), self.canvas.winfo_height())
            result,pixels = self.working('Varianten werden berechnet und auf dem Bogen dargestellt …',
                self.pdf_pool(),render_proof,self.engine.data,self.page,self.hit,tuple(self.preferred_area),
                self.base,self.pending_round,rows,self.zoom)
            proof = fitz.open(stream=result.data,filetype='pdf')
            self.proof_doc,self.andruck,self.variant_rows = proof,result,list(result.variants)
            self.step = 'preview'
            self.last_error = ''
            self.refresh()
            self.draw(pixels)
            if self.fit_active and viewport != (self.canvas.winfo_width(), self.canvas.winfo_height()):
                self.preview_resize()
            return True
        except Exception as exc:
            if isinstance(exc,IsolationError):
                reason = f'Objekt {self.hit} · {self.color.name or self.color.kind}. {exc} Bitte eine andere Druckfarbe auswählen.'
                self.reset_color()
                self.failure(reason)
            else:
                self.discard_preview()
                self.step = 'area'
                self.draw()
                self.failure(exc)
            return False

    def save_proof(self):
        if self.step!='preview':
            return
        try:
            # When session persistence failed, retry without writing a second PDF.
            if self.saved_proof_path and (not self.saved_proof_path.is_file() or
                                          self.saved_proof_path.read_bytes()!=self.andruck.data):
                self.saved_proof_path = None
            if self.saved_proof_path is None:
                proposed = default_save_path(self.source_path)
                path = filedialog.asksaveasfilename(parent=self, title='Andruckdatei erstellen',
                    initialdir=str(proposed.parent),initialfile=proposed.name,
                    defaultextension='.pdf',filetypes=[('PDF','*.pdf')])
                if not path:
                    self.refresh()
                    return
                save_andruck(self.andruck,path,self.source_path)
                self.saved_proof_path = Path(path)
            save_session(self.payload(printed=True),self.session_file)
        except (OSError,ValueError) as exc:
            self.failure(exc)
            return
        self.andruck_number = self.pending_round
        self.step = 'printed'
        self.make_tiles()
        self.refresh()
        self.iconify()

    def make_tiles(self):
        for tile in self.variant_tiles:
            tile.destroy()
        self.variant_tiles = []
        for i,row in enumerate(self.variant_rows):
            c,m,y,k = (v/100 for v in row.cmyk)
            rgb = [round(255*(1-v)*(1-k)) for v in (c,m,y)]
            bg = '#%02x%02x%02x' % tuple(rgb)
            fg = '#101819' if sum(v*w for v,w in zip(rgb,(.299,.587,.114)))>148 else 'white'
            tile = tk.Canvas(self.tile_inner, width=65,height=53,bg=bg,highlightthickness=2,
                             highlightbackground='#b5c3c4',highlightcolor='#1972b3',takefocus=True,
                             cursor='hand2')
            tile.create_text(10,9,text=f'{row.number:02d}',anchor='nw',font=('Segoe UI',18,'bold'),fill=fg)
            tile.bind('<Button-1>', lambda e,n=i: self.choose_variant(n))
            tile.bind('<Return>', lambda e,n=i: self.choose_variant(n))
            tile.bind('<space>', lambda e,n=i: self.choose_variant(n))
            self.variant_tiles.append(tile)
        self.layout_tiles(self.tile_canvas.winfo_width())
        self.tile_canvas.yview_moveto(0)

    def layout_tiles(self,width):
        cols = max(1,min(12,(width-10)//self.tile_width))
        for col in range(max(self.tile_columns,cols)):
            self.tile_inner.columnconfigure(col,weight=int(col<cols),uniform='ink' if col<cols else '')
        self.tile_columns = cols
        for i,tile in enumerate(self.variant_tiles):
            tile.grid(row=i//cols,column=i%cols,sticky='ew',padx=2,pady=2)

    def choose_variant(self,index, persist=True):
        if self.busy:
            return
        if self.step not in ('printed','decision') or not 0<=index<len(self.variant_rows):
            return
        self.selected_variant = self.variant_rows[index]
        self.step = 'decision'
        for i,tile in enumerate(self.variant_tiles):
            tile.configure(highlightbackground='#034e85' if i==index else '#b5c3c4')
        self.refresh()
        if persist:
            try:
                save_session(self.payload(printed=True),self.session_file)
            except OSError as exc:
                self.failure(exc)

    def refine(self):
        if self.busy:
            return
        if self.step=='decision':
            self.base = self.selected_variant.cmyk
            self.pending_round = self.andruck_number+1
            self.prepare()

    def transfer_report(self):
        flow = self.transfer or {}
        target = flow.get('customer') or {}
        name = self.color.name or self.color.kind
        recipe = ' / '.join(f'{v:g}' for v in self.selected_variant.cmyk)
        return '\n'.join((
            f'PDF-Farbe: {name} · CMYK {recipe}',
            f'Kundenfarbe: {target["customer"]} · {target["name"]} ({target["color_id"]})' if target else 'Kundenfarbe: nicht zugeordnet',
            f'Druck-PDF: {flow.get("path") or "nicht gespeichert"}',
            f'Einzel-CCT: {flow["written"][0]} gespeichert' if flow.get('written') else 'Einzel-CCT: nicht gespeichert',
            'Farbdatenbank: Kundenrezeptur gespeichert und zurückgelesen' if flow.get('database') else 'Farbdatenbank: nicht bestätigt',
            f'Farbabgleich: {flow.get("sync_status") or "nicht ausgeführt"}',
        ))

    def checkpoint_transfer(self):
        save_session(self.payload(printed=True),self.session_file)

    def take_color(self):
        if self.busy or self.step not in ('decision','retry'):
            return
        recipe = tuple(self.selected_variant.cmyk)
        try:
            flow = self.transfer or {}
            existing = Path(flow['path']) if flow.get('path') else None
            if existing is None or not existing.is_file() or sha256(existing.read_bytes()).hexdigest()!=flow['pdf_hash']:
                proposed = default_final_path(self.source_path)
                filename = filedialog.asksaveasfilename(parent=self,
                    title='Finale Druck-PDF speichern' if existing is None else 'Druck-PDF fehlt oder wurde geändert · neue Kopie speichern',
                    initialdir=str(proposed.parent),initialfile=proposed.name,
                    defaultextension='.pdf',filetypes=[('PDF','*.pdf')])
                if not filename:
                    return
                target = Path(filename).resolve()
                data = self.working('Finale Druck-PDF wird geprüft …',self.pdf_pool(),
                                    build_final_color,self.engine.data,self.page,[self.hit],recipe)
                save_final_color(data,target,self.source_path)
                flow.update(path=str(target),pdf_hash=sha256(data).hexdigest())
                self.transfer = flow
            self.step = 'retry'
            self.checkpoint_transfer()
            if self.ink_store is not None:
                if not flow.get('written'):
                    binding = choose_customer(self,self.ink_store,self.color.name or self.color.kind,recipe)
                    if binding is None:
                        self.refresh('PDF gespeichert. Die Zuordnung zur Kundenfarbe ist noch offen.')
                        return
                    ink, expected = binding
                    flow['customer'] = vars(ink)
                    self.checkpoint_transfer()
                    flow['written'] = self.ink_store.save(ink,recipe,expected)
                    self.checkpoint_transfer()
                ink = CustomerInk(**flow['customer'])
                if not flow.get('database'):
                    with ThreadPoolExecutor(max_workers=1) as executor:
                        self.working('Kundenrezeptur wird in der Farbdatenbank gesichert …',executor,
                                     self.ink_store.commit_overview,ink,recipe,flow['written'])
                    flow['database'] = True
                    self.checkpoint_transfer()
                if not flow.get('synced'):
                    flow['sync_status'] = 'nicht bestätigt'
                    with ThreadPoolExecutor(max_workers=1) as executor:
                        result = self.working('Helper-Farbabgleich läuft …',executor,
                                              self.ink_store.sync,ink,recipe,flow['written'])
                    flow['sync_status'] = '\n'.join((result.message,*result.warnings))
                    if self.sync_callback:
                        self.sync_callback(result)
                    if result.severity!='green':
                        raise ValueError('Abgleich mit Warnung. Bitte Hinweise prüfen und den offenen Schritt wiederholen.')
                    flow['synced'] = True
                    self.checkpoint_transfer()
            elif flow.get('customer'):
                raise ValueError('Für diese Kundenfarbe ist der vollständige Helper erforderlich.')
            clear_session(self.session_file)
        except Exception as exc:
            self.step = 'retry' if self.transfer else 'decision'
            self.refresh(str(exc))
            messagebox.showwarning('Übernahme offen',self.transfer_report()+'\n\n'+str(exc),parent=self)
            return
        self.step = 'done'
        self.refresh(f'Finale Druck-PDF gespeichert: {self.transfer["path"]}')
        messagebox.showinfo('Übernahme abgeschlossen' if self.ink_store else 'Druck-PDF gespeichert',
                            self.transfer_report(),parent=self)

    def payload(self, printed=False):
        row = self.selected_variant
        return dict(transfer=self.transfer,source=str(self.source_path),source_sha256=sha256(self.engine.data).hexdigest(),
                    page=self.page,selected_indices=[self.hit],base_cmyk=self.base,
                    preferred_area=tuple(self.preferred_area),pending_round=self.pending_round,
                    andruck_number=self.pending_round if printed else self.andruck_number,
                    andruck_path=str(self.saved_proof_path) if self.saved_proof_path else None,
                    andruck_sha256=sha256(self.andruck.data).hexdigest(),
                    selected_number=row.number if row else 1,choice_confirmed=row is not None,
                    variants=[vars(v) for v in self.variant_rows])

    def export_session(self):
        if not self.variant_rows:
            return
        path = filedialog.asksaveasfilename(parent=self,title='Sitzung exportieren',defaultextension='.json',
                                           filetypes=[('Sitzung','*.json')])
        if path:
            try:
                write_session(self.payload(),path)
            except (OSError,ValueError) as exc:
                self.failure(exc)

    def import_session(self):
        path = filedialog.askopenfilename(parent=self,title='Sitzung öffnen',filetypes=[('Sitzung','*.json')])
        if not path:
            return
        saved = load_session(path)
        if not saved:
            self.failure('Sitzungsdatei ungültig.')
            return
        source = filedialog.askopenfilename(parent=self,title='Zugehöriges Original wählen',filetypes=[('PDF','*.pdf')])
        if source:
            self.open_pdf(source,restore=dict(saved,andruck_path=None,transfer=None))

    def restore_saved_session(self):
        if self.busy:
            return
        if not self.engine and self.session_file.is_file():
            self.recall()

    def recall(self):
        saved = load_session(self.session_file)
        if saved and isinstance(saved.get('source'),str) and Path(saved['source']).is_file():
            self.open_pdf(saved['source'],restore=saved)
        else:
            self.refresh('Gesicherte Sitzung oder Original-PDF fehlt.')

    def restore(self,saved):
        if not valid_selection(saved,self.engine.data,len(self.engine.doc)) or len(saved['selected_indices'])!=1:
            self.failure('Dateiprüfsumme oder Auswahl passt nicht zur Sitzung.')
            return
        self.page = saved.get('page',0)
        objs = self.engine.objects(self.page)
        idx = saved['selected_indices'][0]
        if idx>=len(objs):
            self.failure('Gesichertes Objekt fehlt.')
            return
        self.hit = idx
        self.color = self.resolver.resolve(objs[idx].color)
        self.selection_bounds = fitz.Rect(objs[idx].bounds)
        self.base = tuple(saved.get('base_cmyk') or saved['variants'][0]['cmyk'])
        self.andruck_number = saved.get('andruck_number',0)
        self.pending_round = saved.get('pending_round',max(1,self.andruck_number))
        self.preferred_area = fitz.Rect(saved['preferred_area']) if saved.get('preferred_area') else None
        self.correct_area()
        if not self.preferred_area:
            return
        rows = [ColorVariant(v['number'],v['label'],v['group'],tuple(v['cmyk']),bool(v.get('original'))) for v in saved['variants']]
        if not self.prepare(rows):
            return
        path = Path(saved['andruck_path']) if saved.get('andruck_path') else None
        if path and path.is_file() and self.pending_round==self.andruck_number:
            data = path.read_bytes()
            if sha256(data).hexdigest()==saved.get('andruck_sha256'):
                self.proof_doc.close()
                self.proof_doc = fitz.open(stream=data,filetype='pdf')
                self.andruck = Andruck(data,self.andruck.footprints,self.andruck.original,self.andruck.labels,tuple(rows))
                self.saved_proof_path = path
                self.step = 'printed'
                self.make_tiles()
                if saved.get('choice_confirmed'):
                    self.choose_variant(saved['selected_number']-1,persist=False)
                if self.selected_variant and isinstance(saved.get('transfer'),dict):
                    self.transfer = saved['transfer']
                    self.step = 'retry'
                self.refresh()
                self.draw()

    def show_diagnosis(self):
        if not self.engine:
            return
        objs = self.engine.objects(self.page)
        text = [self.source_path.name, f'SHA-256  {sha256(self.engine.data).hexdigest()}',
                f'Seite {self.page+1} von {len(self.engine.doc)}',
                'Objekte  '+', '.join(f'{n} × {kind}' for kind,n in Counter(o.kind for o in objs).items())]
        if self.hit is not None:
            text.append(f'Objektindex {self.hit} · {objs[self.hit].color.name or objs[self.hit].color.kind}')
        if self.last_error:
            text.append(self.last_error)
        messagebox.showinfo('PDF-Diagnose','\n'.join(text),parent=self)

    def close(self):
        if self.busy:
            return
        if self.pool is not None:
            self.pool.shutdown(wait=False,cancel_futures=True)
        if self.fit_job:
            self.after_cancel(self.fit_job)
        self.discard_preview()
        if self.engine:
            self.engine.close()
        self.destroy()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('pdf', nargs='?')
    args = parser.parse_args()
    root = tk.Tk()
    root.withdraw()
    dialog = ColorPickerDialog(root)
    dialog.protocol('WM_DELETE_WINDOW', lambda: (dialog.close(), root.destroy()))
    if args.pdf:
        dialog.open_pdf(args.pdf)
    root.mainloop()


if __name__ == '__main__':
    main()
