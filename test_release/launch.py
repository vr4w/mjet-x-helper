"""Interactive Windows acceptance with a dedicated, local test database."""
from pathlib import Path
import tkinter as tk
from color_picker.dialog import ColorPickerDialog
from color_picker.workspace import configure_windows_dpi
from test_release.customer_trial import fixture
from test_release.sample import vector_sample


def main():
    directory = Path(__file__).resolve().parent
    if directory.name=='test_release':
        directory = directory.parent
    trial = directory.parent/'Pruefdaten'
    trial.mkdir(exist_ok=True)
    config,manager = fixture(trial,resume=True)
    pdf = trial/'Farbprobe.pdf'
    if not pdf.exists():
        with pdf.open('xb') as handle:
            handle.write(vector_sample())
    configure_windows_dpi()
    root = tk.Tk()
    root.withdraw()
    dialog = ColorPickerDialog(root,initial_dir=str(trial),config=config,color_manager=manager)
    dialog.protocol('WM_DELETE_WINDOW',lambda: None if dialog.busy else (dialog.close(),root.destroy()))
    if not dialog.session_file.exists():
        dialog.open_pdf(pdf)
    root.mainloop()


if __name__=='__main__':
    from multiprocessing import freeze_support
    freeze_support()
    main()
