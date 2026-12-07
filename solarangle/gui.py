from pathlib import Path
from threading import Event

import pandas as pd
import pyqtgraph as pg
from pyqtgraph.exporters import ImageExporter
from PySide6.QtCore import QBuffer, QDate, QIODevice, Qt, QThread, QTimer, Signal, Slot
from PySide6.QtGui import QKeySequence
from PySide6.QtWidgets import (
    QAbstractItemView,
    QFileDialog,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QMainWindow,
    QMessageBox,
    QProgressBar,
    QTableWidget,
    QTableWidgetItem,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from .analysis import Cancelled, run
from .exporting import comparison_frame, export_bundle, near_frame
from .gui_settings import SettingsPane, action, calendar_field, label
from .persistence import open_project, save_project
from .style import STYLE
from .visualization import (
    GRID,
    MUTED,
    AzimuthAxis,
    OrientationDiagram,
    comparison_plot,
    heatmap_plot,
    monthly_plot,
    placeholder,
    plot_widget,
    solar_path,
)

ASSUMPTIONS = (
    "Fixed, monofacial, unshaded panels. Azimuth runs clockwise from geographic north. "
    "Tilt is measured from horizontal. The best grid result has no continuous-global-optimum guarantee.\n\n"
    "Clear-sky results represent theoretical potential with climatological turbidity. Weather mode "
    "uses supplied GHI, DNI and DHI on matching intervals. Missing measurements are excluded without "
    "infilling. Select the CSV time step and enter explicit UTC offsets.\n\n"
    "Plane-of-array irradiance includes direct beam, isotropic sky diffuse and ground reflection. "
    "Estimated electricity equals irradiation × panel area × efficiency × (1 − losses). "
    "Actual generation depends on weather, shading, temperature and equipment behavior.\n\n"
    "The annual objective uses all selected dates. Monthly and seasonal objectives use each matching "
    "local month in the range. Calendar charts show the full date range at the selected orientation."
)


class Worker(QThread):
    progress = Signal(int, str)
    success = Signal(object)
    failure = Signal(str)
    cancelled = Signal()

    def __init__(self, operation, parent):
        super().__init__(parent)
        self.operation = operation
        self.stop_requested = Event()

    def check_cancel(self):
        if self.stop_requested.is_set():
            raise Cancelled

    def run(self):
        try:
            self.success.emit(self.operation(self.check_cancel, self.progress.emit))
        except Cancelled:
            self.cancelled.emit()
        except Exception as error:
            self.failure.emit(str(error) or type(error).__name__)


def table_widget():
    table = QTableWidget()
    table.setAlternatingRowColors(True)
    table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
    table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
    table.verticalHeader().setVisible(False)
    table.verticalHeader().setDefaultSectionSize(24)
    table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
    return table


def fill_table(table, headings, rows):
    table.setColumnCount(len(headings))
    table.setHorizontalHeaderLabels(headings)
    table.setRowCount(len(rows))
    for row_index, row in enumerate(rows):
        for column, value in enumerate(row):
            item = QTableWidgetItem(str(value))
            table.setItem(row_index, column, item)


def png_bytes(image):
    buffer = QBuffer()
    buffer.open(QIODevice.OpenModeFlag.WriteOnly)
    if not image.save(buffer, "PNG"):
        raise ValueError("Could not encode chart as PNG.")
    return bytes(buffer.data())


class MainWindow(QMainWindow):
    analysis_ready = Signal(object)
    operation_failed = Signal(str)
    export_ready = Signal(object)

    def __init__(self):
        super().__init__()
        pg.setConfigOptions(useOpenGL=False)
        self.setWindowTitle("SolarAngle | Fixed-panel energy optimizer")
        self.setMinimumSize(1010, 665)
        self.resize(1240, 820)
        self.setStyleSheet(STYLE)
        self.result = None
        self.project_path = None
        self.thread = None
        self.closing = False
        self.stale = True
        shell = QWidget()
        shell.setObjectName("shell")
        self.setCentralWidget(shell)
        base = QVBoxLayout(shell)
        base.setContentsMargins(0, 0, 0, 0)
        base.setSpacing(0)
        base.addWidget(self.header())

        body = QHBoxLayout()
        body.setContentsMargins(0, 0, 15, 0)
        body.setSpacing(14)
        self.settings = SettingsPane()
        self.settings.setFixedWidth(326)
        self.settings.changed.connect(self.invalidate)
        body.addWidget(self.settings)
        body.addWidget(self.workspace(), 1)
        base.addLayout(body, 1)
        base.addWidget(self.footer())
        self.invalidate()

    def header(self):
        header = QWidget()
        header.setObjectName("header")
        layout = QHBoxLayout(header)
        layout.setContentsMargins(20, 10, 17, 10)
        layout.setSpacing(8)
        mark = label("☀", "mark")
        mark.setStyleSheet("color: #f0ad55;")
        layout.addWidget(mark)
        brand = QVBoxLayout()
        brand.setSpacing(0)
        brand.addWidget(label("SolarAngle", "brand"))
        brand.addWidget(label("Fixed-panel energy optimizer", "subtitle"))
        layout.addLayout(brand)
        layout.addStretch(1)
        self.open_button = action("Open project")
        self.open_button.setShortcut(QKeySequence.StandardKey.Open)
        self.open_button.clicked.connect(self.open_dialog)
        self.save_button = action("Save project")
        self.save_button.setShortcut(QKeySequence.StandardKey.Save)
        self.save_button.clicked.connect(self.save_dialog)
        self.export_button = action("Export results")
        self.export_button.clicked.connect(self.export_dialog)
        for button in (self.open_button, self.save_button, self.export_button):
            layout.addWidget(button)
        return header

    def workspace(self):
        workspace = QWidget()
        layout = QVBoxLayout(workspace)
        layout.setContentsMargins(0, 12, 0, 9)
        layout.setSpacing(9)
        title_row = QHBoxLayout()
        title_row.addWidget(label("Orientation analysis", "pageTitle"))
        title_row.addStretch(1)
        self.source = label("", "source")
        title_row.addWidget(self.source)
        info = action("Model assumptions")
        info.clicked.connect(
            lambda: QMessageBox.information(self, "SolarAngle model assumptions", ASSUMPTIONS)
        )
        title_row.addWidget(info)
        layout.addLayout(title_row)
        metrics = QGridLayout()
        metrics.setSpacing(8)
        self.metrics = []
        for column, title in enumerate(
            (
                "Best tilt / azimuth",
                "Objective irradiation",
                "Estimated electricity",
                "vs. horizontal",
            )
        ):
            card = QFrame()
            card.setObjectName("metric")
            group = QVBoxLayout(card)
            group.setContentsMargins(10, 7, 10, 7)
            group.setSpacing(2)
            group.addWidget(label(title, "metricTitle"))
            value = label("—", "metricValue")
            group.addWidget(value)
            self.metrics.append(value)
            metrics.addWidget(card, 0, column)
            metrics.setColumnStretch(column, 1)
        layout.addLayout(metrics)
        self.summary = label("", "notice")
        self.summary.setWordWrap(True)
        layout.addWidget(self.summary)
        card = QWidget()
        card.setObjectName("workspaceCard")
        card_layout = QVBoxLayout(card)
        card_layout.setContentsMargins(9, 8, 9, 8)
        self.tabs = QTabWidget()
        self.tabs.setUsesScrollButtons(False)
        card_layout.addWidget(self.tabs)
        self.solar_tab()
        self.monthly_tab()
        self.heatmap_tab()
        self.comparison_tab()
        self.tabs.currentChanged.connect(self.layout_heatmap_legend)
        layout.addWidget(card, 1)
        self.warning = label("", "warning")
        self.warning.setWordWrap(True)
        self.warning.setTextFormat(Qt.TextFormat.PlainText)
        self.warning.setVisible(False)
        layout.addWidget(self.warning)
        return workspace

    def page(self, name):
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(7, 8, 7, 3)
        layout.setSpacing(7)
        self.tabs.addTab(page, name)
        return layout

    def solar_tab(self):
        layout = self.page("Solar path")
        tools = QHBoxLayout()
        tools.addWidget(label("Local date", "sectionTitle"))
        self.solar_day = calendar_field()
        self.solar_day.setAccessibleName("Solar path date")
        self.solar_day.dateChanged.connect(self.update_solar)
        self.solar_day.setEnabled(False)
        tools.addWidget(self.solar_day)
        tools.addStretch(1)
        layout.addLayout(tools)
        layout.addWidget(
            label(
                "Horizon at the rim, zenith at the center. Hover a point for angles and local time.",
                "hint",
            )
        )
        figures = QHBoxLayout()
        self.solar_plot = plot_widget()
        self.solar_plot.setAccessibleName("Interactive solar path")
        solar_path(self.solar_plot)
        figures.addWidget(self.solar_plot, 3)
        divider = QFrame()
        divider.setFrameShape(QFrame.Shape.VLine)
        divider.setStyleSheet("color: #dbe5e8;")
        figures.addWidget(divider)
        orientation = QVBoxLayout()
        orientation.addWidget(label("Panel orientation", "sectionTitle"))
        self.diagram = OrientationDiagram()
        orientation.addWidget(self.diagram, 1)
        figures.addLayout(orientation, 2)
        layout.addLayout(figures, 1)

    def monthly_tab(self):
        layout = self.page("Monthly energy")
        layout.addWidget(label("Estimated electricity by local calendar month", "sectionTitle"))
        self.monthly = plot_widget(left="Electricity (kWh)")
        self.monthly.setAccessibleName("Monthly electricity comparisons")
        placeholder(self.monthly, "Run optimization to see monthly estimates")
        layout.addWidget(self.monthly, 1)
        legend = QLabel(
            '<span style="color:#107a70">■</span> Best evaluated &nbsp;&nbsp; '
            '<span style="color:#7898a2">■</span> Horizontal &nbsp;&nbsp; '
            "Weather gaps are excluded. Months with no daylight data have no estimate."
        )
        legend.setObjectName("hint")
        legend.setWordWrap(True)
        layout.addWidget(legend)

    def heatmap_tab(self):
        layout = self.page("Orientation search")
        self.search_description = label("Coarse grid and near-optimal orientations", "sectionTitle")
        layout.addWidget(self.search_description)
        self.heatmap = plot_widget(AzimuthAxis(orientation="bottom"), "Tilt (°)")
        self.heatmap.setLabel("bottom", "Azimuth clockwise from north")
        self.heatmap.setAccessibleName("Tilt and azimuth objective heatmap")
        self.colorbar = pg.ColorBarItem(
            colorMap=pg.ColorMap([0, 0.35, 0.68, 1], ["#22415b", "#287a80", "#a9c49b", "#f3bb59"]),
            interactive=False,
            label="kWh/m²",
            width=18,
        )
        self.colorbar.setMinimumWidth(90)
        self.colorbar.axis.setTextPen(MUTED)
        self.colorbar.axis.setPen(GRID)
        self.colorbar.getAxis("left").setLabel("kWh/m²", color=MUTED)
        self.colorbar.setImageItem([], insert_in=self.heatmap.getPlotItem())
        self.colorbar.hide()
        placeholder(self.heatmap, "Run optimization to see orientation sensitivity")
        layout.addWidget(self.heatmap, 6)
        self.near_note = label(
            "The dot marks the best evaluated orientation. Color shows coarse-grid irradiation.",
            "hint",
        )
        self.near_note.setWordWrap(True)
        layout.addWidget(self.near_note)
        self.near_table = table_widget()
        self.near_table.setMinimumHeight(78)
        fill_table(self.near_table, ("Tilt", "Azimuth", "Irradiation", "% of best"), [])
        layout.addWidget(self.near_table, 3)

    def layout_heatmap_legend(self, index):
        if index == 2 and self.result is not None:
            self.colorbar.axis.setWidth(50)
            self.colorbar.layout.setColumnFixedWidth(2, 50)
            self.colorbar.layout.invalidate()
            self.colorbar.layout.activate()

    def comparison_tab(self):
        layout = self.page("Compare panels")
        layout.addWidget(label("Electricity across evaluated orientations", "sectionTitle"))
        self.comparison = plot_widget(left="Objective electricity (kWh)")
        self.comparison.setAccessibleName("Orientation energy comparison")
        placeholder(self.comparison, "Run optimization to compare the baselines")
        layout.addWidget(self.comparison, 6)
        self.comparison_table = table_widget()
        self.comparison_table.setMinimumHeight(85)
        fill_table(
            self.comparison_table,
            ("Configuration", "Tilt", "Azimuth", "Irradiation", "Electricity", "Bounds"),
            [],
        )
        layout.addWidget(self.comparison_table, 4)

    def footer(self):
        footer = QWidget()
        layout = QHBoxLayout(footer)
        layout.setContentsMargins(17, 5, 16, 10)
        status = QVBoxLayout()
        status.setSpacing(4)
        self.status = label("Ready", "hint")
        self.status.setTextFormat(Qt.TextFormat.PlainText)
        self.status.setWordWrap(True)
        status.addWidget(self.status)
        self.progress = QProgressBar()
        self.progress.setTextVisible(False)
        self.progress.setAccessibleName("Operation progress")
        status.addWidget(self.progress)
        layout.addLayout(status, 1)
        self.cancel = action("Cancel")
        self.cancel.clicked.connect(self.request_cancel)
        self.cancel.setEnabled(False)
        layout.addWidget(self.cancel)
        self.run_button = action("Run optimization", "primary")
        self.run_button.clicked.connect(self.start_analysis)
        layout.addWidget(self.run_button)
        return footer

    def invalidate(self):
        self.stale = True
        self.export_button.setEnabled(False)
        if self.result is not None:
            self.summary.setText("Inputs changed. Displayed charts are from the previous analysis.")
            self.source.setText("Previous analysis")
        else:
            self.source.setText(
                "Weather observations" if self.settings.weather_path else "Clear-sky model"
            )
            self.summary.setText(
                "Review the inputs, then run optimization to estimate electricity and compare orientations."
            )

    def set_busy(self, busy):
        for widget in (self.settings, self.open_button, self.save_button, self.run_button):
            widget.setEnabled(not busy)
        self.cancel.setEnabled(busy)
        self.export_button.setEnabled(not busy and self.result is not None and not self.stale)
        if busy:
            self.progress.setValue(0)

    def start_operation(self, operation, on_success):
        self.set_busy(True)
        self.thread = Worker(operation, self)
        self.thread.progress.connect(self.on_progress)
        self.thread.success.connect(on_success)
        self.thread.failure.connect(self.on_failure)
        self.thread.cancelled.connect(self.on_cancelled)
        self.thread.finished.connect(self.operation_finished)
        self.thread.start()

    @Slot(int, str)
    def on_progress(self, value, message):
        self.progress.setValue(value)
        self.status.setText(message)

    @Slot()
    def on_cancelled(self):
        self.status.setText("Operation canceled")

    @Slot()
    def operation_finished(self):
        thread, self.thread = self.thread, None
        thread.wait()
        thread.deleteLater()
        self.set_busy(False)
        if self.closing:
            QTimer.singleShot(0, self.close)

    @Slot(str)
    def on_failure(self, error):
        self.status.setText(f"Could not complete the operation. {error}")
        self.operation_failed.emit(error)

    def request_cancel(self):
        if self.thread is not None:
            self.thread.stop_requested.set()
            self.cancel.setEnabled(False)
            self.status.setText("Cancel requested")

    def start_analysis(self):
        try:
            project = self.settings.project()
        except ValueError as error:
            self.on_failure(str(error))
            return
        self.start_operation(
            lambda check, progress: run(project, check, progress), self.display_result
        )

    @Slot(object)
    def display_result(self, result):
        self.result = result
        self.stale = False
        best = result.search.best
        azimuth = f"{best.orientation.azimuth:g}°" if best.orientation.tilt else "any"
        texts = (
            f"{best.orientation.tilt:g}° / {azimuth}",
            f"{best.irradiation:,.1f} kWh/m²",
            f"{result.electricity:,.1f} kWh",
            f"{result.improvement:+.1f}%" if result.improvement is not None else "—",
        )
        for field, text in zip(self.metrics, texts):
            field.setText(text)
        self.source.setText(result.prepared.irradiance.source)
        objective = result.project.objective
        objective = "Annual / full date range" if objective == "annual" else objective
        self.summary.setText(
            f"{objective} objective · {result.search.count:,} orientations evaluated · "
            "Fixed, unshaded panels · Estimates can differ from actual generation"
        )
        warnings = list(result.warnings)
        self.warning.setText("  ".join(warnings))
        self.warning.setVisible(bool(warnings))
        project = result.project
        self.solar_day.blockSignals(True)
        self.solar_day.setDateRange(QDate(project.start), QDate(project.end))
        self.solar_day.setDate(QDate(project.start + (project.end - project.start) // 2))
        self.solar_day.blockSignals(False)
        self.solar_day.setEnabled(True)
        self.update_solar()
        self.diagram.set_orientation(best.orientation)
        monthly_plot(self.monthly, result)
        heatmap_plot(self.heatmap, result, self.colorbar)
        self.layout_heatmap_legend(self.tabs.currentIndex())
        comparison_plot(self.comparison, result)
        self.search_description.setText(
            f"Objective irradiation · {result.search.count:,} orientations evaluated"
        )
        self.near_note.setText(
            f"{result.search.near_count:,} reached 99% of best. Representative entries below. "
            "The dot marks the best evaluated orientation."
        )
        fill_table(
            self.near_table,
            ("Tilt", "Azimuth", "kWh/m²", "% of best"),
            [
                (
                    f"{row.tilt_deg:g}°",
                    f"{row.azimuth_deg:g}°",
                    f"{row.objective_poa_kwh_m2:,.2f}",
                    f"{row.percent_of_best:.2f}%",
                )
                for row in near_frame(result).itertuples()
            ],
        )
        fill_table(
            self.comparison_table,
            ("Configuration", "Tilt", "Azimuth", "kWh/m²", "kWh", "Bounds"),
            [
                (
                    row.configuration,
                    f"{row.tilt_deg:g}°",
                    f"{row.azimuth_deg:g}°",
                    f"{row.objective_poa_kwh_m2:,.2f}",
                    f"{row.objective_electricity_kwh:,.2f}",
                    "Inside" if row.within_bounds else "Outside",
                )
                for row in comparison_frame(result).itertuples()
            ],
        )
        self.analysis_ready.emit(result)

    def update_solar(self):
        if self.result is not None:
            solar_path(self.solar_plot, self.result, pd.Timestamp(self.solar_day.date().toPython()))

    def load_path(self, path):
        project = open_project(path)
        self.settings.set_project(project)
        self.project_path = Path(path)
        self.status.setText(f"Opened {self.project_path.name}")

    def open_dialog(self):
        path, _ = QFileDialog.getOpenFileName(
            self, "Open SolarAngle project", "", "SolarAngle JSON (*.json)"
        )
        if path:
            try:
                self.load_path(path)
            except (OSError, ValueError) as error:
                self.on_failure(str(error))

    def save_path(self, path):
        save_project(path, self.settings.project())
        self.project_path = Path(path)
        self.status.setText(f"Saved {self.project_path.name}")

    def save_dialog(self):
        path, _ = QFileDialog.getSaveFileName(
            self,
            "Save SolarAngle project",
            str(self.project_path or "SolarAngle.json"),
            "SolarAngle JSON (*.json)",
        )
        if path:
            try:
                self.save_path(path if path.lower().endswith(".json") else path + ".json")
            except (OSError, ValueError) as error:
                self.on_failure(str(error))

    def capture_charts(self):
        images = {}
        original = self.tabs.currentIndex()
        self.setUpdatesEnabled(False)
        try:
            for index, (name, plot) in enumerate(
                (
                    ("solar_path", self.solar_plot),
                    ("monthly", self.monthly),
                    ("heatmap", self.heatmap),
                    ("comparison", self.comparison),
                )
            ):
                self.tabs.setCurrentIndex(index)
                self.tabs.currentWidget().layout().activate()
                exporter = ImageExporter(plot.getPlotItem())
                exporter.parameters()["width"] = 1200
                images[name] = png_bytes(exporter.export(toBytes=True))
                if not index:
                    images["orientation"] = png_bytes(self.diagram.grab())
        finally:
            self.tabs.setCurrentIndex(original)
            self.setUpdatesEnabled(True)
        return images

    def start_export(self, parent):
        if self.result is None or self.stale or self.thread is not None:
            return
        try:
            images = self.capture_charts()
        except (RuntimeError, ValueError) as error:
            self.on_failure(str(error))
            return
        day = self.solar_day.date().toPython()
        result = self.result
        self.start_operation(
            lambda check, progress: export_bundle(parent, result, images, day, check, progress),
            self.finished_export,
        )

    @Slot(object)
    def finished_export(self, path):
        self.status.setText(f"Exported results to {path}")
        self.export_ready.emit(path)

    def export_dialog(self):
        parent = QFileDialog.getExistingDirectory(self, "Choose a folder for the report bundle")
        if parent:
            self.start_export(parent)

    def closeEvent(self, event):
        if self.thread is not None:
            self.closing = True
            self.request_cancel()
            event.ignore()
        else:
            event.accept()
