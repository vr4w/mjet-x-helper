"""Exercise the installed Helper layout with temporary synthetic data only."""
from pathlib import Path
from tempfile import TemporaryDirectory
import tkinter as tk
from unittest.mock import patch

from window_layout import window_work_area,outer_rectangle


def run():
    from main import MainApp
    from test_release.customer_trial import fixture
    with TemporaryDirectory() as temp:
        config,manager=fixture(Path(temp))
        config.update(always_on_top=False,window_geometry="260x400+40+40")
        root=tk.Tk();errors=[];root.report_callback_exception=lambda *args:errors.append(str(args[1]))
        try:
            with patch.object(MainApp,"maybe_open_initial_setup"),patch.object(MainApp,"startup_color_check"),patch.object(MainApp,"check_for_updates_startup"),patch.object(MainApp,"_schedule_status_refresh",lambda app:app.refresh_statuses()):
                app=MainApp(root,config,manager.logger);root.update()
                assert not app.pdf_button_grid.winfo_ismapped()
                app.pdf_toggle_button.invoke();root.update()
                assert app.pdf_button_grid.winfo_ismapped() and len(app.pdf_button_grid.winfo_children())==4
                assert abs(app.color_mixer_button.winfo_width()-app.color_picker_button.winfo_width())<=1
                app.rechner_button.invoke();root.update()
                area=window_work_area(root);outer=outer_rectangle(root)
                assert area.left<=outer.left and area.top<=outer.top and outer.right<=area.right and outer.bottom<=area.bottom
                for widget in app.calc_frame.winfo_children():
                    for control in [widget,*widget.winfo_children()]:
                        assert control.winfo_ismapped()
                        assert area.top<=control.winfo_rooty() and control.winfo_rooty()+control.winfo_height()<=area.bottom
                        assert control.winfo_rooty()+control.winfo_height()<=root.winfo_rooty()+root.winfo_height()
                app.calc_entry.insert(0,"(7+5)/3");app.calculate_expression()
                assert app.calc_result.cget("text")=="Ergebnis: 4"
                assert not errors,errors
        finally:root.destroy()
