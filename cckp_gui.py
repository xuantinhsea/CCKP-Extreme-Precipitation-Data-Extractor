# -*- coding: utf-8 -*-
"""
CCKP Extreme Precipitation Data Extractor  -  PyQt6 GUI (v5)

Extract extreme-precipitation indicators (rx1day, rx5day, rxmonth) from a local
copy of the CCKP extremes dataset for a whole country, one subnational region,
or every subnational region of a country. Results can be filtered, charted and
exported.

Window layout
  * Left sidebar: three numbered steps (Region, Data, Variables) and an
    always-visible "Extract data" button.
  * Right side: every extraction is kept as a result. Each result has a Table
    tab and a Chart tab; the chart redraws as soon as an option changes.

Run:    python cckp_gui.py
Build:  build_exe.bat   (Windows executable, see docs/ for the user manual)

Developed by Nguyen Xuan Tinh (PhD)
Nippon Koei Co.,Ltd. Water Resources & Energy Dept.
〒102-8539: 5-4 Kojimachi, Chiyoda-ku, Tokyo, JAPAN
E-Mail: xuantinhsea@gmail.com
URL: https://www.n-koei.co.jp/consulting/english/
"""

from __future__ import annotations

import html
import re
import sys
import tempfile
import threading
import time
import traceback
from collections import Counter, OrderedDict
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from typing import Callable, Dict, List, Optional, Sequence, Set, Tuple, Union

import numpy as np
import pandas as pd

from PyQt6.QtCore import (
    QAbstractTableModel, QModelIndex, QPointF, QSettings, QSize, Qt, QThread, QTimer, QUrl,
    pyqtSignal,
)
from PyQt6.QtGui import (
    QAction, QColor, QDesktopServices, QFont, QIcon, QKeySequence, QPainter, QPalette, QPen,
    QPixmap, QPolygonF,
)
from PyQt6.QtWidgets import (
    QAbstractItemView, QApplication, QButtonGroup, QCheckBox, QComboBox, QCompleter,
    QDialog, QDialogButtonBox, QFileDialog, QFrame, QGridLayout, QHBoxLayout, QHeaderView,
    QLabel,
    QLineEdit, QMainWindow, QMessageBox, QProgressBar, QPushButton, QScrollArea,
    QSizePolicy, QSpinBox, QSplitter, QStackedWidget, QTableView, QTabWidget,
    QTextBrowser, QTreeWidget, QTreeWidgetItem, QVBoxLayout, QWidget,
)

try:
    import matplotlib
    matplotlib.use("QtAgg")
    from matplotlib.backends.backend_qtagg import FigureCanvasQTAgg as FigureCanvas
    from matplotlib.backends.backend_qtagg import NavigationToolbar2QT as NavigationToolbar
    from matplotlib.figure import Figure
    from matplotlib.lines import Line2D
    import matplotlib.patches as mpatches
    MATPLOTLIB_AVAILABLE = True
except ImportError:
    MATPLOTLIB_AVAILABLE = False
    print("Note: install matplotlib to enable charts:  pip install matplotlib")


FROZEN = getattr(sys, "frozen", False)          # True inside the PyInstaller .exe
# Folder of the script / .exe - where the data normally sits next to the app
APP_DIR = (Path(sys.executable) if FROZEN else Path(__file__)).resolve().parent
# Folder with bundled read-only files (icon, manual); differs from APP_DIR in a one-file exe
RESOURCE_DIR = Path(getattr(sys, "_MEIPASS", APP_DIR))
APP_NAME = "CCKP Extreme Precipitation Data Extractor"
APP_SHORT_NAME = "CCKP Extractor"
APP_VERSION = "5.0"
APP_AUTHOR = "Nguyen Xuan Tinh (PhD)"
APP_ORGANISATION = "Nippon Koei Co.,Ltd."
APP_DEPARTMENT = "Water Resources & Energy Dept."
APP_ADDRESS = "〒102-8539: 5-4 Kojimachi, Chiyoda-ku, Tokyo, JAPAN"
APP_EMAIL = "xuantinhsea@gmail.com"
APP_URL = "https://www.n-koei.co.jp/consulting/english/"
RELATIONS_FILE = "national-subnational-relation.csv"


def resource_path(*parts: str) -> Optional[Path]:
    """First existing bundled/side-by-side file, e.g. resource_path('assets', 'app_icon.ico')."""
    for base in (RESOURCE_DIR, APP_DIR):
        p = base.joinpath(*parts)
        if p.exists():
            return p
    return None


def find_data_dir(saved: Optional[str] = None) -> Path:
    """Folder that contains the 'extremesdata' folder.

    Order: folder saved in the settings, next to the app, the app's parent folder
    (e.g. when the .exe sits in a 'dist' subfolder), the current folder.
    """
    candidates = [Path(saved)] if saved else []
    candidates += [APP_DIR, APP_DIR.parent, Path.cwd()]
    for folder in candidates:
        if (folder / "extremesdata").is_dir():
            return folder
    return APP_DIR


# ============================================================================
# THEME
# ============================================================================

PRIMARY = "#2563eb"
MUTED = "#64748b"
DANGER = "#b91c1c"

APP_STYLE = """
QMainWindow, QWidget#Central { background: #f4f6f9; }
QWidget {
    font-family: 'Segoe UI', 'Helvetica Neue', Arial, sans-serif;
    font-size: 10pt;
    color: #1e293b;
}
QToolTip {
    background: #0f172a; color: #f8fafc; border: none;
    padding: 6px 8px; border-radius: 4px;
}

QMenuBar { background: #ffffff; border-bottom: 1px solid #e2e8f0; padding: 2px 4px; }
QMenuBar::item { padding: 5px 12px; background: transparent; border-radius: 4px; }
QMenuBar::item:selected { background: #eff6ff; color: #1d4ed8; }
QMenu { background: #ffffff; border: 1px solid #e2e8f0; padding: 4px; }
QMenu::item { padding: 6px 28px 6px 14px; border-radius: 4px; }
QMenu::item:selected { background: #2563eb; color: #ffffff; }
QMenu::item:disabled { color: #94a3b8; }
QMenu::separator { height: 1px; background: #e2e8f0; margin: 4px 8px; }

QFrame#Card { background: #ffffff; border: 1px solid #e2e8f0; border-radius: 10px; }
QFrame#Footer { background: #ffffff; border-top: 1px solid #e2e8f0; }
QFrame#ChartControls { background: #f8fafc; border: 1px solid #e2e8f0; border-radius: 8px; }
QFrame#Banner { background: #fef3c7; border: 1px solid #fcd34d; border-radius: 8px; }
QLabel { background: transparent; }
QLabel#CardTitle { font-size: 11pt; font-weight: 600; color: #0f172a; }
QLabel#StepBadge {
    background: #2563eb; color: #ffffff; border-radius: 11px;
    font-size: 9pt; font-weight: 700;
}
QLabel#FieldLabel { color: #475569; font-size: 9pt; font-weight: 600; }
QLabel#Muted { color: #64748b; font-size: 9pt; }
QLabel#WelcomeTitle { font-size: 16pt; font-weight: 600; color: #0f172a; }
QLabel#WelcomeText { font-size: 10pt; color: #334155; }
QLabel#StepNum {
    background: #eff6ff; color: #1d4ed8; border-radius: 13px;
    font-weight: 700; font-size: 10pt;
}

QPushButton {
    background: #ffffff; color: #1e293b; border: 1px solid #cbd5e1;
    border-radius: 6px; padding: 6px 14px;
}
QPushButton:hover { background: #f1f5f9; border-color: #94a3b8; }
QPushButton:pressed { background: #e2e8f0; }
QPushButton:disabled { color: #94a3b8; background: #f8fafc; border-color: #e2e8f0; }
QPushButton#Primary {
    background: #2563eb; color: #ffffff; border: 1px solid #2563eb;
    font-weight: 600; font-size: 11pt; padding: 9px 16px;
}
QPushButton#Primary:hover { background: #1d4ed8; border-color: #1d4ed8; }
QPushButton#Primary:pressed { background: #1e40af; }
QPushButton#Primary:disabled { background: #bfdbfe; border-color: #bfdbfe; color: #eff6ff; }
QPushButton#Link {
    background: transparent; border: none; color: #2563eb;
    padding: 2px 4px; font-size: 9pt;
}
QPushButton#Link:hover { color: #1d4ed8; text-decoration: underline; }
QPushButton#Link:disabled { color: #94a3b8; }
QPushButton#Segment { border-radius: 0px; padding: 6px 8px; color: #334155; }
QPushButton#Segment[seg="first"] { border-top-left-radius: 6px; border-bottom-left-radius: 6px; }
QPushButton#Segment[seg="mid"] { border-left: none; }
QPushButton#Segment[seg="last"] {
    border-top-right-radius: 6px; border-bottom-right-radius: 6px; border-left: none;
}
QPushButton#Segment[seg="only"] { border-radius: 6px; }
QPushButton#Segment:checked {
    background: #2563eb; border-color: #2563eb; color: #ffffff; font-weight: 600;
}
QPushButton#Segment:disabled { color: #cbd5e1; }

QLineEdit, QComboBox, QSpinBox {
    background: #ffffff; border: 1px solid #cbd5e1; border-radius: 6px;
    padding: 5px 8px; min-height: 20px;
    selection-background-color: #bfdbfe; selection-color: #0f172a;
}
QLineEdit:focus, QComboBox:focus, QSpinBox:focus { border-color: #2563eb; }
QLineEdit:disabled, QComboBox:disabled, QSpinBox:disabled { background: #f1f5f9; color: #94a3b8; }
QComboBox QAbstractItemView {
    background: #ffffff; border: 1px solid #cbd5e1;
    selection-background-color: #2563eb; selection-color: #ffffff;
}

QTreeWidget {
    background: #ffffff; border: 1px solid #e2e8f0; border-radius: 6px; padding: 2px;
}
QTreeWidget::item { padding: 3px 2px; }
QTreeWidget::item:hover { background: #f1f5f9; }
QTreeWidget::item:selected { background: #eff6ff; color: #1e293b; }

QTableView {
    background: #ffffff; border: 1px solid #e2e8f0; border-radius: 6px;
    gridline-color: #eef2f7; alternate-background-color: #f8fafc;
    selection-background-color: #dbeafe; selection-color: #0f172a;
}
QHeaderView::section {
    background: #f1f5f9; color: #334155; border: none;
    border-right: 1px solid #e2e8f0; border-bottom: 1px solid #e2e8f0;
    padding: 6px 8px; font-weight: 600; font-size: 9pt;
}
QTableCornerButton::section { background: #f1f5f9; border: none; }

QTabWidget::pane { border: none; }
QTabBar::tab {
    background: transparent; border: none; border-bottom: 2px solid transparent;
    padding: 7px 18px; margin-right: 4px; color: #64748b; font-weight: 600;
}
QTabBar::tab:selected { color: #1d4ed8; border-bottom: 2px solid #2563eb; }
QTabBar::tab:hover:!selected { color: #0f172a; }

QScrollArea { background: transparent; border: none; }
QScrollBar:vertical { background: transparent; width: 10px; margin: 2px; }
QScrollBar::handle:vertical { background: #cbd5e1; border-radius: 3px; min-height: 30px; }
QScrollBar::handle:vertical:hover { background: #94a3b8; }
QScrollBar:horizontal { background: transparent; height: 10px; margin: 2px; }
QScrollBar::handle:horizontal { background: #cbd5e1; border-radius: 3px; min-width: 30px; }
QScrollBar::handle:horizontal:hover { background: #94a3b8; }
QScrollBar::add-line, QScrollBar::sub-line { width: 0px; height: 0px; }
QScrollBar::add-page, QScrollBar::sub-page { background: transparent; }

QProgressBar { background: #e2e8f0; border: none; border-radius: 3px; max-height: 6px; }
QProgressBar::chunk { background: #2563eb; border-radius: 3px; }
QStatusBar { background: #ffffff; border-top: 1px solid #e2e8f0; color: #475569; }
QStatusBar::item { border: none; }
QSplitter::handle { background: transparent; }
QCheckBox { spacing: 6px; }
"""


# ============================================================================
# DATASET VOCABULARY
# ============================================================================

# (folder code, label used in climatology tables, display name)
SCENARIOS: List[Tuple[str, str, str]] = [
    ("historical", "Historical", "Historical"),
    ("ssp119", "SSP119", "SSP1-1.9"),
    ("ssp126", "SSP126", "SSP1-2.6"),
    ("ssp245", "SSP245", "SSP2-4.5"),
    ("ssp370", "SSP370", "SSP3-7.0"),
    ("ssp585", "SSP585", "SSP5-8.5"),
]

# Climatology table label -> display name, and back
_CLIM_SCEN_DISPLAY: Dict[str, str] = {label: disp for _, label, disp in SCENARIOS}
_CLIM_SCEN_DISPLAY_INV: Dict[str, str] = {disp: label for label, disp in _CLIM_SCEN_DISPLAY.items()}

SCENARIO_STYLES: Dict[str, dict] = {
    "Historical": {"color": "#1a1a2e", "band_color": "#9e9e9e", "label": "Historical",
                   "linewidth": 2.2, "band_alpha": 0.30, "zorder": 10},
    "SSP1-1.9": {"color": "#00a9cf", "band_color": "#00a9cf", "label": "SSP1-1.9 (very low)",
                 "linewidth": 1.6, "band_alpha": 0.15, "zorder": 5},
    "SSP1-2.6": {"color": "#2e7d32", "band_color": "#2e7d32", "label": "SSP1-2.6 (low)",
                 "linewidth": 1.6, "band_alpha": 0.15, "zorder": 6},
    "SSP2-4.5": {"color": "#e65100", "band_color": "#e65100", "label": "SSP2-4.5 (intermediate)",
                 "linewidth": 1.6, "band_alpha": 0.15, "zorder": 7},
    "SSP3-7.0": {"color": "#c62828", "band_color": "#c62828", "label": "SSP3-7.0 (high)",
                 "linewidth": 1.6, "band_alpha": 0.15, "zorder": 8},
    "SSP5-8.5": {"color": "#4a148c", "band_color": "#4a148c", "label": "SSP5-8.5 (very high)",
                 "linewidth": 1.6, "band_alpha": 0.15, "zorder": 9},
}

INDICATOR_INFO: Dict[str, Tuple[str, str]] = {
    "rx1day": ("Max 1-day precipitation",
               "Largest 1-day precipitation total of the year (mm)"),
    "rx5day": ("Max 5-day precipitation",
               "Largest consecutive 5-day precipitation total of the year (mm)"),
    "rxmonth": ("Max monthly precipitation",
                "Largest monthly precipitation total of the year (mm)"),
}

# code, combo label, short label, hint
TEMPORAL_OPTIONS: List[Tuple[str, str, str, str]] = [
    ("period", "Period statistics", "period statistics",
     "Return levels, return periods, AEP and change factors per period."),
    ("annual", "Annual", "annual",
     "Annual mean, natural variability and trends per period."),
    ("seasonal", "Seasonal  (DJF · MAM · JJA · SON)", "seasonal",
     "One value per season (DJF, MAM, JJA, SON) per period."),
    ("monthly", "Monthly  (Jan – Dec)", "monthly",
     "One value per calendar month per period."),
]
TIMESERIES_HINT = "One value per year: historical 1995–2014, projections 2015–2100."
TEMPORAL_SHORT = {code: short for code, _, short, _ in TEMPORAL_OPTIONS}
TEMPORAL_HINT = {code: hint for code, _, _, hint in TEMPORAL_OPTIONS}

PERCENTILE_ORDER = ["median", "p10", "p90"]
PERCENTILE_INFO: List[Tuple[str, str, str]] = [
    ("median", "Median", "Median of the climate-model ensemble"),
    ("p10", "10th pct", "10th percentile of the climate-model ensemble (low end)"),
    ("p90", "90th pct", "90th percentile of the climate-model ensemble (high end)"),
]

