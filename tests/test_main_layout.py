"""Synthetic main-window layout checks; never opens production configuration."""
import json
import os
from pathlib import Path
import tempfile
import tkinter as tk
import unittest
from unittest.mock import patch

from main import MainApp
from window_layout import Rect,fit_rectangle,outer_rectangle,window_work_area


class WindowBoundsTests(unittest.TestCase):
    def test_keep_existing_position_when_it_fits(self):
        self.assertEqual(fit_rectangle(Rect(0,0,1920,1040),120,80,280,700),Rect(120,80,400,780))
    def test_taskbar_and_negative_monitor_coordinates(self):
        self.assertEqual(fit_rectangle(Rect(-1280,0,0,680),-270,40,300,700),Rect(-300,0,0,680))
        self.assertEqual(fit_rectangle(Rect(48,40,1920,1040),0,0,260,650),Rect(48,40,308,690))


@unittest.skipUnless(os.environ.get("MJET_GUI_TESTS")=="1","native GUI job only")
class MainWindowGuiTests(unittest.TestCase):
    def setUp(self):
        from test_release.customer_trial import fixture
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup)
        folder=Path(self.temp.name);config,manager=fixture(folder)
        config.update(always_on_top=False,window_geometry="260x400+40+40")
        self.root=tk.Tk();self.addCleanup(self.root.destroy)
        self.errors=[];self.root.report_callback_exception=lambda *args:self.errors.append(str(args[1]))
        for name in ("maybe_open_initial_setup","startup_color_check","check_for_updates_startup"):
            patcher=patch.object(MainApp,name);patcher.start();self.addCleanup(patcher.stop)
        patcher=patch.object(MainApp,"_schedule_status_refresh",lambda app:app.refresh_statuses());patcher.start();self.addCleanup(patcher.stop)
        self.app=MainApp(self.root,config,manager.logger)
        self.root.update()

    def assert_visible(self,widget,area):
        self.assertTrue(widget.winfo_ismapped(),str(widget))
        x,y=widget.winfo_rootx(),widget.winfo_rooty()
        right,bottom=x+widget.winfo_width(),y+widget.winfo_height()
        self.assertGreaterEqual(x,area.left);self.assertGreaterEqual(y,area.top)
        self.assertLessEqual(right,area.right);self.assertLessEqual(bottom,area.bottom)
        # Also prove containment in its actual client window, not only the screen.
        self.assertGreaterEqual(y,self.root.winfo_rooty())
        self.assertLessEqual(bottom,self.root.winfo_rooty()+self.root.winfo_height())

    def capture(self,name):
        folder=os.environ.get("MJET_GUI_ARTIFACTS")
        if folder:
            from PIL import ImageGrab
            target=Path(folder);target.mkdir(parents=True,exist_ok=True)
            outer=outer_rectangle(self.root)
            ImageGrab.grab(bbox=(outer.left,outer.top,outer.right,outer.bottom)).save(target/(name+".png"))

    def test_collapsed_pdf_equal_buttons_and_unchanged_actions(self):
        app=self.app
        self.assertFalse(app.pdf_controls_visible);self.assertFalse(app.pdf_button_grid.winfo_ismapped())
        self.assertEqual(app.color_mixer_button.grid_info()["row"],app.color_picker_button.grid_info()["row"])
        self.assertLessEqual(abs(app.color_mixer_button.winfo_width()-app.color_picker_button.winfo_width()),1)
        self.assertEqual(app.color_mixer_button.cget("text"),"🎚 Farbmischer")
        self.assertEqual(app.color_picker_button.cget("text"),"Color-Picker")
        app.pdf_toggle_button.invoke();self.root.update()
        self.assertTrue(app.pdf_controls_visible)
        buttons=app.pdf_button_grid.winfo_children();self.assertEqual(len(buttons),4)
        with patch.object(app,"choose_pdf_for_reduction") as choose:
            for button in buttons:button.invoke()
            self.assertEqual([c.args[0] for c in choose.call_args_list],[.05,.07,.1,.15])
        app.pdf_toggle_button.invoke();self.root.update();self.assertFalse(app.pdf_controls_visible)
        app.toggle_calculator();self.root.update()
        app.calc_entry.insert(0,"(7+5)/3");app.calculate_expression()
        self.assertEqual(app.calc_result.cget("text"),"Ergebnis: 4")
        app._clear_calc();app.calc_entry.insert(0,"72");app.convert_pt_to_mm()
        self.assertEqual(app.calc_result.cget("text"),"25.4 mm")
        app._clear_calc();app.calc_entry.insert(0,"25.4");app.convert_mm_to_pt()
        self.assertEqual(app.calc_result.cget("text"),"72 pt")
        self.capture("calculator-native")
        self.assertEqual(self.errors,[])

    @unittest.skipUnless(os.name=="nt","Windows monitor/DPI matrix")
    def test_full_calculator_across_work_areas_and_dpi(self):
        native=window_work_area(self.root);records=[]
        for percent in (100,125,150,175,200):
            self.root.tk.call("tk","scaling",percent/100*96/72)
            for width,height in ((1920,1040),(1366,728),(1280,680),(1024,728),(800,560)):
                area=Rect(native.left,native.top,native.left+min(width,native.width),native.top+min(height,native.height))
                with patch("window_layout.window_work_area",return_value=area):
                    # Start with the PDF buttons open, then open the full calculator.
                    if self.app.calc_frame.winfo_manager():self.app.toggle_calculator()
                    self.app._set_pdf_controls(True);self.root.update_idletasks()
                    self.app.toggle_calculator();self.root.update()
                    outer=outer_rectangle(self.root)
                    self.assertGreaterEqual(outer.left,area.left);self.assertGreaterEqual(outer.top,area.top)
                    self.assertLessEqual(outer.right,area.right);self.assertLessEqual(outer.bottom,area.bottom)
                    self.assert_visible(self.app.calc_entry,area);self.assert_visible(self.app.rechner_button,area)
                    for widget in self.app.calc_frame.winfo_children():
                        self.assert_visible(widget,area)
                        for child in widget.winfo_children():self.assert_visible(child,area)
                    self.assertLessEqual(self.app.normal_frame.winfo_y()+self.app.normal_frame.winfo_height(),self.app.container.winfo_height())
                    record=dict(dpi_percent=percent,work_area=[area.left,area.top,area.right,area.bottom],outer=[outer.left,outer.top,outer.right,outer.bottom],font_factor=self.app.window_layout.font_factor,spacing=self.app.window_layout.spacing_factor,pdf_open=self.app.pdf_controls_visible)
                    records.append(record)
                    if percent in (100,150,200) and width==800:self.capture(f"calculator-{percent}-small")
        folder=os.environ.get("MJET_GUI_ARTIFACTS")
        if folder:Path(folder,"layout-matrix.json").write_text(json.dumps(records,indent=2))
        self.assertEqual(self.errors,[])

if __name__=="__main__":unittest.main()
