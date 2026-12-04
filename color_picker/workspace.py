"""Window layout for the PDF work surface, ink inspector and proof palette."""
import tkinter as tk
from tkinter import ttk
from tkinter.font import nametofont

ZOOMS = (25, 50, 75, 100, 125, 150, 200, 300, 400)


def configure_windows_dpi():
    """Let Tk measure system fonts and pixels at the Windows desktop DPI."""
    import sys
    if sys.platform == 'win32':
        import ctypes
        ctypes.windll.user32.SetProcessDPIAware()


def scroll_frame(parent, height, background):
    """Provide one vertical scrollbar, keeping children at the viewport width."""
    host = ttk.Frame(parent)
    canvas = tk.Canvas(host, height=height, width=1, highlightthickness=0, background=background)
    bar = ttk.Scrollbar(host, command=canvas.yview)
    canvas.configure(yscrollcommand=bar.set)
    canvas.pack(side='left', fill='both', expand=True)
    bar.pack(side='right', fill='y')
    inner = ttk.Frame(canvas, padding=(4, 2))
    window = canvas.create_window(0, 0, window=inner, anchor='nw')
    inner.bind('<Configure>', lambda e: canvas.configure(scrollregion=canvas.bbox(window)))
    canvas.bind('<Configure>', lambda e: canvas.itemconfigure(window, width=e.width))
    return host, canvas, inner


def build_workspace(d):
    unit = nametofont('TkDefaultFont').measure('0')
    d.geometry(f'{min(1340, int(d.winfo_screenwidth()*.94))}x{min(870, int(d.winfo_screenheight()*.84))}')
    d.minsize(min(760, d.winfo_screenwidth()), min(500, d.winfo_screenheight()-70))
    header = tk.Frame(d, bg='#173740', padx=14, pady=8)
    header.pack(fill='x')
    tk.Label(header, text='Color Picker', font=('Segoe UI', 16, 'bold'),
             bg='#173740', fg='white').pack(side='left')
    d.document = tk.Label(header, text='Kein Dokument geöffnet', bg='#173740', fg='#c5dedc',
                          anchor='w', width=1)
    d.document.pack(side='left', fill='x', expand=True, padx=14)
    more = ttk.Menubutton(header, text='Optionen')
    d.options = more
    more.pack(side='right')
    menu = tk.Menu(more, tearoff=False)
    more.configure(menu=menu)
    d.menu = menu
    for label, fn in [
        ('PDF wechseln …', d.open_pdf), ('Farbe neu auswählen', d.reset_color),
        ('Andruckbereich korrigieren', d.correct_area),
        ('Ausgangsrezeptur bearbeiten …', d.edit_recipe),
        ('Letzten gesicherten Andruck aufrufen', d.recall),
        ('Sitzung exportieren …', d.export_session), ('Sitzung importieren …', d.import_session),
        ('PDF-Diagnose …', d.show_diagnosis)]:
        menu.add_command(label=label, command=fn)
    d.columnconfigure(0, weight=1)
    body = ttk.Frame(d, padding=(12, 8))
    body.pack(fill='both', expand=True)
    body.columnconfigure(0, weight=1)
    body.rowconfigure(2, weight=1)
    d.phase = ttk.Label(body, font=('Segoe UI', 14, 'bold'))
    d.phase.grid(row=0, column=0, sticky='w')
    d.info = ttk.Label(body, padding=(0, 3), wraplength=680)
    d.info.grid(row=1, column=0, sticky='ew')
    upper = ttk.Frame(body)
    upper.grid(row=2, column=0, sticky='nsew')
    upper.columnconfigure(0, weight=1)
    upper.rowconfigure(1, weight=1)
    tools = ttk.Frame(upper)
    d.tools = tools
    tools.grid(row=0, column=0, sticky='ew', pady=(0, 4))
    ttk.Button(tools, text='‹', width=3, command=lambda: d.navigate(-1)).pack(side='left')
    d.page_label = ttk.Label(tools, anchor='center')
    d.page_label.pack(side='left', padx=4)
    ttk.Button(tools, text='›', width=3, command=lambda: d.navigate(1)).pack(side='left')
    d.zoom_text = tk.StringVar(value='Einpassen')
    zoom = ttk.Combobox(tools, textvariable=d.zoom_text, state='readonly', width=10,
                        values=('Einpassen',) + tuple(f'{n} %' for n in ZOOMS))
    zoom.bind('<<ComboboxSelected>>', lambda e: d.fit_page() if zoom.get() == 'Einpassen'
              else d.set_zoom(int(zoom.get().split()[0])/100))
    zoom.pack(side='left', padx=6)
    d.tool = tk.StringVar(value='Auswahl')
    for name in ('Auswahl', 'Hand'):
        ttk.Radiobutton(tools, text=name, value=name, variable=d.tool,
                        command=d.tool_changed).pack(side='left', padx=3)
    view = ttk.Frame(upper)
    view.grid(row=1, column=0, sticky='nsew')
    view.rowconfigure(0, weight=1)
    view.columnconfigure(0, weight=1)
    d.canvas = tk.Canvas(view, width=1, height=1, background='#344449', cursor='crosshair',
                         highlightthickness=0)
    xs = ttk.Scrollbar(view, orient='horizontal', command=d.canvas.xview)
    ys = ttk.Scrollbar(view, command=d.canvas.yview)
    d.canvas.configure(xscrollcommand=xs.set, yscrollcommand=ys.set)
    d.canvas.grid(row=0, column=0, sticky='nsew')
    ys.grid(row=0, column=1, sticky='ns')
    xs.grid(row=1, column=0, sticky='ew')
    d.drop = tk.Button(d.canvas, text='PDF öffnen …', command=d.open_pdf, padx=20, pady=18,
                       bg='#edf4f2', fg='#173740', font=('Segoe UI', 12), cursor='hand2')
    d.drop.place(relx=.5, rely=.5, anchor='center')
    d.canvas.bind('<Configure>', d.preview_resize)
    d.canvas.bind('<ButtonPress-1>', d.begin)
    d.canvas.bind('<B1-Motion>', d.drag)
    d.canvas.bind('<ButtonRelease-1>', d.finish)
    for event in ('<MouseWheel>', '<Button-4>', '<Button-5>'):
        d.canvas.bind(event, d.wheel_zoom)
    d.palette, d.tile_canvas, d.tile_inner = scroll_frame(body, 205, '#eff3f2')
    d.palette.grid(row=3, column=0, sticky='ew', pady=(5, 0))
    d.tile_canvas.bind('<Configure>', lambda e: d.layout_tiles(e.width), add='+')
    d.tile_width = max(90, unit*12)
    d.variant_tiles = []
    actions = ttk.Frame(body)
    actions.grid(row=4, column=0, sticky='ew', pady=(8, 0))
    actions.columnconfigure(0, weight=1)
    actions.columnconfigure(1, weight=1)
    style = ttk.Style(d)
    style.configure('Guided.TButton', font=('Segoe UI', 14, 'bold'), padding=(14, 11))
    d.primary = ttk.Button(actions, style='Guided.TButton')
    d.primary.grid(row=0, column=0, columnspan=2, sticky='ew')
    d.secondary = ttk.Button(actions, style='Guided.TButton', text='Weitere Abstufung', command=d.refine)
    for event in ('<MouseWheel>', '<Button-4>', '<Button-5>'):
        d.bind(event, d.scroll_panel, add='+')
    d.progress = ttk.Progressbar(body, mode='indeterminate',length=112)
    d.progress.grid(row=0,column=0,sticky='e')
    d.progress.grid_remove()
    d.register_drop()