SUBPERIOD_COLUMN = {"monthly": "Month", "seasonal": "Season"}
SUBPERIOD_ORDER = {
    "monthly": ["JAN", "FEB", "MAR", "APR", "MAY", "JUN",
                "JUL", "AUG", "SEP", "OCT", "NOV", "DEC"],
    "seasonal": ["DJF", "MAM", "JJA", "SON"],
}

CLIM_REQUIRED_COLS = {"Scenario", "Period", "Variable", "Percentile", "Value"}
_YEAR_COL = re.compile(r"(\d{4})_mm")
_PERIOD_RE = re.compile(r"(\d{4})\s*-\s*(\d{4})")


class DataConfig:
    """Kept for compatibility with scripts written against v4."""
    INDICATORS = {code: name for code, (name, _) in INDICATOR_INFO.items()}
    PERCENTILES = list(PERCENTILE_ORDER)
    TEMPORAL = {code: label for code, label, _, _ in TEMPORAL_OPTIONS}
    SCENARIOS = [code for code, _, _ in SCENARIOS]


def indicator_title(code: str) -> str:
    name = INDICATOR_INFO.get(code, (code, ""))[0]
    return f"{name} ({code})" if code in INDICATOR_INFO else code


def _period_bounds(period) -> Tuple[int, int]:
    m = _PERIOD_RE.search(str(period))
    return (int(m.group(1)), int(m.group(2))) if m else (9999, 9999)


def _future_period_key(period) -> Tuple[float, int]:
    a, b = _period_bounds(period)
    return ((a + b) / 2.0, b - a)


def _sanitize(name: str) -> str:
    return re.sub(r'[<>:"/\\|?*]', "_", str(name)).strip()


# ----------------------------------------------------------------------------
# Variable catalogue: friendly names and groups for the variable codes on disk
# ----------------------------------------------------------------------------

@dataclass(frozen=True)
class VariableGroup:
    key: str
    title: str
    short: str          # prefix for the full name; "" = item label stands alone
    description: str = ""


VARIABLE_GROUPS: "OrderedDict[str, VariableGroup]" = OrderedDict(
    (g.key, g) for g in [
        VariableGroup("mean", "Mean & change", "",
                      "Mean of the indicator over each period, and its change "
                      "from the historical mean (anomaly)"),
        VariableGroup("natvar", "Natural variability", "",
                      "Range of natural (internal) climate variability"),
        VariableGroup("trend", "Trend", "",
                      "Trend of the indicator and its confidence / significance"),
        VariableGroup("returnlevel", "Return levels", "Return level",
                      "Precipitation amount reached on average once every N years "
                      "(historical period)"),
        VariableGroup("returnperiod", "Return periods", "Return period",
                      "Average number of years between exceedances of a precipitation "
                      "threshold (historical period)"),
        VariableGroup("aep", "Exceedance probability (AEP)", "AEP",
                      "Annual exceedance probability of a precipitation threshold "
                      "(historical period)"),
        VariableGroup("frp", "Future return periods", "Future return period",
                      "Return period, in a future period, of the historical N-year event"),
        VariableGroup("faep", "Future AEP", "Future AEP",
                      "Exceedance probability, in a future period, of the historical "
                      "N-year event"),
        VariableGroup("changefactor", "AEP change factors", "AEP change factor",
                      "Change factor of the exceedance probability of the historical "
                      "N-year event (above 1 = more frequent)"),
    ]
)
_GROUP_POS = {k: i for i, k in enumerate(VARIABLE_GROUPS)}


@dataclass(frozen=True)
class VariableInfo:
    code: str
    group: str
    label: str
    order: float
    axis: str
    unit: str

    @property
    def full_name(self) -> str:
        short = VARIABLE_GROUPS[self.group].short
        return f"{short} – {self.label[:1].lower()}{self.label[1:]}" if short else self.label

    @property
    def ylabel(self) -> str:
        return f"{self.axis} ({self.unit})" if self.unit else self.axis

    @property
    def sort_key(self) -> Tuple[int, float]:
        return (_GROUP_POS[self.group], self.order)


_FIXED_VARIABLES = {
    # code: (group, label, order, axis, unit)
    "climatology": ("mean", "Mean climatology", 0, "Precipitation", "mm"),
    "anomaly": ("mean", "Anomaly vs. historical", 1, "Change", "mm"),
    "natvar": ("natvar", "Natural variability", 0, "Natural variability", "mm"),
    "natvarlow": ("natvar", "Natural variability – lower bound", 1, "Natural variability", "mm"),
    "natvarhigh": ("natvar", "Natural variability – upper bound", 2, "Natural variability", "mm"),
    "trend": ("trend", "Trend", 0, "Trend", "mm per decade"),
    "trendconfidence": ("trend", "Trend confidence", 1, "Trend confidence", "%"),
    "trendsignificance": ("trend", "Trend significance", 2, "Trend significance", ""),
    "yearofchange": ("trend", "Year of change", 3, "Year of change", ""),
}
_PATTERN_VARIABLES = [
    # regex, group, label template, axis, unit
    (re.compile(r"returnlevel(\d+)yr"), "returnlevel", "{n}-year event", "Return level", "mm"),
    (re.compile(r"returnperiod(\d+)mm"), "returnperiod", "{n} mm threshold", "Return period", "years"),
    (re.compile(r"aep(\d+)mm"), "aep", "{n} mm threshold", "Exceedance probability",
     "occurrences per year"),
    (re.compile(r"frp(\d+)yr"), "frp", "Historical {n}-year event", "Return period", "years"),
    (re.compile(r"faep(\d+)yr"), "faep", "Historical {n}-year event", "Exceedance probability",
     "occurrences per year"),
    (re.compile(r"changefactorfaep(\d+)yr"), "changefactor", "Historical {n}-year event",
     "Change factor", ""),
]


@lru_cache(maxsize=None)
def describe_variable(code: str) -> Optional[VariableInfo]:
    """Friendly description of a variable code, or None for internal helper files."""
    if code in _FIXED_VARIABLES:
        group, label, order, axis, unit = _FIXED_VARIABLES[code]
        return VariableInfo(code, group, label, order, axis, unit)
    for rx, group, template, axis, unit in _PATTERN_VARIABLES:
        m = rx.fullmatch(code)
        if m:
            n = int(m.group(1))
            return VariableInfo(code, group, template.format(n=n), n, axis, unit)
    return None


def variable_name(code: str) -> str:
    info = describe_variable(str(code))
    return info.full_name if info else str(code)


def variable_sort_key(code: str) -> Tuple[int, float, str]:
    info = describe_variable(str(code))
    return (*info.sort_key, code) if info else (99, 0.0, str(code))


# ============================================================================
# DATA EXTRACTOR
# ============================================================================

def _as_code_list(codes: Union[str, Sequence]) -> List[str]:
    if isinstance(codes, str):
        return [codes.strip()]
    return [str(c).strip() for c in codes]


class CCKPDataExtractor:
    """Reads values from the local CCKP extremes folder tree.

    Layout:
      extremesdata/all-regridded-bct-{scenario}-{datatype}/{indicator}/{percentile}/
          {temporal}/{variable}-{indicator}-{temporal}-mean/{period}/*_{country|subnational}.csv

    Every CSV has a POLYID column (ISO3 code, or subnational code) plus value
    columns: "Ann_mm" for annual/period data, "JAN_mm".."DEC_mm" for monthly,
    "DJF_mm".."SON_mm" for seasonal, and "1995_mm".. for time series.

    All regions of a request are taken from each file in one pass, and files are
    read in parallel and cached, so a batch over many regions costs about as
    much as a single region.
    """

    CACHE_LIMIT = 600          # parsed CSV files kept in memory
    MAX_READ_THREADS = 8

    def __init__(self, base_path: Path):
        self.base_path = Path(base_path)
        self.extremes_dir = self.base_path / "extremesdata"
        self.relations_file = self.base_path / RELATIONS_FILE
        if not self.relations_file.is_file():       # fall back to the copy bundled with the app
            bundled = resource_path(RELATIONS_FILE)
            if bundled is not None:
                self.relations_file = bundled
        self._relations_df: Optional[pd.DataFrame] = None
        self._country_names: Dict[str, str] = {}
        self._state_names: Dict[str, str] = {}
        self._state_country: Dict[str, str] = {}
        self._dir_cache: Dict[Path, List[Path]] = {}
        self._csv_path_cache: Dict[Tuple[Path, str], Optional[Path]] = {}
        self._csv_cache: "OrderedDict[str, pd.DataFrame]" = OrderedDict()
        self._lock = threading.Lock()
        self.read_errors: List[str] = []

    # ---- regions -----------------------------------------------------------

    @property
    def relations_df(self) -> pd.DataFrame:
        if self._relations_df is None:
            df = pd.read_csv(self.relations_file,
                             dtype={"State Code": str, "Country ISO3": str})
            df["State Code"] = df["State Code"].str.strip()
            self._country_names = dict(zip(df["Country ISO3"], df["Country Name"]))
            self._state_names = dict(zip(df["State Code"], df["State"]))
            self._state_country = dict(zip(df["State Code"], df["Country Name"]))
            self._relations_df = df
        return self._relations_df

    def get_countries(self) -> List[Tuple[str, str]]:
        df = self.relations_df[["Country ISO3", "Country Name"]]
        df = df.drop_duplicates("Country ISO3").sort_values("Country Name")
        return list(df.itertuples(index=False, name=None))

    def get_subnational_regions(self, country_iso3: str) -> List[Tuple[str, str]]:
        df = self.relations_df
        df = df.loc[df["Country ISO3"] == country_iso3, ["State Code", "State"]]
        df = df.drop_duplicates("State Code").sort_values("State")
        return list(df.itertuples(index=False, name=None))

    def get_country_name(self, country_iso3: str) -> str:
        self.relations_df
        return self._country_names.get(country_iso3, country_iso3)

    def get_region_name(self, region_code: str, is_country: bool) -> str:
        self.relations_df
        names = self._country_names if is_country else self._state_names
        return names.get(str(region_code), str(region_code))

    def get_country_for_subnational(self, state_code: str) -> str:
        self.relations_df
        return self._state_country.get(str(state_code), "")

    def _name_maps(self, regions: List[str], is_country: bool) -> Tuple[Dict, Dict]:
        self.relations_df
        if is_country:
            names = {c: self._country_names.get(c, c) for c in regions}
            return names, names
        return ({c: self._state_names.get(c, c) for c in regions},
                {c: self._state_country.get(c, "") for c in regions})

    # ---- folder helpers ------------------------------------------------------

    def _folder(self, scenario: str, data_type: str) -> Path:
        return self.extremes_dir / f"all-regridded-bct-{scenario}-{data_type}"

    def _subdirs(self, path: Path) -> List[Path]:
        cached = self._dir_cache.get(path)
        if cached is None:
            try:
                cached = sorted((p for p in path.iterdir() if p.is_dir()), key=lambda p: p.name)
            except OSError:
                cached = []
            self._dir_cache[path] = cached
        return cached

    def _variable_dir(self, scenario: str, data_type: str, indicator: str,
                      percentile: str, temporal: str, variable: str) -> Optional[Path]:
        base = self._folder(scenario, data_type) / indicator / percentile / temporal
        prefix = f"{variable}-{indicator}-"
        for d in self._subdirs(base):
            if d.name.startswith(prefix):
                return d
        return None

    def _level_csv(self, period_dir: Path, level: str) -> Optional[Path]:
        key = (period_dir, level)
        if key not in self._csv_path_cache:
            found = None
            for f in sorted(period_dir.glob(f"*_{level}.csv")):
                if "_smooth" not in f.name:
                    found = f
                    break
            self._csv_path_cache[key] = found
        return self._csv_path_cache[key]

    def _find_csv_file(self, scenario: str, data_type: str, indicator: str, percentile: str,
                       temporal: str, variable: str, period: str,
                       is_country: bool) -> Optional[Path]:
        vdir = self._variable_dir(scenario, data_type, indicator, percentile, temporal, variable)
        if vdir is None or not (vdir / period).is_dir():
            return None
        return self._level_csv(vdir / period, "country" if is_country else "subnational")

    def _read_csv_cached(self, path: Path) -> pd.DataFrame:
        key = str(path)
        with self._lock:
            df = self._csv_cache.get(key)
            if df is not None:
                self._csv_cache.move_to_end(key)
                return df
        df = pd.read_csv(path, dtype={"POLYID": str})
        df = df.drop(columns=["COUNTRYID"], errors="ignore")
        df["POLYID"] = df["POLYID"].str.strip()
        df = df.set_index("POLYID")
        df = df[~df.index.duplicated(keep="first")]
        with self._lock:
            self._csv_cache[key] = df
            while len(self._csv_cache) > self.CACHE_LIMIT:
                self._csv_cache.popitem(last=False)
        return df

    def _read_all(self, paths: List[Path],
                  progress: Optional[Callable[[int, int], None]],
                  cancelled: Optional[Callable[[], bool]]) -> Optional[List[Optional[pd.DataFrame]]]:
        """Read many CSVs in parallel. Returns None if cancelled."""
        progress = progress or (lambda done, total: None)
        cancelled = cancelled or (lambda: False)
        self.read_errors = []
        total = len(paths)
        results: List[Optional[pd.DataFrame]] = [None] * total
        if not total:
            return results
        pool = ThreadPoolExecutor(max_workers=max(1, min(self.MAX_READ_THREADS, total)))
        try:
            futures = {pool.submit(self._read_csv_cached, p): i for i, p in enumerate(paths)}
            for done, fut in enumerate(as_completed(futures), 1):
                if cancelled():
                    return None
                i = futures[fut]
                try:
                    results[i] = fut.result()
                except Exception as exc:  # unreadable file: skip it, report later
                    self.read_errors.append(f"{paths[i].name}: {exc}")
                progress(done, total)
        finally:
            pool.shutdown(wait=True, cancel_futures=True)
        return results

    # ---- catalogue -----------------------------------------------------------

    def discover_variables(self, indicator: str, temporal: str) -> Dict[str, Set[str]]:
        """Variable codes on disk for a climatology indicator/temporal.

        Returns {code: {"hist", "ssp"}} telling which scenario families have it.
        """
        found: Dict[str, Set[str]] = {}
        marker = f"-{indicator}-"
        for scen, _, _ in SCENARIOS:
            base = self._folder(scen, "climatology") / indicator / "median" / temporal
            for d in self._subdirs(base):
                if marker in d.name:
                    code = d.name.split(marker, 1)[0]
                    found.setdefault(code, set()).add("hist" if scen == "historical" else "ssp")
        return found

    def get_available_variables(self, scenario: str, data_type: str, indicator: str,
                                temporal: str) -> List[str]:
        base = self._folder(scenario, data_type) / indicator / "median" / temporal
        marker = f"-{indicator}"
        return sorted({d.name.split(marker, 1)[0] for d in self._subdirs(base)})

    # ---- extraction ------------------------------------------------------------

    def extract_climatology(self, region_codes: Union[str, Sequence[str]], is_country: bool,
                            indicator: str, variables: List[str], percentiles: List[str],
                            temporal: str = "period",
                            progress: Optional[Callable[[int, int], None]] = None,
                            cancelled: Optional[Callable[[], bool]] = None) -> pd.DataFrame:
        """Long table: one row per region / scenario / period / [month|season] /
        variable / percentile. Every period found on disk is included."""
        regions = _as_code_list(region_codes)
        level = "country" if is_country else "subnational"

        jobs: List[Tuple[str, str, str, str, Path]] = []
        for scen, scen_label, _ in SCENARIOS:
            for var in variables:
                for pct in percentiles:
                    vdir = self._variable_dir(scen, "climatology", indicator, pct, temporal, var)
                    if vdir is None:
                        continue
                    for pdir in self._subdirs(vdir):
                        csv = self._level_csv(pdir, level)
                        if csv is not None:
                            jobs.append((scen_label, var, pct, pdir.name, csv))

        frames = self._read_all([j[-1] for j in jobs], progress, cancelled)
        if frames is None:
            return pd.DataFrame()

        wanted = pd.Index(regions)
        parts: Dict[str, list] = {k: [] for k in ("code", "scen", "period", "sub", "var", "pct", "val")}
        for (scen_label, var, pct, period, _), df in zip(jobs, frames):
            if df is None:
                continue
            present = df.index.intersection(wanted)
            if present.empty:
                continue
            block = df.loc[present]
            codes = present.to_numpy(dtype=object)
            for col in block.columns:
                vals = pd.to_numeric(block[col], errors="coerce").to_numpy(dtype=float)
                n = len(vals)
                parts["code"].append(codes)
                parts["val"].append(vals)
                for key, value in (("scen", scen_label), ("period", period),
                                   ("sub", str(col).split("_", 1)[0]), ("var", var), ("pct", pct)):
                    parts[key].append(np.full(n, value, dtype=object))
        if not parts["val"]:
            return pd.DataFrame()

        out = pd.DataFrame({
            "Region Code": np.concatenate(parts["code"]),
            "Scenario": np.concatenate(parts["scen"]),
            "Period": np.concatenate(parts["period"]),
            "_sub": np.concatenate(parts["sub"]),
            "Variable": np.concatenate(parts["var"]),
            "Percentile": np.concatenate(parts["pct"]),
            "Value": np.concatenate(parts["val"]),
        })
        out = out[out["Value"].notna()]
        if out.empty:
            return pd.DataFrame()

        region_names, country_names = self._name_maps(regions, is_country)
        out.insert(1, "Region Name", out["Region Code"].map(region_names))
        out.insert(2, "Country Name", out["Region Code"].map(country_names))

        # Readable order: region, scenario, variable, period, month/season, percentile
        periods = sorted(out["Period"].unique(), key=_period_bounds)
        rank = {
            "r": {c: i for i, c in enumerate(regions)},
            "s": {label: i for i, (_, label, _) in enumerate(SCENARIOS)},
            "v": {v: i for i, v in enumerate(variables)},
            "p": {p: i for i, p in enumerate(periods)},
            "m": {s: i for i, s in enumerate(SUBPERIOD_ORDER.get(temporal, []))},
            "q": {p: i for i, p in enumerate(PERCENTILE_ORDER)},
        }
        keys = pd.DataFrame({
            "r": out["Region Code"].map(rank["r"]),
            "s": out["Scenario"].map(rank["s"]),
            "v": out["Variable"].map(rank["v"]),
            "p": out["Period"].map(rank["p"]),
            "m": out["_sub"].map(rank["m"]).fillna(99),
            "q": out["Percentile"].map(rank["q"]).fillna(9),
        }, index=out.index)
        out = out.loc[keys.sort_values(list(keys.columns), kind="stable").index]

        sub_col = SUBPERIOD_COLUMN.get(temporal)
        if sub_col:
            out = out.rename(columns={"_sub": sub_col})
        else:
            out = out.drop(columns="_sub")
        return out.reset_index(drop=True)

    def extract_timeseries(self, region_codes: Union[str, Sequence[str]], is_country: bool,
                           indicator: str, percentiles: List[str],
                           progress: Optional[Callable[[int, int], None]] = None,
                           cancelled: Optional[Callable[[], bool]] = None) -> pd.DataFrame:
        """Wide table: one row per region and year, one column per scenario
        (plus "<scenario>_p10" / "<scenario>_p90" columns)."""
        regions = _as_code_list(region_codes)
        level = "country" if is_country else "subnational"

        jobs: List[Tuple[str, Path]] = []
        for scen, _, display in SCENARIOS:
            for pct in percentiles:
                key = display if pct == "median" else f"{display}_{pct}"
                vdir = self._variable_dir(scen, "timeseries", indicator, pct, "annual", "timeseries")
                if vdir is None:
                    continue
                for pdir in self._subdirs(vdir):
                    csv = self._level_csv(pdir, level)
                    if csv is not None:
                        jobs.append((key, csv))

        frames = self._read_all([j[-1] for j in jobs], progress, cancelled)
        if frames is None:
            return pd.DataFrame()

        wanted = pd.Index(regions)
        parts = []
        for (key, _), df in zip(jobs, frames):
            if df is None:
                continue
            present = df.index.intersection(wanted)
            if present.empty:
                continue
            year_cols = [(c, int(m.group(1))) for c in df.columns
                         if (m := _YEAR_COL.fullmatch(str(c)))]
            if not year_cols:
                continue
            block = df.loc[present, [c for c, _ in year_cols]].apply(pd.to_numeric, errors="coerce")
            vals = block.to_numpy(dtype=float)
            n_regions, n_years = vals.shape
            parts.append(pd.DataFrame({
                "Region Code": np.repeat(present.to_numpy(dtype=object), n_years),
                "Year": np.tile(np.array([y for _, y in year_cols]), n_regions),
                "key": key,
                "Value": vals.ravel(),
            }))
        if not parts:
            return pd.DataFrame()

        long = pd.concat(parts, ignore_index=True).dropna(subset=["Value"])
        if long.empty:
            return pd.DataFrame()
        key_order = list(dict.fromkeys(k for k, _ in jobs))
        wide = long.pivot_table(index=["Region Code", "Year"], columns="key",
                                values="Value", aggfunc="first")
        wide = wide.reindex(columns=[k for k in key_order if k in wide.columns]).reset_index()
        wide.columns.name = None
        order = {c: i for i, c in enumerate(regions)}
        wide = (wide.assign(_r=wide["Region Code"].map(order))
                    .sort_values(["_r", "Year"], kind="stable")
                    .drop(columns="_r"))
        wide["Year"] = wide["Year"].astype(int)

        region_names, country_names = self._name_maps(regions, is_country)
        wide.insert(1, "Region Name", wide["Region Code"].map(region_names))
        wide.insert(2, "Country Name", wide["Region Code"].map(country_names))
        return wide.reset_index(drop=True)


