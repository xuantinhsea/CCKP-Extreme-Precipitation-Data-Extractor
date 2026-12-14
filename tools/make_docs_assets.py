"""Regenerate the example files (examples/) and the user-manual screenshots (docs/images/).

Drives the real application window off-screen, so the examples are exactly what
"Export table…" and "Save chart…" produce. Needs the extremesdata folder.

    python tools/make_docs_assets.py

Uses a throw-away settings file, so your own app settings are not touched.
"""
from __future__ import annotations

import shutil
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from PyQt6.QtCore import QPoint, QPointF, QRect, QRectF, QSettings, Qt  # noqa: E402
from PyQt6.QtGui import QColor, QFont, QPainter, QPen  # noqa: E402

_settings_dir = Path(tempfile.mkdtemp(prefix="cckp_docs_"))
QSettings.setDefaultFormat(QSettings.Format.IniFormat)
QSettings.setPath(QSettings.Format.IniFormat, QSettings.Scope.UserScope, str(_settings_dir))

import cckp_gui as gui  # noqa: E402

EXAMPLES = ROOT / "examples"
IMAGES = ROOT / "docs" / "images"
REGION_TEXT = "Region II"            # Cagayan Valley, Philippines
EXAMPLE_VARS = ["climatology", "returnlevel100yr", "frp100yr", "changefactorfaep100yr"]
ACCENT = QColor("#f97316")

errors: list = []
sys.excepthook = lambda t, e, tb: errors.append(e) or sys.__excepthook__(t, e, tb)

app = gui.create_app([])
w = gui.CCKPMainWindow()
w.setAttribute(Qt.WidgetAttribute.WA_DontShowOnScreen)
w.resize(1480, 900)
w.show()


# ---------------------------------------------------------------------------- helpers

def pump(sec: float = 0.4) -> None:
    end = time.time() + sec
    while time.time() < end:
        app.processEvents()
        time.sleep(0.01)


def rect_of(widget, pad: int = 0) -> QRect:
    r = QRect(widget.mapTo(w, QPoint(0, 0)), widget.size())
    return r.adjusted(-pad, -pad, pad, pad).intersected(w.rect())


def ancestor(widget, cls):
    p = widget.parentWidget()
    while p is not None and not isinstance(p, cls):
        p = p.parentWidget()
    return p


def save(pix, name: str) -> None:
    pix.save(str(IMAGES / name))
    print("  image  ", name)


def crop(widgets, name: str, pad: int = 8, clip=None, max_height: int = 0) -> None:
    pump()
    widgets = widgets if isinstance(widgets, (list, tuple)) else [widgets]
    r = rect_of(widgets[0], pad)
    for extra in widgets[1:]:
        r = r.united(rect_of(extra, pad))
    if clip is not None:
        r = r.intersected(rect_of(clip, pad))
    if max_height:
        r.setHeight(min(r.height(), max_height))
    save(w.grab(r), name)


def callouts(pix, items) -> None:
    """Orange outline + lettered badge for each (letter, rect[, badge position])."""
    p = QPainter(pix)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    font = QFont("Segoe UI", 11)
    font.setBold(True)
    p.setFont(font)
    for letter, r, *where in items:
        where = where[0] if where else "top-right"
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.setPen(QPen(ACCENT, 3))
        p.drawRoundedRect(QRectF(r).adjusted(2, 2, -2, -2), 8, 8)
        c = {"top-right": QPointF(r.right() - 20, r.top() + 2),
             "top-left": QPointF(r.left() + 20, r.top() + 2),
             "right": QPointF(r.right() - 2, r.center().y())}[where]
        p.setPen(QPen(QColor("white"), 2))
        p.setBrush(ACCENT)
        p.drawEllipse(c, 15, 15)
        p.setPen(QColor("white"))
        p.drawText(QRectF(c.x() - 15, c.y() - 15, 30, 30), Qt.AlignmentFlag.AlignCenter, letter)
    p.end()


def select_data(combo, data) -> None:
    i = combo.findData(data)
    assert i >= 0, data
    combo.setCurrentIndex(i)


def extract() -> None:
    assert w.extract_btn.isEnabled(), w.summary_label.text()
    w._extract()
    while w._running:
        app.processEvents()
        time.sleep(0.01)
    pump()
    print("  extract", w.statusBar().currentMessage())


def save_chart(name: str) -> None:
    chart = w.chart_area.current_chart()
    chart.figure.savefig(EXAMPLES / name, dpi=200, bbox_inches="tight", facecolor="white")
    print("  example", name)


def save_table(name: str) -> None:
    w.table_panel.current_frame().to_csv(EXAMPLES / name, index=False)
    print("  example", name)


# ---------------------------------------------------------------------------- run