def choose_customer(parent, store, source_name, recipe):
    """Require an explicit selection of customer and stable record, including for a single hit."""
    rows = store.choices()
    if not rows:
        raise ValueError('Keine zugeordnete Kundenfarbe. In der Farbübersicht einen Datensatz mit Kunde und Farb-ID anlegen oder zuordnen.')
    window = tk.Toplevel(parent)
    window.title('Kundenfarbe zuordnen')
    window.transient(parent)
    frame = ttk.Frame(window,padding=14)
    frame.pack(fill='both',expand=True)
    ttk.Label(frame,text=f'{source_name} · CMYK ' + ' / '.join(f'{v:g}' for v in recipe)).pack(anchor='w')
    ttk.Label(frame,text='Kunde, Farbbezeichnung oder Farb-ID suchen').pack(anchor='w',pady=(10,2))
    query = tk.StringVar()
    entry = ttk.Entry(frame,textvariable=query)
    entry.pack(fill='x')
    choices = tk.Listbox(frame,width=65,height=10,exportselection=False)
    choices.pack(fill='both',expand=True,pady=5)
    filtered = []
    selected = []
    binding = []
    detail = ttk.Label(frame, wraplength=480)
    detail.pack(anchor='w',pady=4)
    def inspect(event=None):
        binding.clear()
        if choices.curselection():
            row = filtered[choices.curselection()[0]]
            try:
                expected, old = store.describe(row)
                binding.append((row,expected))
                detail.configure(text=f'Aktuell: {old} · Einzeldatei: {expected[0]}')
            except (OSError,ValueError) as exc:
                detail.configure(text=str(exc))
        action.configure(state='normal' if binding else 'disabled')
    def select():
        if binding:
            selected.append(binding[0])
            window.destroy()
    action = ttk.Button(frame,text='Dieser Kundenfarbe zuordnen',command=select,state='disabled')
    action.pack(side='right')
    ttk.Button(frame,text='Abbrechen',command=window.destroy).pack(side='left')
    def populate(*_):
        binding.clear()
        detail.configure(text='')
        filtered[:] = [r for r in rows if query.get().casefold() in r.label.casefold()]
        choices.delete(0,'end')
        for row in filtered:
            choices.insert('end',row.label)
        action.configure(state='disabled')
    query.trace_add('write',populate)
    choices.bind('<<ListboxSelect>>',inspect)
    window.bind('<Escape>',lambda e: window.destroy())
    populate()
    window.grab_set()
    entry.focus_set()
    parent.wait_window(window)
    return selected[0] if selected else None