# ============================================================================
# RESULTS
# ============================================================================

@dataclass
class ResultSet:
    """One extracted (or loaded) table plus what it describes."""
    df: pd.DataFrame
    kind: str                   # "climatology" | "timeseries" | "table"
    indicator: str = ""
    temporal: str = ""
    level: str = ""             # "country" | "subnational" | "batch" | ""
    region_name: str = ""
    country_name: str = ""
    source: str = ""            # file name when loaded from a CSV

    def kind_label(self) -> str:
        if self.kind == "climatology":
            short = TEMPORAL_SHORT.get(self.temporal, "")
            return f"Climatology, {short}" if short else "Climatology"
        return "Time series" if self.kind == "timeseries" else "Table"

    def place(self) -> str:
        if self.level == "batch":
            n = self.df["Region Code"].nunique() if "Region Code" in self.df.columns else 0
            return f"All {n} regions of {self.country_name}" if self.country_name else f"{n} regions"
        if self.level == "country":
            return self.country_name or self.region_name
        if self.region_name and self.country_name and self.region_name != self.country_name:
            return f"{self.region_name}, {self.country_name}"
        return self.region_name or self.country_name

    def title(self) -> str:
        text = " · ".join(p for p in (self.place(), self.indicator, self.kind_label()) if p)
        return f"{text}   [{self.source}]" if self.source else text

    def file_stem(self) -> str:
        """Default export name (same pattern as v4 for period data)."""
        if self.source:
            return Path(self.source).stem
        kind = "timeseries" if self.kind == "timeseries" else "climatology"
        t = (f"_{self.temporal}" if self.kind == "climatology"
             and self.temporal not in ("", "period") else "")
        if self.level == "country":
            return _sanitize(f"{kind}_{self.country_name}_{self.indicator}{t}_country")
        if self.level == "batch":
            return _sanitize(f"{kind}_All_Subnational_{self.country_name}_{self.indicator}{t}_subnational")
        return _sanitize(f"{kind}_{self.region_name}_{self.country_name}_{self.indicator}{t}_subnational")


def result_from_csv(df: pd.DataFrame, file_name: str) -> ResultSet:
    """Recognise a CSV exported by this app (either layout) or by v4."""
    df = df.copy()
    if "Region Code" in df.columns:
        df["Region Code"] = df["Region Code"].astype(str)
    cols = set(df.columns)
    kind = "table"
    if "Year" in cols:
        kind = "timeseries"
    elif CLIM_REQUIRED_COLS <= cols:
        kind = "climatology"
    elif {"Scenario", "Period", "Variable"} <= cols and cols & set(PERCENTILE_ORDER):
        pct_cols = [p for p in PERCENTILE_ORDER if p in cols]
        ids = [c for c in df.columns if c not in pct_cols]
        df = (df.melt(id_vars=ids, value_vars=pct_cols, var_name="Percentile", value_name="Value")
                .dropna(subset=["Value"]))
        kind = "climatology"
    m = re.search(r"rx1day|rx5day|rxmonth", file_name)
    temporal = "monthly" if "Month" in cols else "seasonal" if "Season" in cols else ""
    region = str(df["Region Name"].iloc[0]) if "Region Name" in cols and len(df) else ""
    country = str(df["Country Name"].iloc[0]) if "Country Name" in cols and len(df) else ""
    multi = "Region Code" in cols and df["Region Code"].nunique() > 1
    return ResultSet(df=df, kind=kind, indicator=m.group(0) if m else "", temporal=temporal,
                     level="batch" if multi else "", region_name=region,
                     country_name=country, source=file_name)


def climatology_wide(df: pd.DataFrame) -> pd.DataFrame:
    """Long climatology table -> one row per value with median/p10/p90 side by side."""
    idx = [c for c in df.columns if c not in ("Percentile", "Value")]
    wide = df.pivot_table(index=idx, columns="Percentile", values="Value",
                          aggfunc="first", sort=False)
    ordered = [p for p in PERCENTILE_ORDER if p in wide.columns]
    ordered += [c for c in wide.columns if c not in ordered]
    wide = wide[ordered].reset_index()
    wide.columns.name = None
    return wide


# ============================================================================
# TABLE MODEL (fast DataFrame view with filtering and sorting in pandas)
# ============================================================================

def _format_cell(value) -> str:
    if value is None:
        return ""
    if isinstance(value, (float, np.floating)):
        if np.isnan(value):
            return ""
        if value != 0 and abs(value) < 0.01:
            return f"{value:.3g}"
        return f"{value:.2f}"
    if isinstance(value, (int, np.integer)):
        return str(int(value))
    text = str(value)
    return "" if text in ("nan", "<NA>") else text


class DataFrameModel(QAbstractTableModel):
    _RIGHT = Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter
    _LEFT = Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter

    def __init__(self, parent=None):
        super().__init__(parent)
        self._base = pd.DataFrame()
        self._view = self._base
        self._search: Optional[pd.Series] = None
        self._arrays: List[np.ndarray] = []
        self._numeric: List[bool] = []
        self._filter = ""
        self._sort: Tuple[int, bool] = (-1, True)

    def set_frame(self, df: pd.DataFrame) -> None:
        self.beginResetModel()
        self._base = df.reset_index(drop=True)
        text_cols = [c for c in self._base.columns
                     if not pd.api.types.is_numeric_dtype(self._base[c])]
        self._search = None
        if text_cols:
            blob = self._base[text_cols[0]].astype(str)
            for c in text_cols[1:]:
                blob = blob + " " + self._base[c].astype(str)
            self._search = blob.str.lower()
        self._sort = (-1, True)
        self._apply()
        self.endResetModel()

    def set_filter(self, text: str) -> None:
        self.beginResetModel()
        self._filter = text.strip().lower()
        self._apply()
        self.endResetModel()

    def _apply(self) -> None:
        view = self._base
        if self._filter and self._search is not None:
            mask = np.ones(len(view), dtype=bool)
            for term in self._filter.split():
                mask &= self._search.str.contains(term, regex=False).to_numpy()
            view = view[mask]
        col, ascending = self._sort
        if 0 <= col < len(view.columns):
            view = view.sort_values(view.columns[col], ascending=ascending,
                                    kind="stable", na_position="last")
        self._view = view
        self._arrays = [view[c].to_numpy() for c in view.columns]
        self._numeric = [pd.api.types.is_numeric_dtype(view[c]) for c in view.columns]

    def frame(self) -> pd.DataFrame:
        return self._view

    def total_rows(self) -> int:
        return len(self._base)

    def is_filtered(self) -> bool:
        return bool(self._filter)

    def rowCount(self, parent: QModelIndex = QModelIndex()) -> int:
        return 0 if parent.isValid() else len(self._view)

    def columnCount(self, parent: QModelIndex = QModelIndex()) -> int:
        return 0 if parent.isValid() else len(self._view.columns)

    def data(self, index: QModelIndex, role: int = Qt.ItemDataRole.DisplayRole):
        if not index.isValid():
            return None
        if role == Qt.ItemDataRole.DisplayRole:
            return _format_cell(self._arrays[index.column()][index.row()])
        if role == Qt.ItemDataRole.TextAlignmentRole:
            return self._RIGHT if self._numeric[index.column()] else self._LEFT
        return None

    def headerData(self, section: int, orientation: Qt.Orientation,
                   role: int = Qt.ItemDataRole.DisplayRole):
        if role != Qt.ItemDataRole.DisplayRole:
            return None
        if orientation == Qt.Orientation.Horizontal:
            return str(self._view.columns[section])
        return str(section + 1)

    def sort(self, column: int, order: Qt.SortOrder = Qt.SortOrder.AscendingOrder) -> None:
        self.layoutAboutToBeChanged.emit()
        self._sort = (column, order == Qt.SortOrder.AscendingOrder)
        self._apply()
        self.layoutChanged.emit()


# ============================================================================
# BACKGROUND EXTRACTION
# ============================================================================

class ExtractionWorker(QThread):
    progress = pyqtSignal(int, int)      # files read, files total
    result_ready = pyqtSignal(object)    # DataFrame, or None when cancelled
    failed = pyqtSignal(str)

    def __init__(self, extractor: CCKPDataExtractor, request: dict):
        super().__init__()
        self.extractor = extractor
        self.request = request
        self._cancelled = False

    def cancel(self) -> None:
        self._cancelled = True

    def run(self) -> None:
        r = self.request
        report = lambda done, total: self.progress.emit(done, total)  # noqa: E731
        stop = lambda: self._cancelled  # noqa: E731
        try:
            if r["kind"] == "climatology":
                df = self.extractor.extract_climatology(
                    r["regions"], r["is_country"], r["indicator"], r["variables"],
                    r["percentiles"], r["temporal"], progress=report, cancelled=stop)
            else:
                df = self.extractor.extract_timeseries(
                    r["regions"], r["is_country"], r["indicator"], r["percentiles"],
                    progress=report, cancelled=stop)
            self.result_ready.emit(None if self._cancelled else df)
        except Exception as exc:
            self.failed.emit(f"{type(exc).__name__}: {exc}")


# ============================================================================
# SMALL WIDGETS
# ============================================================================

def field_label(text: str) -> QLabel:
    lbl = QLabel(text)
    lbl.setObjectName("FieldLabel")
    return lbl


def muted_label(text: str = "") -> QLabel:
    lbl = QLabel(text)
    lbl.setObjectName("Muted")
    lbl.setWordWrap(True)
    return lbl


def make_chip(text: str, color: str, tooltip: str = "") -> QPushButton:
    chip = QPushButton(text)
    chip.setCheckable(True)
    chip.setChecked(True)
    chip.setCursor(Qt.CursorShape.PointingHandCursor)
    chip.setToolTip(tooltip)
    chip.setStyleSheet(
        f"QPushButton {{ border: 1px solid {color}; color: {color}; background: #ffffff;"
        f" border-radius: 12px; padding: 3px 12px; font-weight: 600; font-size: 9pt; }}"
        f"QPushButton:hover {{ background: #f8fafc; }}"
        f"QPushButton:checked {{ background: {color}; color: #ffffff; }}"
        f"QPushButton:disabled {{ border-color: #e2e8f0; color: #cbd5e1; background: #f8fafc; }}"
    )
    return chip