def main() -> None:
    if not w.extractor.extremes_dir.is_dir():
        sys.exit("The extremesdata folder was not found next to the project.")
    EXAMPLES.mkdir(exist_ok=True)
    IMAGES.mkdir(parents=True, exist_ok=True)
    shutil.copy2(ROOT / "assets" / "app_icon.png", IMAGES / "app_icon.png")
    w.statusBar().clearMessage()
    region_card = ancestor(w.country_combo, gui.Card)
    data_card = ancestor(w.indicator_combo, gui.Card)
    footer = w.extract_btn.parentWidget()
    header = w.result_combo.parentWidget()

    # Welcome page
    pump(0.6)
    save(w.grab(), "welcome.png")

    # Example 1 set-up: Cagayan Valley, rx1day, period statistics, 4 variables, 3 percentiles
    select_data(w.country_combo, "PHL")
    w.level_seg.set_value("one")
    w.region_combo.setCurrentIndex(w.region_combo.findText(REGION_TEXT, Qt.MatchFlag.MatchContains))
    select_data(w.indicator_combo, "rx1day")
    w.output_seg.set_value("climatology")
    select_data(w.temporal_combo, "period")
    for chip in w.pct_chips.values():
        chip.setChecked(True)
    w.var_picker.set_selected(EXAMPLE_VARS)
    pump()
    crop(w.sidebar, "sidebar_example1.png", pad=0)

    w.var_picker.search.setText("100-year")
    crop(w.variables_card, "variable_filter.png", pad=2, clip=w.sidebar_scroll.viewport())
    w.var_picker.search.setText("")

    extract()
    w.statusBar().clearMessage()
    w.tabs.setCurrentIndex(0)
    pump()

    # Window tour with lettered call-outs
    pix = w.grab()
    callouts(pix, [
        ("A", rect_of(region_card)), ("B", rect_of(data_card)),
        ("C", rect_of(w.variables_card).intersected(rect_of(w.sidebar_scroll.viewport(), -4))),
        ("D", rect_of(footer, -4), "right"), ("E", rect_of(header)), ("F", rect_of(w.page_stack)),
        ("G", rect_of(w.statusBar()), "top-left"),
    ])
    save(pix, "window_tour.png")

    crop(w.page_stack, "table_long.png", pad=2)
    save_table("Example1_Cagayan_Valley_rx1day_climatology.csv")
    w.table_panel.layout_seg.set_value("wide")
    crop(w.page_stack, "table_wide.png", pad=2)
    save_table("Example1_Cagayan_Valley_rx1day_climatology_wide.csv")
    w.table_panel.layout_seg.set_value("long")
    w.table_panel.filter_edit.setText("frp100yr ssp245")
    pump(0.6)
    crop(w.page_stack, "table_filter.png", pad=2, max_height=470)
    w.table_panel.filter_edit.setText("")
    pump(0.4)

    w.tabs.setCurrentIndex(1)
    clim = w.chart_area.clim
    select_data(clim.var_combo, "frp100yr")
    clim.range_seg.set_value("band")
    crop(w.page_stack, "chart_climatology.png", pad=2)
    save_chart("Example1_Cagayan_Valley_rx1day_frp100yr_chart.png")
    select_data(clim.var_combo, "changefactorfaep100yr")
    clim.range_seg.set_value("bars")
    crop(w.page_stack, "chart_errorbars.png", pad=2)
    save_chart("Example1_Cagayan_Valley_rx1day_changefactor100yr_chart.png")
    clim.range_seg.set_value("band")

    # Example 2: annual time series for the same region
    w.output_seg.set_value("timeseries")
    pump()
    crop([region_card, data_card], "sidebar_timeseries.png", pad=6)
    extract()
    w.statusBar().clearMessage()
    w.tabs.setCurrentIndex(1)
    pump()
    save_chart("Example2_Cagayan_Valley_rx1day_timeseries_chart.png")
    ts = w.chart_area.ts
    ts.cb_smooth.setChecked(True)
    crop(w.page_stack, "chart_timeseries.png", pad=2)
    ts.cb_smooth.setChecked(False)
    w.tabs.setCurrentIndex(0)
    save_table("Example2_Cagayan_Valley_rx1day_timeseries.csv")

    # Monthly climatology – month picker
    w.output_seg.set_value("climatology")
    select_data(w.temporal_combo, "monthly")
    w.var_picker.set_selected(["climatology"])
    extract()
    w.tabs.setCurrentIndex(1)
    w.chart_area.clim.sub_combo.setCurrentIndex(w.chart_area.clim.sub_combo.findText("AUG"))
    crop(w.page_stack, "chart_monthly.png", pad=2)

    # Missing-data banner and status
    good = w.extractor
    w.extractor = gui.CCKPDataExtractor(_settings_dir / "no_data_here")
    w._update_data_status()
    w.statusBar().clearMessage()
    pump()
    crop([w.data_banner, header], "data_missing.png", pad=4)
    crop(w.statusBar(), "status_not_found.png", pad=0)
    w.extractor = good
    w._update_data_status()

    # The example CSVs must open again without the data
    import pandas as pd
    for f in sorted(EXAMPLES.glob("*.csv")):
        res = gui.result_from_csv(pd.read_csv(f), f.name)
        print(f"  reopen  {f.name}: kind={res.kind}, indicator={res.indicator}, rows={len(res.df)}")
        assert res.kind in ("climatology", "timeseries") and res.indicator == "rx1day"

    print("slot errors:", len(errors))


try:
    main()
finally:
    w.close()
    shutil.rmtree(_settings_dir, ignore_errors=True)
sys.exit(1 if errors else 0)