class Card(QFrame):
    """White rounded panel with an optional numbered header."""

    def __init__(self, title: str = "", step: Optional[int] = None, parent=None):
        super().__init__(parent)
        self.setObjectName("Card")
        self.body = QVBoxLayout(self)
        self.body.setContentsMargins(14, 12, 14, 14)
        self.body.setSpacing(6)
        if title:
            head = QHBoxLayout()
            head.setSpacing(8)
            if step is not None:
                badge = QLabel(str(step))
                badge.setObjectName("StepBadge")
                badge.setFixedSize(22, 22)
                badge.setAlignment(Qt.AlignmentFlag.AlignCenter)
                head.addWidget(badge)
            lbl = QLabel(title)
            lbl.setObjectName("CardTitle")
            head.addWidget(lbl)
            head.addStretch(1)
            self.header = head
            self.body.addLayout(head)
            self.body.addSpacing(2)


class SegmentedControl(QWidget):
    """Row of mutually exclusive toggle buttons."""
    changed = pyqtSignal(str)

    def __init__(self, options: Sequence[Tuple[str, str]], parent=None):
        super().__init__(parent)
        lay = QHBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(0)
        self._group = QButtonGroup(self)
        self._group.setExclusive(True)
        self._buttons: Dict[str, QPushButton] = {}
        n = len(options)
        for i, (key, label) in enumerate(options):
            btn = QPushButton(label)
            btn.setObjectName("Segment")
            btn.setCheckable(True)
            btn.setCursor(Qt.CursorShape.PointingHandCursor)
            btn.setProperty("seg", "only" if n == 1 else "first" if i == 0
                            else "last" if i == n - 1 else "mid")
            btn.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
            btn.toggled.connect(lambda on, k=key: on and self.changed.emit(k))
            self._group.addButton(btn)
            lay.addWidget(btn)
            self._buttons[key] = btn
        if options:
            self._buttons[options[0][0]].setChecked(True)

    def value(self) -> str:
        for key, btn in self._buttons.items():
            if btn.isChecked():
                return key
        return ""

    def set_value(self, key: str) -> None:
        btn = self._buttons.get(key)
        if btn is not None and btn.isEnabled():
            btn.setChecked(True)

    def set_option_enabled(self, key: str, enabled: bool) -> None:
        self._buttons[key].setEnabled(enabled)

    def set_tooltip(self, key: str, text: str) -> None:
        self._buttons[key].setToolTip(text)


class SearchableComboBox(QComboBox):
    """Combo box you can type into; matches anywhere in the item text."""

    def __init__(self, placeholder: str = "", parent=None):
        super().__init__(parent)
        self.setEditable(True)
        self.setInsertPolicy(QComboBox.InsertPolicy.NoInsert)
        self.setMaxVisibleItems(18)
        self.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        self.setMinimumContentsLength(12)
        completer = self.completer()
        completer.setFilterMode(Qt.MatchFlag.MatchContains)
        completer.setCaseSensitivity(Qt.CaseSensitivity.CaseInsensitive)
        completer.setCompletionMode(QCompleter.CompletionMode.PopupCompletion)
        completer.setMaxVisibleItems(15)
        self.lineEdit().setPlaceholderText(placeholder)
        self.lineEdit().editingFinished.connect(lambda: QTimer.singleShot(0, self._restore_text))

    def _restore_text(self) -> None:
        """Typed text that matches nothing snaps back to the current item."""
        current = self.itemText(self.currentIndex()) if self.currentIndex() >= 0 else ""
        if self.lineEdit().text() != current:
            self.lineEdit().setText(current)

    def focusInEvent(self, event) -> None:
        super().focusInEvent(event)
        QTimer.singleShot(0, self.lineEdit().selectAll)


class VariablePicker(QWidget):
    """Grouped, checkable, filterable list of climatology variables."""
    selectionChanged = pyqtSignal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self._items: Dict[str, QTreeWidgetItem] = {}
        self._groups: Dict[str, QTreeWidgetItem] = {}
        self._wanted: Set[str] = {"climatology"}
        self._updating = False
        self._pressed: Optional[Tuple[QTreeWidgetItem, Qt.CheckState]] = None
        self._notify = QTimer(self)
        self._notify.setSingleShot(True)
        self._notify.setInterval(0)
        self._notify.timeout.connect(self._after_change)

        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(6)

        self.search = QLineEdit()
        self.search.setPlaceholderText("Filter, e.g. “100-year” or “AEP”")
        self.search.setClearButtonEnabled(True)
        self.search.textChanged.connect(self._apply_filter)
        lay.addWidget(self.search)

        self.tree = QTreeWidget()
        self.tree.setHeaderHidden(True)
        self.tree.setColumnCount(2)
        self.tree.setIndentation(16)
        self.tree.setUniformRowHeights(True)
        self.tree.setSelectionMode(QAbstractItemView.SelectionMode.NoSelection)
        self.tree.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        head = self.tree.header()
        head.setStretchLastSection(False)
        head.setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        head.setSectionResizeMode(1, QHeaderView.ResizeMode.ResizeToContents)
        self.tree.itemChanged.connect(self._on_item_changed)
        self.tree.itemPressed.connect(self._on_pressed)
        self.tree.itemClicked.connect(self._on_clicked)
        lay.addWidget(self.tree, 1)

        foot = QHBoxLayout()
        foot.setSpacing(4)
        self.count_label = muted_label()
        self.count_label.setWordWrap(False)
        foot.addWidget(self.count_label)
        foot.addStretch(1)
        btn_shown = QPushButton("Select shown")
        btn_shown.setObjectName("Link")
        btn_shown.setCursor(Qt.CursorShape.PointingHandCursor)
        btn_shown.setToolTip("Tick every variable currently visible in the list "
                             "(combine with the filter box)")
        btn_shown.clicked.connect(self.select_shown)
        btn_clear = QPushButton("Clear")
        btn_clear.setObjectName("Link")
        btn_clear.setCursor(Qt.CursorShape.PointingHandCursor)
        btn_clear.clicked.connect(self.clear)
        foot.addWidget(btn_shown)
        foot.addWidget(btn_clear)
        lay.addLayout(foot)

    # ---- content --------------------------------------------------------------

    def set_available(self, available: Dict[str, Set[str]]) -> None:
        if self._items:
            self._wanted = set(self.selected()) | (self._wanted - set(self._items))
        infos = sorted((i for i in map(describe_variable, available) if i is not None),
                       key=lambda i: i.sort_key)
        self._updating = True
        self.tree.clear()
        self._items.clear()
        self._groups.clear()
        bold = QFont()
        bold.setBold(True)
        for info in infos:
            grp = self._groups.get(info.group)
            if grp is None:
                grp = QTreeWidgetItem([VARIABLE_GROUPS[info.group].title, ""])
                grp.setFlags(Qt.ItemFlag.ItemIsEnabled | Qt.ItemFlag.ItemIsUserCheckable
                             | Qt.ItemFlag.ItemIsAutoTristate)
                grp.setFont(0, bold)
                grp.setToolTip(0, VARIABLE_GROUPS[info.group].description)
                grp.setTextAlignment(1, Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
                self.tree.addTopLevelItem(grp)
                self._groups[info.group] = grp
            scope = available.get(info.code, set())
            tag = ("Hist + SSP" if scope == {"hist", "ssp"}
                   else "Hist" if scope == {"hist"} else "SSP")
            where = {"Hist": "historical period only", "SSP": "future scenarios only",
                     "Hist + SSP": "historical period and future scenarios"}[tag]
            item = QTreeWidgetItem(grp, [info.label, tag])
            item.setFlags(Qt.ItemFlag.ItemIsEnabled | Qt.ItemFlag.ItemIsUserCheckable
                          | Qt.ItemFlag.ItemNeverHasChildren)
            item.setData(0, Qt.ItemDataRole.UserRole, info.code)
            item.setCheckState(0, Qt.CheckState.Checked if info.code in self._wanted
                               else Qt.CheckState.Unchecked)
            item.setForeground(1, QColor("#94a3b8"))
            item.setTextAlignment(1, Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
            tip = f"{info.full_name}\nCode: {info.code}\nAvailable for the {where}."
            item.setToolTip(0, tip)
            item.setToolTip(1, tip)
            self._items[info.code] = item
        for grp in self._groups.values():
            grp.setExpanded(any(grp.child(i).checkState(0) == Qt.CheckState.Checked
                                for i in range(grp.childCount())))
        if self._groups and not any(g.isExpanded() for g in self._groups.values()):
            next(iter(self._groups.values())).setExpanded(True)
        self._updating = False
        self._apply_filter(self.search.text())
        self._after_change()

    def selected(self) -> List[str]:
        return [code for code, item in self._items.items()
                if item.checkState(0) == Qt.CheckState.Checked]

    def set_selected(self, codes: Sequence[str]) -> None:
        self._wanted = set(codes)
        self._updating = True
        for code, item in self._items.items():
            item.setCheckState(0, Qt.CheckState.Checked if code in self._wanted
                               else Qt.CheckState.Unchecked)
        for grp in self._groups.values():
            if grp.checkState(0) != Qt.CheckState.Unchecked:
                grp.setExpanded(True)
        self._updating = False
        self._after_change()

    def select_shown(self) -> None:
        self._set_all(Qt.CheckState.Checked, only_visible=True)

    def clear(self) -> None:
        self._set_all(Qt.CheckState.Unchecked, only_visible=False)

    def _set_all(self, state: Qt.CheckState, only_visible: bool) -> None:
        self._updating = True
        for item in self._items.values():
            if not only_visible or not (item.isHidden() or item.parent().isHidden()):
                item.setCheckState(0, state)
        self._updating = False
        self._after_change()

    # ---- events ---------------------------------------------------------------

    def _on_item_changed(self, _item, _col) -> None:
        if not self._updating:
            self._notify.start()

    def _after_change(self) -> None:
        self._updating = True
        for grp in self._groups.values():
            n = sum(grp.child(i).checkState(0) == Qt.CheckState.Checked
                    for i in range(grp.childCount()))
            grp.setText(1, f"{n} / {grp.childCount()}" if n else str(grp.childCount()))
            grp.setForeground(1, QColor(PRIMARY if n else "#94a3b8"))
        self._updating = False
        n = len(self.selected())
        self.count_label.setText(f"{n} selected" if n else "Nothing selected")
        self.selectionChanged.emit()

    def _on_pressed(self, item: QTreeWidgetItem, _col: int) -> None:
        self._pressed = (item, item.checkState(0))

    def _on_clicked(self, item: QTreeWidgetItem, _col: int) -> None:
        """Clicking the text (not only the tiny box) toggles an item."""
        pressed, self._pressed = self._pressed, None
        if pressed is None or pressed[0] is not item or item.checkState(0) != pressed[1]:
            return  # the checkbox itself handled the click
        if item.childCount():
            item.setExpanded(not item.isExpanded())
        else:
            item.setCheckState(0, Qt.CheckState.Unchecked
                               if item.checkState(0) == Qt.CheckState.Checked
                               else Qt.CheckState.Checked)

    def _apply_filter(self, text: str) -> None:
        q = text.strip().lower()
        for grp in self._groups.values():
            group_hit = bool(q) and q in grp.text(0).lower()
            any_visible = False
            for i in range(grp.childCount()):
                child = grp.child(i)
                code = str(child.data(0, Qt.ItemDataRole.UserRole)).lower()
                visible = (not q or group_hit or q in child.text(0).lower() or q in code)
                child.setHidden(not visible)
                any_visible |= visible
            grp.setHidden(not any_visible)
            if q:
                grp.setExpanded(any_visible)


# ============================================================================
# TABLE PANEL
# ============================================================================

class TablePanel(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.result: Optional[ResultSet] = None
        self.model = DataFrameModel(self)

        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 10, 0, 0)
        lay.setSpacing(8)

        bar = QHBoxLayout()
        bar.setSpacing(8)
        self.filter_edit = QLineEdit()
        self.filter_edit.setPlaceholderText(
            "Filter rows – e.g.  ssp245 2060  or  returnlevel100yr median")
        self.filter_edit.setClearButtonEnabled(True)
        self._filter_timer = QTimer(self)
        self._filter_timer.setSingleShot(True)
        self._filter_timer.setInterval(250)
        self._filter_timer.timeout.connect(self._apply_filter)
        self.filter_edit.textChanged.connect(lambda _: self._filter_timer.start())
        bar.addWidget(self.filter_edit, 1)

        self.layout_label = field_label("Layout")
        self.layout_seg = SegmentedControl([("long", "Long"), ("wide", "Percentiles side by side")])
        self.layout_seg.setFixedWidth(280)
        self.layout_seg.set_tooltip("long", "One row per value – best for further processing")
        self.layout_seg.set_tooltip("wide", "Median, p10 and p90 in neighbouring columns – "
                                            "easier to read")
        self.layout_seg.changed.connect(lambda _: self._reload())
        bar.addWidget(self.layout_label)
        bar.addWidget(self.layout_seg)

        self.count_label = muted_label()
        self.count_label.setWordWrap(False)
        self.count_label.setMinimumWidth(120)
        self.count_label.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        bar.addWidget(self.count_label)
        lay.addLayout(bar)

        self.view = QTableView()
        self.view.setModel(self.model)
        self.view.setAlternatingRowColors(True)
        self.view.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.view.setWordWrap(False)
        self.view.verticalHeader().setVisible(False)
        self.view.verticalHeader().setDefaultSectionSize(26)
        head = self.view.horizontalHeader()
        head.setSectionResizeMode(QHeaderView.ResizeMode.Interactive)
        head.setStretchLastSection(True)
        head.setHighlightSections(False)
        head.setResizeContentsPrecision(300)
        head.setSortIndicatorClearable(True)
        head.setSortIndicator(-1, Qt.SortOrder.AscendingOrder)
        self.view.setSortingEnabled(True)
        lay.addWidget(self.view, 1)

    def set_result(self, result: ResultSet) -> None:
        self.result = result
        is_clim = result.kind == "climatology"
        self.layout_label.setVisible(is_clim)
        self.layout_seg.setVisible(is_clim)
        self._reload()

    def _reload(self) -> None:
        if self.result is None:
            return
        df = self.result.df
        if self.result.kind == "climatology" and self.layout_seg.value() == "wide":
            df = climatology_wide(df)
        self.view.horizontalHeader().setSortIndicator(-1, Qt.SortOrder.AscendingOrder)
        self.model.set_frame(df)
        if self.filter_edit.text().strip():
            self.model.set_filter(self.filter_edit.text())
        self.view.resizeColumnsToContents()
        for i in range(self.model.columnCount()):
            if self.view.columnWidth(i) > 300:
                self.view.setColumnWidth(i, 300)
        self._update_count()

    def _apply_filter(self) -> None:
        self.model.set_filter(self.filter_edit.text())
        self._update_count()

    def _update_count(self) -> None:
        shown, total = self.model.rowCount(), self.model.total_rows()
        cols = self.model.columnCount()
        self.count_label.setText(f"{total:,} rows × {cols}" if shown == total
                                 else f"{shown:,} of {total:,} rows")

    def current_frame(self) -> pd.DataFrame:
        return self.model.frame()

    def is_wide(self) -> bool:
        return (self.result is not None and self.result.kind == "climatology"
                and self.layout_seg.value() == "wide")

    def is_filtered(self) -> bool:
        return self.model.is_filtered()


# ============================================================================
# CHARTS
# ============================================================================

def _chart_place(df: pd.DataFrame) -> str:
    if df.empty:
        return ""
    region = str(df["Region Name"].iloc[0]) if "Region Name" in df.columns else ""
    country = str(df["Country Name"].iloc[0]) if "Country Name" in df.columns else ""
    if region and country and region != country:
        return f"{region}, {country}"
    return region or country


class _ChartBase(QWidget):
    message = pyqtSignal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.result: Optional[ResultSet] = None
        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.setInterval(40)
        self._timer.timeout.connect(self.draw)

        root = QVBoxLayout(self)
        root.setContentsMargins(0, 10, 0, 0)
        root.setSpacing(6)

        self.controls = QFrame()
        self.controls.setObjectName("ChartControls")
        self.controls_lay = QVBoxLayout(self.controls)
        self.controls_lay.setContentsMargins(10, 8, 10, 8)
        self.controls_lay.setSpacing(8)
        root.addWidget(self.controls)

        self.figure = Figure(figsize=(10, 5.5), dpi=100)
        self.figure.patch.set_facecolor("white")
        self.ax = self.figure.add_subplot(111)
        self.canvas = FigureCanvas(self.figure)
        self.canvas.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        root.addWidget(self.canvas, 1)
        self.toolbar = NavigationToolbar(self.canvas, self)
        self.toolbar.setIconSize(QSize(18, 18))
        root.addWidget(self.toolbar)

        # shared controls, placed by subclasses
        self.region_label = field_label("Region")
        self.region_combo = QComboBox()
        self.region_combo.setSizeAdjustPolicy(
            QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        self.region_combo.setMinimumContentsLength(16)
        self.region_combo.currentIndexChanged.connect(self.schedule_draw)

        self.chips: Dict[str, QPushButton] = {}
        self.chip_row = QHBoxLayout()
        self.chip_row.setSpacing(6)
        self.chip_row.addWidget(field_label("Scenarios"))
        for name, style in SCENARIO_STYLES.items():
            chip = make_chip(name, style["color"], style["label"])
            chip.toggled.connect(self.schedule_draw)
            self.chips[name] = chip
            self.chip_row.addWidget(chip)

        self.ylabel_edit = QLineEdit()
        self.ylabel_edit.setFixedWidth(230)
        self.ylabel_edit.setClearButtonEnabled(True)
        self.ylabel_edit.setToolTip("Leave empty to use the automatic label")
        self.ylabel_edit.editingFinished.connect(self.schedule_draw)

    # ---- helpers ----------------------------------------------------------------

    def schedule_draw(self, *_):
        self._timer.start()

    def _fill_regions(self, df: pd.DataFrame) -> None:
        self.region_combo.blockSignals(True)
        self.region_combo.clear()
        if {"Region Code", "Region Name"} <= set(df.columns):
            pairs = df[["Region Code", "Region Name"]].drop_duplicates("Region Code")
            for code, name in pairs.itertuples(index=False, name=None):
                self.region_combo.addItem(str(name), str(code))
        self.region_combo.blockSignals(False)
        multi = self.region_combo.count() > 1
        self.region_label.setVisible(multi)
        self.region_combo.setVisible(multi)

    def _region_filter(self, df: pd.DataFrame) -> pd.DataFrame:
        if self.region_combo.count() > 1 and "Region Code" in df.columns:
            return df[df["Region Code"].astype(str) == str(self.region_combo.currentData())]
        return df

    def _set_available(self, names: Set[str], reset: bool) -> None:
        for name, chip in self.chips.items():
            chip.blockSignals(True)
            was_enabled = chip.isEnabled()
            chip.setEnabled(name in names)
            if reset or not was_enabled:
                chip.setChecked(name in names)
            chip.blockSignals(False)

    def _selected(self) -> List[str]:
        return [n for n, c in self.chips.items() if c.isEnabled() and c.isChecked()]

    def _message(self, text: str) -> None:
        self.ax.clear()
        self.ax.set_axis_off()
        self.ax.text(0.5, 0.5, text, ha="center", va="center", transform=self.ax.transAxes,
                     color=MUTED, fontsize=11)
        self.canvas.draw_idle()

    def _style_axes(self, title: str, xlabel: str, ylabel: str) -> None:
        ax = self.ax
        ax.set_title(title, fontsize=12, fontweight="bold", color="#0f172a", pad=14)
        ax.set_xlabel(xlabel, fontsize=10, color="#334155")
        ax.set_ylabel(ylabel, fontsize=10, color="#334155")
        ax.grid(True, linestyle="--", linewidth=0.6, alpha=0.7, color="#cbd5e1")
        ax.set_axisbelow(True)
        for side in ("top", "right"):
            ax.spines[side].set_visible(False)
        for side in ("left", "bottom"):
            ax.spines[side].set_color("#94a3b8")
        ax.tick_params(colors="#334155", labelsize=9)

    def _finish(self, range_drawn: str, legend_offset: float) -> None:
        """range_drawn: "band", "bars" or "" – adds a legend entry explaining it."""
        handles, labels = self.ax.get_legend_handles_labels()
        if range_drawn == "band":
            handles.append(mpatches.Patch(color="#94a3b8", alpha=0.35))
            labels.append("Shaded: 10th–90th percentile")
        elif range_drawn == "bars":
            handles.append(Line2D([], [], color="#64748b", marker="_", markersize=10,
                                  linestyle="-", linewidth=1.2))
            labels.append("Bars: 10th–90th percentile")
        if handles:
            self.ax.legend(handles, labels, loc="upper center",
                           bbox_to_anchor=(0.5, legend_offset),
                           ncol=min(len(handles), 4), frameon=False, fontsize=9)
        try:
            self.figure.tight_layout()
        except Exception:
            pass
        self.toolbar.update()
        self.canvas.draw_idle()

    def _divider(self, x: float, left: str = "Historical", right: str = "Projections") -> None:
        self.ax.axvline(x=x, color="#5c6bc0", linestyle="--", linewidth=1.2, alpha=0.8, zorder=12)
        trans = self.ax.get_xaxis_transform()
        style = dict(fontsize=8.5, color="#5c6bc0", style="italic", va="top", zorder=13,
                     transform=trans)
        self.ax.text(x, 0.99, f"{left}  ", ha="right", **style)
        self.ax.text(x, 0.99, f"  {right}", ha="left", **style)

    def default_filename(self) -> str:
        raise NotImplementedError

    def draw(self) -> None:
        raise NotImplementedError


class TimeSeriesChart(_ChartBase):
    def __init__(self, parent=None):
        super().__init__(parent)
        row1 = QHBoxLayout()
        row1.setSpacing(8)
        row1.addLayout(self.chip_row)
        row1.addStretch(1)
        row1.addWidget(self.region_label)
        row1.addWidget(self.region_combo)
        self.controls_lay.addLayout(row1)

        row2 = QHBoxLayout()
        row2.setSpacing(8)
        self.cb_smooth = QCheckBox("Smooth lines")
        self.cb_smooth.setToolTip("Centred moving average")
        self.cb_smooth.toggled.connect(self._on_smooth_toggled)
        self.smooth_spin = QSpinBox()
        self.smooth_spin.setRange(2, 30)
        self.smooth_spin.setValue(5)
        self.smooth_spin.setSuffix(" years")
        self.smooth_spin.setFixedWidth(95)
        self.smooth_spin.setEnabled(False)
        self.smooth_spin.valueChanged.connect(self.schedule_draw)
        row2.addWidget(self.cb_smooth)
        row2.addWidget(self.smooth_spin)
        row2.addSpacing(16)
        self.cb_range = QCheckBox("Show 10th–90th percentile range")
        self.cb_range.setChecked(True)
        self.cb_range.setToolTip("Shade the spread across climate models "
                                 "(needs the p10 and p90 percentiles)")
        self.cb_range.toggled.connect(self.schedule_draw)
        row2.addWidget(self.cb_range)
        row2.addStretch(1)
        row2.addWidget(field_label("Y-axis label"))
        self.ylabel_edit.setPlaceholderText("Precipitation (mm)")
        row2.addWidget(self.ylabel_edit)
        self.controls_lay.addLayout(row2)

    def _on_smooth_toggled(self, on: bool) -> None:
        self.smooth_spin.setEnabled(on)
        self.schedule_draw()

    def set_result(self, result: ResultSet) -> None:
        self.result = result
        self._fill_regions(result.df)
        self._set_available({n for n in SCENARIO_STYLES if n in result.df.columns}, reset=True)
        self.draw()

    def default_filename(self) -> str:
        df = self._region_filter(self.result.df) if self.result else pd.DataFrame()
        region = str(df["Region Name"].iloc[0]) if "Region Name" in df.columns and len(df) else "data"
        return _sanitize(f"timeseries_plot_{region}_{self.result.indicator if self.result else ''}")

    def draw(self) -> None:
        if self.result is None:
            return self._message("No time-series result selected")
        self.ax.clear()
        self.ax.set_axis_on()
        df = self._region_filter(self.result.df)
        if "Year" not in df.columns or df.empty:
            return self._message("This table has no 'Year' column to plot")
        selected = self._selected()
        if not selected:
            return self._message("Select at least one scenario above")
        df = df.sort_values("Year")
        years = pd.to_numeric(df["Year"], errors="coerce").to_numpy(dtype=float)
        smooth, window = self.cb_smooth.isChecked(), self.smooth_spin.value()

        def series(col: str) -> Optional[np.ndarray]:
            if col not in df.columns:
                return None
            raw = pd.to_numeric(df[col], errors="coerce").to_numpy(dtype=float)
            if not smooth:
                return raw
            s = pd.Series(raw).rolling(window, center=True, min_periods=1).mean()
            return np.where(np.isnan(raw), np.nan, s.to_numpy())  # no smearing into gaps

        band_drawn = False
        for name in (selected if self.cb_range.isChecked() else []):   # bands underneath
            st = SCENARIO_STYLES[name]
            med, lo, hi = series(name), series(f"{name}_p10"), series(f"{name}_p90")
            if med is None or lo is None or hi is None:
                continue
            ok = ~(np.isnan(lo) | np.isnan(hi) | np.isnan(med))
            if ok.any():
                self.ax.fill_between(years[ok], lo[ok], hi[ok], color=st["band_color"],
                                     alpha=st["band_alpha"], linewidth=0, zorder=st["zorder"] - 1)
                band_drawn = True
        for name in selected:                                  # median lines on top
            st = SCENARIO_STYLES[name]
            med = series(name)
            if med is None:
                continue
            ok = ~np.isnan(med)
            if ok.any():
                self.ax.plot(years[ok], med[ok], color=st["color"], linewidth=st["linewidth"],
                             label=st["label"], zorder=st["zorder"])

        hist = series("Historical")
        if (hist is not None and np.isfinite(hist).any()
                and any(n != "Historical" for n in selected)):
            self._divider(float(years[np.isfinite(hist)].max()))

        title = INDICATOR_INFO.get(self.result.indicator, (self.result.indicator, ""))[0]
        place = _chart_place(df)
        self._style_axes("  ·  ".join(p for p in (title, place) if p), "Year",
                         self.ylabel_edit.text().strip() or "Precipitation (mm)")
        self._finish("band" if band_drawn else "", -0.12)
        note = f", smoothed over {window} years" if smooth else ""
        self.message.emit(f"Chart: {len(selected)} scenario(s){note}")


class ClimatologyChart(_ChartBase):
    def __init__(self, parent=None):
        super().__init__(parent)
        self._sub_col: Optional[str] = None

        row1 = QHBoxLayout()
        row1.setSpacing(8)
        row1.addWidget(field_label("Variable"))
        self.var_combo = QComboBox()
        self.var_combo.setSizeAdjustPolicy(
            QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        self.var_combo.setMinimumContentsLength(34)
        self.var_combo.setMaxVisibleItems(20)
        self.var_combo.currentIndexChanged.connect(self._on_variable_changed)
        row1.addWidget(self.var_combo, 1)
        self.sub_label = field_label("Month")
        self.sub_combo = QComboBox()
        self.sub_combo.currentIndexChanged.connect(self.schedule_draw)
        row1.addWidget(self.sub_label)
        row1.addWidget(self.sub_combo)
        row1.addWidget(self.region_label)
        row1.addWidget(self.region_combo)
        self.controls_lay.addLayout(row1)

        row2 = QHBoxLayout()
        row2.setSpacing(8)
        row2.addLayout(self.chip_row)
        row2.addStretch(1)
        self.controls_lay.addLayout(row2)

        row3 = QHBoxLayout()
        row3.setSpacing(8)
        row3.addWidget(field_label("10th–90th range"))
        self.range_seg = SegmentedControl([("band", "Shaded"), ("bars", "Error bars"),
                                           ("off", "Off")])
        self.range_seg.setFixedWidth(250)
        self.range_seg.set_tooltip("band", "Shaded band between the 10th and 90th percentile")
        self.range_seg.set_tooltip("bars", "Error bars, scenarios spread side by side – "
                                           "easier to read when ranges overlap")
        self.range_seg.set_tooltip("off", "Median only")
        self.range_seg.changed.connect(self.schedule_draw)
        row3.addWidget(self.range_seg)
        row3.addStretch(1)
        row3.addWidget(field_label("Y-axis label"))
        row3.addWidget(self.ylabel_edit)
        self.controls_lay.addLayout(row3)

    def set_result(self, result: ResultSet) -> None:
        self.result = result
        df = result.df
        self.var_combo.blockSignals(True)
        self.var_combo.clear()
        for code in sorted(df["Variable"].astype(str).unique(), key=variable_sort_key):
            self.var_combo.addItem(variable_name(code), code)
            self.var_combo.setItemData(self.var_combo.count() - 1, code,
                                       Qt.ItemDataRole.ToolTipRole)
        self.var_combo.blockSignals(False)

        self._sub_col = next((c for c in ("Month", "Season") if c in df.columns), None)
        self.sub_combo.blockSignals(True)
        self.sub_combo.clear()
        if self._sub_col:
            values = [str(v) for v in df[self._sub_col].dropna().unique()]
            order = SUBPERIOD_ORDER["monthly" if self._sub_col == "Month" else "seasonal"]
            values.sort(key=lambda v: order.index(v) if v in order else 99)
            self.sub_combo.addItems(values)
            self.sub_label.setText(self._sub_col)
        self.sub_combo.blockSignals(False)
        self.sub_label.setVisible(bool(self._sub_col))
        self.sub_combo.setVisible(bool(self._sub_col))

        self._fill_regions(df)
        self._on_variable_changed(reset=True)

    def _on_variable_changed(self, *_args, reset: bool = False) -> None:
        if self.result is None:
            return
        df = self.result.df
        var_df = df[df["Variable"].astype(str) == str(self.var_combo.currentData())]
        present = {_CLIM_SCEN_DISPLAY.get(s, s) for s in var_df["Scenario"].unique()}
        self._set_available(present, reset=reset)
        info = describe_variable(str(self.var_combo.currentData()))
        self.ylabel_edit.setPlaceholderText(info.ylabel if info else "Value")
        self.draw()

    def _subset(self) -> pd.DataFrame:
        df = self.result.df
        d = df[df["Variable"].astype(str) == str(self.var_combo.currentData())]
        d = self._region_filter(d)
        if self._sub_col:
            d = d[d[self._sub_col].astype(str) == self.sub_combo.currentText()]
        return d

    def default_filename(self) -> str:
        d = self._subset() if self.result else pd.DataFrame()
        region = str(d["Region Name"].iloc[0]) if "Region Name" in d.columns and len(d) else "data"
        var = str(self.var_combo.currentData() or "clim")
        sub = f"_{self.sub_combo.currentText()}" if self._sub_col else ""
        ind = self.result.indicator if self.result else ""
        return _sanitize(f"climatology_plot_{region}_{ind}_{var}{sub}")

    def draw(self) -> None:
        if self.result is None:
            return self._message("No climatology result selected")
        self.ax.clear()
        self.ax.set_axis_on()
        d = self._subset()
        if d.empty:
            return self._message("No values for this selection")
        selected = self._selected()
        if not selected:
            return self._message("Select at least one scenario above")

        hist_periods = sorted(set(d.loc[d["Scenario"] == "Historical", "Period"].astype(str)),
                              key=_period_bounds)
        future_periods = sorted(set(d["Period"].astype(str)) - set(hist_periods),
                                key=_future_period_key)
        order = hist_periods + future_periods
        xpos = {p: i for i, p in enumerate(order)}

        def collect(scenario_label: str):
            s = d[d["Scenario"] == scenario_label]
            if s.empty:
                return None
            piv = s.pivot_table(index=s["Period"].astype(str), columns="Percentile",
                                values="Value", aggfunc="first")
            piv = piv.reindex([p for p in order if p in piv.index])
            xs = np.array([xpos[p] for p in piv.index], dtype=float)
            get = lambda c: (piv[c].to_numpy(dtype=float) if c in piv.columns  # noqa: E731
                             else np.full(len(xs), np.nan))
            return xs, get("median"), get("p10"), get("p90")

        mode = self.range_seg.value()
        data = {name: got for name in selected
                if (got := collect(_CLIM_SCEN_DISPLAY_INV.get(name, name))) is not None}
        if mode == "bars":                         # spread scenarios so bars don't overlap
            future = [n for n in data if n != "Historical"]
            step = min(0.09, 0.6 / max(len(future), 1))
            for i, name in enumerate(future):
                xs, med, lo, hi = data[name]
                data[name] = (xs + (i - (len(future) - 1) / 2) * step, med, lo, hi)

        range_drawn = ""
        for name, (xs, med, lo, hi) in (data.items() if mode != "off" else []):
            st = SCENARIO_STYLES[name]
            ok = ~(np.isnan(lo) | np.isnan(hi))
            if not ok.any():
                continue
            if mode == "band" and ok.sum() >= 2:
                self.ax.fill_between(xs[ok], lo[ok], hi[ok], color=st["band_color"],
                                     alpha=st["band_alpha"], linewidth=0, zorder=st["zorder"] - 1)
                range_drawn = range_drawn or "band"
            else:                                  # error bars (or a single period)
                centre = np.where(np.isnan(med), (lo + hi) / 2, med)[ok]
                yerr = np.vstack([np.clip(centre - lo[ok], 0, None),
                                  np.clip(hi[ok] - centre, 0, None)])
                color = st["color"] if mode == "bars" else st["band_color"]
                self.ax.errorbar(xs[ok], centre, yerr=yerr, fmt="none", ecolor=color,
                                 alpha=0.75 if mode == "bars" else 0.6, capsize=4,
                                 linewidth=1.4, zorder=st["zorder"] - 1)
                range_drawn = "bars" if mode == "bars" else (range_drawn or "band")
        for name, (xs, med, _, _) in data.items():             # median lines on top
            ok = ~np.isnan(med)
            if not ok.any():
                continue
            st = SCENARIO_STYLES[name]
            hist = name == "Historical"
            self.ax.plot(xs[ok], med[ok], color=st["color"], linewidth=st["linewidth"],
                         marker="D" if hist else "o", markersize=8 if hist else 6,
                         label=st["label"], zorder=st["zorder"])

        if hist_periods and future_periods:
            self._divider(len(hist_periods) - 0.5)
        self.ax.set_xticks(range(len(order)))
        rotate = len(order) > 6
        self.ax.set_xticklabels(order, rotation=30 if rotate else 0,
                                ha="right" if rotate else "center")
        self.ax.set_xlim(-0.5, len(order) - 0.5)

        code = str(self.var_combo.currentData())
        info = describe_variable(code)
        title = variable_name(code)
        if self._sub_col:
            title += f" ({self.sub_combo.currentText()})"
        place = _chart_place(d)
        self._style_axes("  ·  ".join(p for p in (title, place) if p), "Period",
                         self.ylabel_edit.text().strip() or (info.ylabel if info else "Value"))
        self.ax.grid(False, axis="x")
        self._finish(range_drawn, -0.22 if rotate else -0.14)
        self.message.emit(f"Chart: {title}")


class ChartArea(QStackedWidget):
    message = pyqtSignal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.placeholder = QLabel()
        self.placeholder.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.placeholder.setObjectName("Muted")
        self.placeholder.setWordWrap(True)
        self.addWidget(self.placeholder)
        self.ts: Optional[TimeSeriesChart] = None
        self.clim: Optional[ClimatologyChart] = None
        if MATPLOTLIB_AVAILABLE:
            self.ts = TimeSeriesChart()
            self.clim = ClimatologyChart()
            for chart in (self.ts, self.clim):
                chart.message.connect(self.message)
                self.addWidget(chart)

    def set_result(self, result: Optional[ResultSet]) -> None:
        if not MATPLOTLIB_AVAILABLE:
            self.placeholder.setText("Charts need matplotlib:  pip install matplotlib")
            self.setCurrentWidget(self.placeholder)
        elif result is not None and result.kind == "timeseries":
            self.ts.set_result(result)
            self.setCurrentWidget(self.ts)
        elif result is not None and result.kind == "climatology":
            self.clim.set_result(result)
            self.setCurrentWidget(self.clim)
        else:
            self.placeholder.setText(
                "This table can't be charted.\nCharts need either a 'Year' column (time series) "
                "or Scenario / Period / Variable / Percentile / Value columns (climatology).")
            self.setCurrentWidget(self.placeholder)

    def current_chart(self) -> Optional[_ChartBase]:
        w = self.currentWidget()
        return w if isinstance(w, _ChartBase) and w.result is not None else None


# ============================================================================
# DIALOGS
# ============================================================================

GUIDE_HTML = """
<h2 style="margin-top:0">Quick guide</h2>
<h3>Workflow</h3>
<ol>
<li><b>Region</b> – pick a country (type to search). Choose <i>Country</i> for national
values, <i>One region</i> for a single province/state, or <i>All regions</i> to extract
every subnational region of the country into one table.</li>
<li><b>Data</b> – pick the indicator and the output:
  <ul>
  <li><b>Climatology</b>: statistics for multi-decade periods (e.g. 1985–2014, 2035–2064)
      for the historical run and each SSP scenario. <i>Resolution</i> chooses period
      statistics (return levels, AEP, …), annual, seasonal or monthly values.</li>
  <li><b>Time series</b>: one value per year, historical and SSP projections.</li>
  </ul>
  <b>Percentiles</b> – median, 10th and 90th percentile of the climate-model ensemble.
  Charts show the 10th–90th range.</li>
<li><b>Variables</b> (climatology only) – tick what you need; the list only shows
variables that exist for the chosen resolution. The tag on the right shows whether a
variable exists for the historical period (Hist), the future scenarios (SSP), or both.
Use the filter box and <i>Select shown</i> to tick, say, every “100” variable.</li>
</ol>
<p>Press <b>Extract data</b> (Ctrl+Enter). Each extraction is kept in the <i>Result</i> list
at the top right, so you can switch between results.</p>
<h3>Indicators</h3>
<ul>
<li><b>rx1day</b> – largest 1-day precipitation total of the year</li>
<li><b>rx5day</b> – largest consecutive 5-day precipitation total of the year</li>
<li><b>rxmonth</b> – largest monthly precipitation total of the year</li>
</ul>
<h3>Scenarios</h3>
<p>SSP1-1.9 (very low emissions), SSP1-2.6 (low), SSP2-4.5 (intermediate),
SSP3-7.0 (high), SSP5-8.5 (very high).</p>
<h3>Results</h3>
<ul>
<li><b>Table</b> – type in the filter box to narrow rows (all words must match). Click a
column header to sort. For climatology, <i>Percentiles side by side</i> puts median, p10 and
p90 in neighbouring columns.</li>
<li><b>Chart</b> – redraws as soon as you change a control. Click a scenario chip to hide it.
When several scenario ranges overlap, switch the 10th–90th range to <i>Error bars</i>.</li>
<li><b>Export table…</b> writes the table as shown (layout and filter applied).
<b>Save chart…</b> writes PNG, PDF or SVG.</li>
<li><b>Open CSV…</b> loads a table exported earlier, to chart it again.</li>
</ul>
"""


class GuideDialog(QDialog):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Quick guide")
        self.resize(640, 640)
        lay = QVBoxLayout(self)
        text = QTextBrowser()
        text.setHtml(GUIDE_HTML)
        text.setOpenExternalLinks(True)
        text.setStyleSheet("QTextBrowser { border: none; background: #ffffff; padding: 8px; }")
        lay.addWidget(text)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Close)
        buttons.rejected.connect(self.reject)
        lay.addWidget(buttons)


# ============================================================================
# MAIN WINDOW
# ============================================================================

class CCKPMainWindow(QMainWindow):
    MAX_RESULTS = 15

    def __init__(self):
        super().__init__()
        self._ready = False
        self._running = False
        self.setWindowTitle(APP_NAME)
        self.setMinimumSize(1100, 680)
        self.resize(1480, 920)

        self.settings = QSettings("CCKP-Extractor", "CCKP Extreme Precipitation")
        self.extractor = CCKPDataExtractor(find_data_dir(self.settings.value("data_dir", "")))
        self.results: List[ResultSet] = []
        self.worker: Optional[ExtractionWorker] = None
        self._regions: List[Tuple[str, str]] = []
        self._request: Optional[dict] = None
        self._t0 = 0.0

        self._build_actions()
        self._build_menu()
        self._build_ui()
        self._load_countries()
        self._restore_settings()
        self._ready = True
        self._on_output_changed()
        self._refresh_variables(restore=True)
        self._update_level_widgets()
        self._refresh_results()

    # ------------------------------------------------------------------ actions

    def _build_actions(self) -> None:
        def action(text, slot, shortcut=None):
            act = QAction(text, self)
            act.triggered.connect(slot)
            if shortcut:
                act.setShortcuts(shortcut if isinstance(shortcut, list) else [shortcut])
            self.addAction(act)
            return act

        self.act_extract = action("Extract data", self._extract,
                                  [QKeySequence("Ctrl+Return"), QKeySequence("Ctrl+Enter")])
        self.act_open = action("Open CSV…", self._open_csv, QKeySequence("Ctrl+O"))
        self.act_export = action("Export table…", self._export_table, QKeySequence("Ctrl+S"))
        self.act_save_chart = action("Save chart…", self._save_chart, QKeySequence("Ctrl+Shift+S"))
        self.act_exit = action("Exit", self.close, QKeySequence("Ctrl+Q"))
        self.act_data_dir = action("Choose data folder…", self._choose_data_folder)
        self.act_guide = action("Quick guide", self._show_guide, QKeySequence("F1"))
        self.act_manual = action("User manual", self._open_manual)
        self.act_about = action("About", self._show_about)

    def _build_menu(self) -> None:
        mb = self.menuBar()
        m = mb.addMenu("&File")
        m.addAction(self.act_extract)
        m.addSeparator()
        m.addAction(self.act_open)
        m.addAction(self.act_export)
        m.addAction(self.act_save_chart)
        m.addSeparator()
        m.addAction(self.act_data_dir)
        m.addSeparator()
        m.addAction(self.act_exit)
        h = mb.addMenu("&Help")
        h.addAction(self.act_guide)
        h.addAction(self.act_manual)
        h.addSeparator()
        h.addAction(self.act_about)

    # ------------------------------------------------------------------ layout

    def _build_ui(self) -> None:
        central = QWidget()
        central.setObjectName("Central")
        root = QVBoxLayout(central)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        self.splitter = QSplitter(Qt.Orientation.Horizontal)
        self.splitter.setHandleWidth(6)
        self.splitter.setChildrenCollapsible(False)
        self.splitter.addWidget(self._build_sidebar())
        self.splitter.addWidget(self._build_workspace())
        self.splitter.setStretchFactor(0, 0)
        self.splitter.setStretchFactor(1, 1)
        self.splitter.setSizes([410, 1070])
        root.addWidget(self.splitter, 1)
        self.setCentralWidget(central)

        sb = self.statusBar()
        self.data_label = QLabel()
        self.data_label.setObjectName("Muted")
        sb.addPermanentWidget(self.data_label)
        sb.showMessage("Ready")
        self._update_data_status()

    def _update_data_status(self) -> None:
        ok = self.extractor.extremes_dir.is_dir()
        self.data_label.setText("Data: ready" if ok else "Data: not found")
        self.data_label.setStyleSheet("color: #15803d;" if ok else f"color: {DANGER};")
        self.data_banner.setVisible(not ok)

    # ---- sidebar ---------------------------------------------------------------

    def _build_sidebar(self) -> QWidget:
        side = QWidget()
        side.setMinimumWidth(340)
        side.setMaximumWidth(600)
        self.sidebar = side
        outer = QVBoxLayout(side)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)

        inner = QWidget()
        lay = QVBoxLayout(inner)
        lay.setContentsMargins(12, 12, 6, 12)
        lay.setSpacing(10)
        lay.addWidget(self._build_region_card())
        lay.addWidget(self._build_data_card())
        self.variables_card = self._build_variables_card()
        lay.addWidget(self.variables_card, 100)
        lay.addStretch(1)

        self.sidebar_scroll = QScrollArea()
        self.sidebar_scroll.setWidget(inner)
        self.sidebar_scroll.setWidgetResizable(True)
        self.sidebar_scroll.setFrameShape(QFrame.Shape.NoFrame)
        self.sidebar_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        outer.addWidget(self.sidebar_scroll, 1)
        outer.addWidget(self._build_footer())
        return side

    @staticmethod
    def _form_grid(card: Card) -> QGridLayout:
        """Label-beside-control grid used by the sidebar cards."""
        grid = QGridLayout()
        grid.setContentsMargins(0, 0, 0, 0)
        grid.setHorizontalSpacing(10)
        grid.setVerticalSpacing(8)
        grid.setColumnMinimumWidth(0, 66)
        grid.setColumnStretch(1, 1)
        card.body.addLayout(grid)
        return grid

    def _build_region_card(self) -> Card:
        card = Card("Region", 1)
        grid = self._form_grid(card)
        self.country_combo = SearchableComboBox("Type to search…")
        self.country_combo.setToolTip("Type part of the country name or its ISO3 code")
        self.country_combo.currentIndexChanged.connect(self._on_country_changed)
        grid.addWidget(field_label("Country"), 0, 0)
        grid.addWidget(self.country_combo, 0, 1)

        self.level_seg = SegmentedControl(
            [("country", "Country"), ("one", "One region"), ("all", "All regions")])
        self.level_seg.set_tooltip("country", "National values for the whole country")
        self.level_seg.set_tooltip("one", "One subnational region (province, state, …)")
        self.level_seg.set_tooltip("all", "Every subnational region of the country, in one table")
        self.level_seg.changed.connect(self._on_level_changed)
        grid.addWidget(field_label("Level"), 1, 0)
        grid.addWidget(self.level_seg, 1, 1)

        self.region_row_label = field_label("Region")
        self.region_combo = SearchableComboBox("Type to search…")
        self.region_combo.setToolTip("Subnational region (province, state, …)")
        self.region_combo.currentIndexChanged.connect(self._update_summary)
        grid.addWidget(self.region_row_label, 2, 0)
        grid.addWidget(self.region_combo, 2, 1)

        self.all_regions_note = muted_label()
        grid.addWidget(self.all_regions_note, 3, 1)
        return card

    def _build_data_card(self) -> Card:
        card = Card("Data", 2)
        grid = self._form_grid(card)
        self.indicator_combo = QComboBox()
        for code in INDICATOR_INFO:
            self.indicator_combo.addItem(indicator_title(code), code)
            self.indicator_combo.setItemData(self.indicator_combo.count() - 1,
                                             INDICATOR_INFO[code][1], Qt.ItemDataRole.ToolTipRole)
        self.indicator_combo.currentIndexChanged.connect(self._on_dataset_changed)
        grid.addWidget(field_label("Indicator"), 0, 0)
        grid.addWidget(self.indicator_combo, 0, 1)

        self.output_seg = SegmentedControl([("climatology", "Climatology"),
                                            ("timeseries", "Time series")])
        self.output_seg.set_tooltip("climatology",
                                    "Statistics for multi-decade periods under each scenario")
        self.output_seg.set_tooltip("timeseries", "One value per year for each scenario")
        self.output_seg.changed.connect(self._on_output_changed)
        grid.addWidget(field_label("Output"), 1, 0)
        grid.addWidget(self.output_seg, 1, 1)

        self.temporal_label = field_label("Resolution")
        self.temporal_combo = QComboBox()
        for code, label, _, hint in TEMPORAL_OPTIONS:
            self.temporal_combo.addItem(label, code)
            self.temporal_combo.setItemData(self.temporal_combo.count() - 1, hint,
                                            Qt.ItemDataRole.ToolTipRole)
        self.temporal_combo.currentIndexChanged.connect(self._on_dataset_changed)
        grid.addWidget(self.temporal_label, 2, 0)
        grid.addWidget(self.temporal_combo, 2, 1)

        chips = QWidget()
        row = QHBoxLayout(chips)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(6)
        self.pct_chips: Dict[str, QPushButton] = {}
        for key, label, tip in PERCENTILE_INFO:
            chip = make_chip(label, PRIMARY, tip)
            chip.toggled.connect(self._update_summary)
            self.pct_chips[key] = chip
            row.addWidget(chip)
        row.addStretch(1)
        pct_label = field_label("Percentiles")
        pct_label.setToolTip("Spread across the climate models. "
                             "Charts shade the 10th–90th percentile range.")
        grid.addWidget(pct_label, 3, 0)
        grid.addWidget(chips, 3, 1)

        self.data_hint = muted_label()
        grid.addWidget(self.data_hint, 4, 0, 1, 2)
        return card

    def _build_variables_card(self) -> Card:
        card = Card("Variables", 3)
        card.setMinimumHeight(230)
        self.var_picker = VariablePicker()
        self.var_picker.selectionChanged.connect(self._update_summary)
        card.body.addWidget(self.var_picker, 1)
        return card

    def _build_footer(self) -> QFrame:
        footer = QFrame()
        footer.setObjectName("Footer")
        lay = QVBoxLayout(footer)
        lay.setContentsMargins(14, 10, 14, 12)
        lay.setSpacing(8)

        self.summary_label = QLabel()
        self.summary_label.setWordWrap(True)
        self.summary_label.setTextFormat(Qt.TextFormat.RichText)
        self.summary_label.setStyleSheet("color: #334155;")
        lay.addWidget(self.summary_label)

        self.extract_btn = QPushButton("Extract data")
        self.extract_btn.setObjectName("Primary")
        self.extract_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.extract_btn.setToolTip("Ctrl+Enter")
        self.extract_btn.clicked.connect(self._extract)
        lay.addWidget(self.extract_btn)

        self.progress_box = QWidget()
        play = QVBoxLayout(self.progress_box)
        play.setContentsMargins(0, 0, 0, 0)
        play.setSpacing(4)
        self.progress_bar = QProgressBar()
        self.progress_bar.setTextVisible(False)
        self.progress_bar.setFixedHeight(6)
        play.addWidget(self.progress_bar)
        prow = QHBoxLayout()
        self.progress_label = muted_label()
        self.progress_label.setWordWrap(False)
        prow.addWidget(self.progress_label, 1)
        self.cancel_btn = QPushButton("Cancel")
        self.cancel_btn.setObjectName("Link")
        self.cancel_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.cancel_btn.clicked.connect(self._cancel)
        prow.addWidget(self.cancel_btn)
        play.addLayout(prow)
        self.progress_box.setVisible(False)
        lay.addWidget(self.progress_box)
        return footer

    # ---- workspace -------------------------------------------------------------

    def _build_workspace(self) -> QWidget:
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.setContentsMargins(6, 12, 12, 8)
        lay.setSpacing(10)

        self.data_banner = QFrame()
        self.data_banner.setObjectName("Banner")
        blay = QHBoxLayout(self.data_banner)
        blay.setContentsMargins(12, 8, 12, 8)
        msg = QLabel("<b>Data folder not found.</b> Choose the folder that contains "
                     "<i>extremesdata</i> (the unpacked extremesdata.tar). Until then you can "
                     "still open CSV files exported earlier.")
        msg.setWordWrap(True)
        blay.addWidget(msg, 1)
        btn_data = QPushButton("Choose data folder…")
        btn_data.clicked.connect(self._choose_data_folder)
        blay.addWidget(btn_data)
        self.data_banner.setVisible(False)
        lay.addWidget(self.data_banner)

        header = QFrame()
        header.setObjectName("Card")
        h = QHBoxLayout(header)
        h.setContentsMargins(14, 8, 10, 8)
        h.setSpacing(8)
        h.addWidget(field_label("Result"))
        self.result_combo = QComboBox()
        self.result_combo.setSizeAdjustPolicy(
            QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        self.result_combo.setMinimumContentsLength(30)
        self.result_combo.setToolTip("Every extraction is kept here – switch between them")
        self.result_combo.currentIndexChanged.connect(self._on_result_selected)
        h.addWidget(self.result_combo, 1)
        self.btn_remove = QPushButton("Remove")
        self.btn_remove.setToolTip("Remove this result from the list")
        self.btn_remove.clicked.connect(self._remove_result)
        h.addWidget(self.btn_remove)
        sep = QFrame()
        sep.setFrameShape(QFrame.Shape.VLine)
        sep.setStyleSheet("color: #e2e8f0;")
        h.addWidget(sep)
        self.btn_open = QPushButton("Open CSV…")
        self.btn_open.setToolTip("Load a table exported earlier (Ctrl+O)")
        self.btn_open.clicked.connect(self._open_csv)
        h.addWidget(self.btn_open)
        self.btn_export = QPushButton("Export table…")
        self.btn_export.setToolTip("Save the table as shown – layout and filter applied (Ctrl+S)")
        self.btn_export.clicked.connect(self._export_table)
        h.addWidget(self.btn_export)
        self.btn_save_chart = QPushButton("Save chart…")
        self.btn_save_chart.setToolTip("Save the current chart as PNG, PDF or SVG (Ctrl+Shift+S)")
        self.btn_save_chart.clicked.connect(self._save_chart)
        h.addWidget(self.btn_save_chart)
        lay.addWidget(header)

        self.page_stack = QStackedWidget()
        self.page_stack.addWidget(self._build_welcome())

        body = QFrame()
        body.setObjectName("Card")
        blay = QVBoxLayout(body)
        blay.setContentsMargins(12, 6, 12, 10)
        self.tabs = QTabWidget()
        self.tabs.setDocumentMode(True)
        self.table_panel = TablePanel()
        self.chart_area = ChartArea()
        self.chart_area.message.connect(lambda m: self.statusBar().showMessage(m, 6000))
        self.tabs.addTab(self.table_panel, "Table")
        self.tabs.addTab(self.chart_area, "Chart")
        self.tabs.currentChanged.connect(lambda _: self._update_result_buttons())
        blay.addWidget(self.tabs)
        self.page_stack.addWidget(body)
        lay.addWidget(self.page_stack, 1)
        return w

    def _build_welcome(self) -> QWidget:
        page = QFrame()
        page.setObjectName("Card")
        outer = QVBoxLayout(page)
        outer.addStretch(1)
        box = QWidget()
        box.setMaximumWidth(620)
        lay = QVBoxLayout(box)
        lay.setSpacing(14)
        title = QLabel("Extract extreme-precipitation data in three steps")
        title.setObjectName("WelcomeTitle")
        title.setWordWrap(True)
        lay.addWidget(title)
        steps = [
            ("1", "<b>Choose a region</b> – a whole country, one of its provinces/states, "
                  "or all of them at once."),
            ("2", "<b>Choose the data</b> – the indicator, whether you want "
                  "<i>climatology</i> (statistics per multi-decade period) or a "
                  "<i>time series</i> (one value per year), and the percentiles."),
            ("3", "<b>Tick the variables</b> (climatology only), then click "
                  "<b>Extract data</b> (Ctrl+Enter)."),
        ]
        for num, text in steps:
            row = QHBoxLayout()
            row.setSpacing(12)
            badge = QLabel(num)
            badge.setObjectName("StepNum")
            badge.setFixedSize(26, 26)
            badge.setAlignment(Qt.AlignmentFlag.AlignCenter)
            row.addWidget(badge, 0, Qt.AlignmentFlag.AlignTop)
            lbl = QLabel(text)
            lbl.setObjectName("WelcomeText")
            lbl.setWordWrap(True)
            row.addWidget(lbl, 1)
            lay.addLayout(row)
        lay.addSpacing(6)
        lay.addWidget(muted_label("Results appear here as a sortable table and a chart. "
                                  "Every extraction is kept, so you can compare them."))
        row = QHBoxLayout()
        btn_open = QPushButton("Open a CSV exported earlier…")
        btn_open.clicked.connect(self._open_csv)
        btn_guide = QPushButton("Quick guide")
        btn_guide.clicked.connect(self._show_guide)
        row.addWidget(btn_open)
        row.addWidget(btn_guide)
        row.addStretch(1)
        lay.addLayout(row)
        hl = QHBoxLayout()
        hl.addStretch(1)
        hl.addWidget(box)
        hl.addStretch(1)
        outer.addLayout(hl)
        outer.addStretch(2)
        return page

    # ------------------------------------------------------------------ sidebar logic

    def _load_countries(self) -> None:
        try:
            countries = self.extractor.get_countries()
        except Exception as exc:
            QMessageBox.critical(self, "Cannot read regions",
                                 f"Could not read {self.extractor.relations_file.name}:\n{exc}")
            countries = []
        self.country_combo.blockSignals(True)
        self.country_combo.clear()
        for iso3, name in countries:
            self.country_combo.addItem(f"{name} ({iso3})", iso3)
        self.country_combo.blockSignals(False)
        if self.country_combo.count():
            self.country_combo.setCurrentIndex(0)
            self._on_country_changed()

    def _on_country_changed(self, *_):
        iso3 = self.country_combo.currentData()
        self._regions = self.extractor.get_subnational_regions(iso3) if iso3 else []
        dup = {n for n, c in Counter(n for _, n in self._regions).items() if c > 1}
        self.region_combo.blockSignals(True)
        self.region_combo.clear()
        for code, name in self._regions:
            self.region_combo.addItem(f"{name} ({code})" if name in dup else str(name), str(code))
        self.region_combo.blockSignals(False)
        has = bool(self._regions)
        self.level_seg.set_option_enabled("one", has)
        self.level_seg.set_option_enabled("all", has)
        if not has:
            self.level_seg.set_value("country")
        self._update_level_widgets()
        self._update_summary()

    def _on_level_changed(self, *_):
        self._update_level_widgets()
        self._update_summary()

    def _update_level_widgets(self) -> None:
        level = self.level_seg.value()
        self.region_row_label.setVisible(level == "one")
        self.region_combo.setVisible(level == "one")
        self.all_regions_note.setVisible(level == "all")
        if level == "all":
            country = self.extractor.get_country_name(self.country_combo.currentData() or "")
            n = len(self._regions)
            self.all_regions_note.setText(
                f"All {n} subnational regions of {country} will be extracted into one table.")

    def _on_output_changed(self, *_):
        clim = self.output_seg.value() == "climatology"
        self.temporal_label.setVisible(clim)
        self.temporal_combo.setVisible(clim)
        self.variables_card.setVisible(clim)
        self._update_data_hint()
        self._update_summary()

    def _update_data_hint(self) -> None:
        if self.output_seg.value() == "climatology":
            self.data_hint.setText(TEMPORAL_HINT.get(self.temporal_combo.currentData(), ""))
        else:
            self.data_hint.setText(TIMESERIES_HINT)

    def _on_dataset_changed(self, *_):
        self._refresh_variables()
        self._update_summary()

    def _refresh_variables(self, restore: bool = False) -> None:
        indicator = self.indicator_combo.currentData()
        temporal = self.temporal_combo.currentData()
        self._update_data_hint()
        self.var_picker.set_available(self.extractor.discover_variables(indicator, temporal))
        if restore:
            saved = self.settings.value("variables", [], type=list)
            if saved:
                self.var_picker.set_selected(saved)

    def _collect_request(self) -> Tuple[Optional[dict], str]:
        """(request, "") when ready to extract, else (None, reason)."""
        if not self.extractor.extremes_dir.is_dir():
            return None, "The data folder 'extremesdata' was not found next to the app."
        iso3 = self.country_combo.currentData()
        if not iso3:
            return None, "Choose a country (step 1)."
        country = self.extractor.get_country_name(iso3)
        level = self.level_seg.value()
        if level == "country":
            regions, is_country, region_name = [iso3], True, country
            place = f"<b>{country}</b> – whole country"
        elif level == "one":
            code = self.region_combo.currentData()
            if not code:
                return None, "Choose a subnational region (step 1)."
            region_name = self.extractor.get_region_name(code, False)
            regions, is_country = [str(code)], False
            place = f"<b>{region_name}</b>, {country}"
        else:
            regions = [str(c) for c, _ in self._regions]
            if not regions:
                return None, f"{country} has no subnational regions."
            is_country, region_name = False, ""
            place = f"<b>All {len(regions)} regions</b> of {country}"

        kind = self.output_seg.value()
        indicator = self.indicator_combo.currentData()
        temporal = self.temporal_combo.currentData() if kind == "climatology" else "annual"
        percentiles = [k for k, chip in self.pct_chips.items() if chip.isChecked()]
        variables = self.var_picker.selected() if kind == "climatology" else []
        if not percentiles:
            return None, "Select at least one percentile (step 2)."
        if kind == "climatology" and not variables:
            return None, "Tick at least one variable (step 3)."

        plural = lambda n, word: f"{n} {word}{'' if n == 1 else 's'}"  # noqa: E731
        if kind == "climatology":
            what = f"{indicator} · climatology, {TEMPORAL_SHORT[temporal]}"
            amount = f"{plural(len(variables), 'variable')} × {plural(len(percentiles), 'percentile')}"
        else:
            what = f"{indicator} · annual time series"
            amount = f"{plural(len(percentiles), 'percentile')} × all scenarios"
        return {
            "kind": kind, "indicator": indicator, "temporal": temporal,
            "variables": variables, "percentiles": percentiles,
            "regions": regions, "is_country": is_country,
            "level": "country" if level == "country" else "batch" if level == "all" else "subnational",
            "region_name": region_name, "country_name": country,
            "summary": f"{place}<br><span style='color:{MUTED}'>{what} · {amount}</span>",
        }, ""

    def _update_summary(self, *_):
        if not self._ready:
            return
        request, problem = self._collect_request()
        if request is None:
            self.summary_label.setText(f"<span style='color:{DANGER}'>{problem}</span>")
        else:
            self.summary_label.setText(request["summary"])
        self.extract_btn.setEnabled(request is not None and not self._running)
        self.act_extract.setEnabled(request is not None and not self._running)

    # ------------------------------------------------------------------ extraction

    def _extract(self) -> None:
        if self._running:
            return
        request, problem = self._collect_request()
        if request is None:
            self.statusBar().showMessage(problem, 6000)
            return
        self._request = request
        self.worker = ExtractionWorker(self.extractor, request)
        self.worker.progress.connect(self._on_progress)
        self.worker.result_ready.connect(self._on_worker_result)
        self.worker.failed.connect(self._on_worker_failed)
        self._set_running(True)
        self._t0 = time.perf_counter()
        self.worker.start()

    def _cancel(self) -> None:
        if self.worker and self.worker.isRunning():
            self.worker.cancel()
            self.progress_label.setText("Cancelling…")

    def _set_running(self, running: bool) -> None:
        self._running = running
        self.sidebar_scroll.widget().setEnabled(not running)
        self.progress_box.setVisible(running)
        if running:
            self.progress_bar.setRange(0, 0)
            self.progress_label.setText("Locating files…")
            self.statusBar().showMessage("Extracting…")
        self.extract_btn.setText("Extracting…" if running else "Extract data")
        self._update_summary()

    def _on_progress(self, done: int, total: int) -> None:
        self.progress_bar.setRange(0, total)
        self.progress_bar.setValue(done)
        self.progress_label.setText(f"Reading files… {done:,} / {total:,}")

    def _on_worker_result(self, df: Optional[pd.DataFrame]) -> None:
        elapsed = time.perf_counter() - self._t0
        self._set_running(False)
        r = self._request
        if df is None:
            self.statusBar().showMessage("Extraction cancelled.", 6000)
            return
        if df.empty:
            self.statusBar().showMessage("No data found for this selection.", 8000)
            QMessageBox.information(
                self, "No data found",
                "No values were found for this selection.\n\n"
                "Some variables exist only for certain time resolutions or scenarios, and "
                "a region can be missing from the data files.")
            return
        result = ResultSet(df=df, kind=r["kind"], indicator=r["indicator"],
                           temporal=r["temporal"] if r["kind"] == "climatology" else "",
                           level=r["level"], region_name=r["region_name"],
                           country_name=r["country_name"])
        self._add_result(result)
        msg = f"Extracted {len(df):,} rows in {elapsed:.1f} s."
        if self.extractor.read_errors:
            msg += f"  {len(self.extractor.read_errors)} file(s) could not be read."
            print("Unreadable files:\n  " + "\n  ".join(self.extractor.read_errors))
        self.statusBar().showMessage(msg, 10000)

    def _on_worker_failed(self, message: str) -> None:
        self._set_running(False)
        self.statusBar().showMessage("Extraction failed.", 8000)
        QMessageBox.critical(self, "Extraction failed", message)

    # ------------------------------------------------------------------ results

    def _add_result(self, result: ResultSet) -> None:
        self.results.append(result)
        if len(self.results) > self.MAX_RESULTS:
            self.results.pop(0)
        self._refresh_results(select=len(self.results) - 1)

    def _refresh_results(self, select: Optional[int] = None) -> None:
        self.result_combo.blockSignals(True)
        self.result_combo.clear()
        for i, res in enumerate(self.results, 1):
            self.result_combo.addItem(f"{i}.  {res.title()}")
        if not self.results:
            self.result_combo.addItem("No results yet")
        self.result_combo.blockSignals(False)
        self.result_combo.setEnabled(bool(self.results))
        if self.results:
            idx = len(self.results) - 1 if select is None else select
            self.result_combo.setCurrentIndex(idx)
            self._on_result_selected(idx)
            self.page_stack.setCurrentIndex(1)
        else:
            self.page_stack.setCurrentIndex(0)
        self._update_result_buttons()

    def _current_result(self) -> Optional[ResultSet]:
        i = self.result_combo.currentIndex()
        return self.results[i] if self.results and 0 <= i < len(self.results) else None

    def _on_result_selected(self, index: int) -> None:
        if not (0 <= index < len(self.results)):
            return
        res = self.results[index]
        self.result_combo.setToolTip(res.title())
        self.table_panel.set_result(res)
        self.chart_area.set_result(res)
        self._update_result_buttons()

    def _update_result_buttons(self) -> None:
        has = self._current_result() is not None
        chartable = has and self.chart_area.current_chart() is not None
        for w in (self.btn_remove, self.btn_export, self.act_export):
            w.setEnabled(has)
        self.btn_save_chart.setEnabled(chartable)
        self.act_save_chart.setEnabled(chartable)

    def _remove_result(self) -> None:
        i = self.result_combo.currentIndex()
        if self.results and 0 <= i < len(self.results):
            self.results.pop(i)
            self._refresh_results(select=min(i, len(self.results) - 1) if self.results else None)

    # ------------------------------------------------------------------ files

    def _last_dir(self) -> str:
        d = self.settings.value("last_dir", str(APP_DIR))
        return d if d and Path(d).is_dir() else str(APP_DIR)

    def _remember_dir(self, path: str) -> None:
        self.settings.setValue("last_dir", str(Path(path).parent))

    def _export_table(self) -> None:
        res = self._current_result()
        if res is None:
            return
        df = self.table_panel.current_frame()
        stem = res.file_stem() + ("_wide" if self.table_panel.is_wide() else "")
        path, _ = QFileDialog.getSaveFileName(
            self, "Export table to CSV", str(Path(self._last_dir()) / f"{stem}.csv"),
            "CSV files (*.csv);;All files (*)")
        if not path:
            return
        try:
            df.to_csv(path, index=False)
        except OSError as exc:
            QMessageBox.critical(self, "Export failed", str(exc))
            return
        self._remember_dir(path)
        note = "  (filtered rows only)" if self.table_panel.is_filtered() else ""
        self.statusBar().showMessage(f"Exported {len(df):,} rows to {path}{note}", 10000)

    def _save_chart(self) -> None:
        chart = self.chart_area.current_chart()
        if chart is None:
            return
        path, _ = QFileDialog.getSaveFileName(
            self, "Save chart", str(Path(self._last_dir()) / f"{chart.default_filename()}.png"),
            "PNG image (*.png);;PDF (*.pdf);;SVG (*.svg);;All files (*)")
        if not path:
            return
        try:
            chart.figure.savefig(path, dpi=200, bbox_inches="tight", facecolor="white")
        except Exception as exc:
            QMessageBox.critical(self, "Save failed", str(exc))
            return
        self._remember_dir(path)
        self.statusBar().showMessage(f"Chart saved to {path}", 10000)

    def _open_csv(self) -> None:
        path, _ = QFileDialog.getOpenFileName(
            self, "Open results CSV", self._last_dir(), "CSV files (*.csv);;All files (*)")
        if not path:
            return
        try:
            df = pd.read_csv(path)
        except Exception as exc:
            QMessageBox.critical(self, "Cannot open file", f"Error reading CSV:\n{exc}")
            return
        self._remember_dir(path)
        result = result_from_csv(df, Path(path).name)
        self._add_result(result)
        if result.kind == "table":
            self.statusBar().showMessage(
                f"Opened {Path(path).name} as a plain table (not a recognised result layout).", 10000)
        else:
            self.statusBar().showMessage(f"Opened {Path(path).name} ({len(df):,} rows).", 8000)

    # ------------------------------------------------------------------ settings

    def _restore_settings(self) -> None:
        s = self.settings
        geometry = s.value("geometry")
        if geometry is not None:
            self.restoreGeometry(geometry)
        splitter = s.value("splitter")
        if splitter is not None:
            self.splitter.restoreState(splitter)

        def select_data(combo: QComboBox, value) -> None:
            i = combo.findData(value)
            if i >= 0:
                combo.setCurrentIndex(i)

        select_data(self.country_combo, s.value("country", "PHL"))
        self.level_seg.set_value(s.value("level", "country"))
        if s.value("region"):
            select_data(self.region_combo, s.value("region"))
        select_data(self.indicator_combo, s.value("indicator", "rx1day"))
        self.output_seg.set_value(s.value("output", "climatology"))
        select_data(self.temporal_combo, s.value("temporal", "period"))
        pcts = s.value("percentiles", PERCENTILE_ORDER, type=list)
        for key, chip in self.pct_chips.items():
            chip.setChecked(key in pcts)
        self.table_panel.layout_seg.set_value(s.value("table_layout", "long"))

    def _save_settings(self) -> None:
        s = self.settings
        s.setValue("geometry", self.saveGeometry())
        s.setValue("splitter", self.splitter.saveState())
        s.setValue("country", self.country_combo.currentData())
        s.setValue("level", self.level_seg.value())
        s.setValue("region", self.region_combo.currentData())
        s.setValue("indicator", self.indicator_combo.currentData())
        s.setValue("output", self.output_seg.value())
        s.setValue("temporal", self.temporal_combo.currentData())
        s.setValue("percentiles", [k for k, c in self.pct_chips.items() if c.isChecked()])
        s.setValue("variables", self.var_picker.selected())
        s.setValue("table_layout", self.table_panel.layout_seg.value())

    # ------------------------------------------------------------------ misc

    def _show_guide(self) -> None:
        GuideDialog(self).exec()

    def _open_manual(self) -> None:
        for name in ("CCKP_Extractor_User_Manual.pdf", "CCKP_Extractor_User_Manual.html"):
            path = resource_path("docs", name)
            if path is not None:
                QDesktopServices.openUrl(QUrl.fromLocalFile(str(path)))
                return
        QMessageBox.information(self, "User manual",
                                "The user manual was not found. It is normally in the "
                                "'docs' folder next to the application.")

    def _choose_data_folder(self) -> None:
        path = QFileDialog.getExistingDirectory(
            self, "Choose the folder that contains 'extremesdata'",
            str(self.extractor.base_path))
        if not path:
            return
        folder = Path(path)
        if folder.name.lower() == "extremesdata":
            folder = folder.parent
        if not (folder / "extremesdata").is_dir():
            QMessageBox.warning(
                self, "Not a data folder",
                "That folder does not contain an 'extremesdata' folder.\n\n"
                "Choose the folder where extremesdata.tar was unpacked – the one that "
                "contains the 'extremesdata' folder.")
            return
        self.settings.setValue("data_dir", str(folder))
        country = self.country_combo.currentData()
        self.extractor = CCKPDataExtractor(folder)
        self._load_countries()
        i = self.country_combo.findData(country)
        if i >= 0:
            self.country_combo.setCurrentIndex(i)
        self._refresh_variables()
        self._update_data_status()
        self._update_summary()
        self.statusBar().showMessage("Data folder set.", 6000)

    def _show_about(self) -> None:
        box = QMessageBox(self)
        box.setWindowTitle(f"About {APP_SHORT_NAME}")
        icon = resource_path("assets", "app_icon.png")
        if icon is not None:
            box.setIconPixmap(QPixmap(str(icon)).scaled(
                72, 72, Qt.AspectRatioMode.KeepAspectRatio,
                Qt.TransformationMode.SmoothTransformation))
        box.setTextFormat(Qt.TextFormat.RichText)
        box.setTextInteractionFlags(Qt.TextInteractionFlag.TextBrowserInteraction)
        box.setText(
            f"<h3 style='margin-bottom:2px'>{APP_NAME}</h3>"
            f"<p style='margin-top:0'>Version {APP_VERSION}</p>"
            f"<p>Developed by <b>{APP_AUTHOR}</b><br>"
            f"{html.escape(APP_ORGANISATION)} {html.escape(APP_DEPARTMENT)}<br>"
            f"{html.escape(APP_ADDRESS)}<br>"
            f"E-Mail: <a href='mailto:{APP_EMAIL}'>{APP_EMAIL}</a><br>"
            f"URL: <a href='{APP_URL}'>{APP_URL}</a></p>")
        box.setInformativeText(
            "Extracts extreme-precipitation indicators (rx1day, rx5day, rxmonth) from a "
            "local copy of the CCKP (Climate Change Knowledge Portal) CMIP6 extremes "
            "dataset:<br>"
            "• historical run and SSP1-1.9, SSP1-2.6, SSP2-4.5, SSP3-7.0, SSP5-8.5<br>"
            "• climatology per period (period statistics, annual, seasonal, monthly) "
            "and annual time series<br>"
            "• a country, one subnational region, or all regions of a country")
        box.setStandardButtons(QMessageBox.StandardButton.Ok)
        box.exec()

    def showEvent(self, event) -> None:
        super().showEvent(event)
        if not getattr(self, "_sidebar_fitted", False):
            self._sidebar_fitted = True
            QTimer.singleShot(0, self._fit_sidebar)

    def _fit_sidebar(self) -> None:
        """Never let the sidebar get narrower than its controls (fonts / DPI vary)."""
        inner = self.sidebar_scroll.widget()
        needed = (inner.minimumSizeHint().width()
                  + self.sidebar_scroll.verticalScrollBar().sizeHint().width() + 4)
        self.sidebar.setMinimumWidth(max(340, needed))
        sizes = self.splitter.sizes()
        if sizes and sizes[0] < needed:
            self.splitter.setSizes([needed, max(sum(sizes) - needed, 400)])

    def closeEvent(self, event) -> None:
        if self.worker and self.worker.isRunning():
            self.worker.cancel()
            self.worker.wait(5000)
        self._save_settings()
        event.accept()


# ============================================================================
# ENTRY POINT
# ============================================================================

def _arrow_stylesheet() -> str:
    """Chevron arrows for combo and spin boxes, drawn once into the temp folder."""
    folder = Path(tempfile.gettempdir()) / "cckp_gui_icons_v5"
    try:
        folder.mkdir(parents=True, exist_ok=True)
    except OSError:
        return ""
    shapes = {"down": [(6, 9), (12, 15), (18, 9)], "up": [(6, 15), (12, 9), (18, 15)]}
    paths: Dict[str, str] = {}
    for name, points in shapes.items():
        for suffix, color in (("", "#475569"), ("_off", "#cbd5e1")):
            path = folder / f"chevron_{name}{suffix}.png"
            pix = QPixmap(24, 24)
            pix.fill(Qt.GlobalColor.transparent)
            painter = QPainter(pix)
            painter.setRenderHint(QPainter.RenderHint.Antialiasing)
            pen = QPen(QColor(color), 2.6)
            pen.setCapStyle(Qt.PenCapStyle.RoundCap)
            pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
            painter.setPen(pen)
            painter.drawPolyline(QPolygonF([QPointF(x, y) for x, y in points]))
            painter.end()
            if not pix.save(str(path)):
                return ""
            paths[f"{name}{suffix}"] = path.as_posix()
    return f"""
QComboBox::drop-down {{
    subcontrol-origin: padding; subcontrol-position: center right;
    width: 22px; border: none; background: transparent;
}}
QComboBox::down-arrow {{ image: url("{paths['down']}"); width: 12px; height: 12px; }}
QComboBox::down-arrow:disabled {{ image: url("{paths['down_off']}"); }}
QSpinBox {{ padding-right: 22px; }}
QSpinBox::up-button, QSpinBox::down-button {{
    subcontrol-origin: border; width: 20px; border: none; background: transparent;
}}
QSpinBox::up-button {{ subcontrol-position: top right; margin-top: 2px; }}
QSpinBox::down-button {{ subcontrol-position: bottom right; margin-bottom: 2px; }}
QSpinBox::up-arrow {{ image: url("{paths['up']}"); width: 10px; height: 10px; }}
QSpinBox::down-arrow {{ image: url("{paths['down']}"); width: 10px; height: 10px; }}
QSpinBox::up-arrow:disabled {{ image: url("{paths['up_off']}"); }}
QSpinBox::down-arrow:disabled {{ image: url("{paths['down_off']}"); }}
"""


def create_app(argv: Optional[List[str]] = None) -> QApplication:
    app = QApplication.instance() or QApplication(argv if argv is not None else sys.argv)
    try:  # keep the light theme even when Windows is in dark mode (Qt >= 6.8)
        app.styleHints().setColorScheme(Qt.ColorScheme.Light)
    except AttributeError:
        pass
    app.setStyle("Fusion")
    palette = app.palette()
    palette.setColor(QPalette.ColorRole.Window, QColor("#f4f6f9"))
    palette.setColor(QPalette.ColorRole.Base, QColor("#ffffff"))
    palette.setColor(QPalette.ColorRole.AlternateBase, QColor("#f8fafc"))
    palette.setColor(QPalette.ColorRole.Text, QColor("#1e293b"))
    palette.setColor(QPalette.ColorRole.WindowText, QColor("#1e293b"))
    palette.setColor(QPalette.ColorRole.ButtonText, QColor("#1e293b"))
    palette.setColor(QPalette.ColorRole.Highlight, QColor(PRIMARY))
    palette.setColor(QPalette.ColorRole.HighlightedText, QColor("#ffffff"))
    app.setPalette(palette)
    app.setStyleSheet(APP_STYLE + _arrow_stylesheet())
    app.setApplicationName(APP_SHORT_NAME)
    app.setApplicationVersion(APP_VERSION)
    icon = resource_path("assets", "app_icon.ico") or resource_path("assets", "app_icon.png")
    if icon is not None:
        app.setWindowIcon(QIcon(str(icon)))
    return app


def _install_error_dialog() -> None:
    """Show unexpected errors in a dialog instead of letting PyQt abort the app."""
    showing = []

    def hook(exc_type, exc, tb):
        text = "".join(traceback.format_exception(exc_type, exc, tb))
        if sys.__stderr__ is not None:
            sys.__stderr__.write(text)
        if QApplication.instance() is None or showing:
            return
        showing.append(True)
        try:
            box = QMessageBox(QMessageBox.Icon.Critical, "Unexpected error",
                              f"{exc_type.__name__}: {exc}\n\nThe app is still running; the "
                              f"last action may not have completed.")
            box.setDetailedText(text)
            box.exec()
        finally:
            showing.clear()

    sys.excepthook = hook


def main() -> None:
    _install_error_dialog()
    if sys.platform == "win32":   # own taskbar entry/icon instead of python.exe's
        try:
            import ctypes
            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(
                f"NipponKoei.CCKPExtractor.{APP_VERSION}")
        except Exception:
            pass
    app = create_app()
    window = CCKPMainWindow()
    window.show()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
