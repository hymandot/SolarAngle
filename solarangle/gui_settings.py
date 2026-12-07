from pathlib import Path
from zoneinfo import available_timezones

from PySide6.QtCore import QDate, Qt, Signal
from PySide6.QtWidgets import (
    QComboBox,
    QDateEdit,
    QDoubleSpinBox,
    QFileDialog,
    QFormLayout,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from .config import MONTHS, SEASONS, STEPS, Bounds, Orientation, Panel, Project, Site


def label(text, style=""):
    widget = QLabel(text)
    if style:
        widget.setObjectName(style)
    return widget


def number(low, high, decimals, suffix=""):
    field = QDoubleSpinBox()
    field.setRange(low, high)
    field.setDecimals(decimals)
    field.setSuffix(suffix)
    field.setKeyboardTracking(False)
    return field


def action(text, style=""):
    button = QPushButton(text)
    if style:
        button.setObjectName(style)
    button.setCursor(Qt.CursorShape.PointingHandCursor)
    return button


def field_row(*fields):
    widget = QWidget()
    layout = QHBoxLayout(widget)
    layout.setContentsMargins(0, 0, 0, 0)
    layout.setSpacing(6)
    for field in fields:
        layout.addWidget(field)
    return widget


def calendar_field():
    field = QDateEdit(calendarPopup=True)
    field.setDisplayFormat("yyyy-MM-dd")
    field.setDateRange(QDate(1900, 1, 1), QDate(2100, 12, 31))
    field.setKeyboardTracking(False)
    return field


class SettingsPane(QScrollArea):
    changed = Signal()

    def __init__(self):
        super().__init__()
        self.setWidgetResizable(True)
        self.setFrameShape(QFrame.Shape.NoFrame)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setMinimumWidth(316)
        self.setMaximumWidth(375)
        self.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Expanding)
        content = QWidget()
        content.setObjectName("settings")
        self.setWidget(content)
        self.layout = QVBoxLayout(content)
        self.layout.setContentsMargins(15, 11, 15, 15)
        self.layout.setSpacing(13)
        location = self.section("Location")
        self.latitude = number(-90, 90, 5, "°")
        self.longitude = number(-180, 180, 5, "°")
        self.altitude = number(-500, 9000, 1, " m")
        self.zone = QComboBox()
        self.zone.setEditable(True)
        self.zone.setInsertPolicy(QComboBox.InsertPolicy.NoInsert)
        self.zone.addItems(sorted(available_timezones()))
        self.zone.setSizeAdjustPolicy(
            QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon
        )
        self.zone.setMinimumContentsLength(12)
        self.zone.completer().setCaseSensitivity(Qt.CaseSensitivity.CaseInsensitive)
        location.addRow("Latitude", self.latitude)
        location.addRow("Longitude", self.longitude)
        location.addRow("Altitude", self.altitude)
        location.addRow("Timezone", self.zone)

        model = self.section("Analysis period")
        self.start, self.end = calendar_field(), calendar_field()
        self.interval = QComboBox()
        for step in STEPS:
            self.interval.addItem(f"{step} minutes", step)
        self.objective = QComboBox()
        self.objective.addItem("Annual / full date range", "annual")
        for season in SEASONS:
            self.objective.addItem(f"Season · {season}", season)
        for month in MONTHS:
            self.objective.addItem(f"Month · {month}", month)
        self.weather = QLineEdit()
        self.weather.setPlaceholderText("Clear sky")
        self.weather.setReadOnly(True)
        self.weather_path = None
        import_button = action("CSV…")
        import_button.clicked.connect(self.choose_weather)
        self.clear_weather = action("×")
        self.clear_weather.setFixedWidth(28)
        self.clear_weather.setToolTip("Use the clear-sky model")
        self.clear_weather.clicked.connect(lambda: self.set_weather(None))
        model.addRow("Start date", self.start)
        model.addRow("End date", self.end)
        model.addRow("Time step", self.interval)
        model.addRow("Objective", self.objective)
        model.addRow("Irradiance", field_row(self.weather, import_button, self.clear_weather))

        panel = self.section("Panel & system")
        self.area = number(0.01, 1_000_000, 2, " m²")
        self.efficiency = number(0.1, 100, 2, " %")
        self.losses = number(0, 100, 2, " %")
        self.albedo = number(0, 1, 3)
        panel.addRow("Panel area", self.area)
        panel.addRow("Efficiency", self.efficiency)
        panel.addRow("System losses", self.losses)
        panel.addRow("Ground albedo", self.albedo)

        search = self.section("Orientation bounds")
        self.tilt_min, self.tilt_max = number(0, 90, 2, "°"), number(0, 90, 2, "°")
        self.az_start, self.az_end = number(0, 360, 2, "°"), number(0, 360, 2, "°")
        self.tilt_min.setAccessibleName("Minimum tilt")
        self.tilt_max.setAccessibleName("Maximum tilt")
        self.az_start.setAccessibleName("Azimuth start")
        self.az_end.setAccessibleName("Azimuth end")
        search.addRow("Tilt min / max", field_row(self.tilt_min, self.tilt_max))
        search.addRow("Azimuth arc", field_row(self.az_start, self.az_end))
        arc = label("Clockwise from geographic north. 350°–10° crosses north.", "hint")
        arc.setWordWrap(True)
        search.addRow(arc)

        custom = self.section("Custom comparisons")
        self.custom_rows = QVBoxLayout()
        self.custom_rows.setSpacing(6)
        list_widget = QWidget()
        list_widget.setLayout(self.custom_rows)
        custom.addRow(label("Tilt / azimuth", "hint"))
        custom.addRow(list_widget)
        self.add = action("+ Add orientation")
        self.add.clicked.connect(lambda: self.add_custom(Orientation()))
        custom.addRow(self.add)
        self.custom = []
        self.layout.addStretch(1)

        for field in (
            self.latitude,
            self.longitude,
            self.altitude,
            self.area,
            self.efficiency,
            self.losses,
            self.albedo,
            self.tilt_min,
            self.tilt_max,
            self.az_start,
            self.az_end,
        ):
            field.valueChanged.connect(self.changed)
        self.zone.currentTextChanged.connect(self.changed)
        self.start.dateChanged.connect(self.changed)
        self.end.dateChanged.connect(self.changed)
        self.interval.currentIndexChanged.connect(self.changed)
        self.objective.currentIndexChanged.connect(self.changed)
        self.set_project(Project())

    def section(self, title):
        card = QFrame()
        card.setObjectName("sidebarCard")
        layout = QVBoxLayout(card)
        layout.setContentsMargins(11, 10, 11, 11)
        layout.setSpacing(8)
        layout.addWidget(label(title, "sectionTitle"))
        form = QFormLayout()
        form.setFieldGrowthPolicy(QFormLayout.FieldGrowthPolicy.AllNonFixedFieldsGrow)
        form.setHorizontalSpacing(8)
        form.setVerticalSpacing(6)
        layout.addLayout(form)
        self.layout.addWidget(card)
        return form

    def choose_weather(self):
        path, _ = QFileDialog.getOpenFileName(
            self, "Import irradiance observations", "", "CSV (*.csv)"
        )
        if path:
            self.set_weather(Path(path))

    def set_weather(self, path):
        self.weather_path = path
        self.weather.setText(path.name if path else "")
        self.weather.setToolTip(str(path) if path else "Offline Ineichen clear-sky model")
        self.clear_weather.setEnabled(path is not None)
        self.changed.emit()

    def add_custom(self, orientation):
        if len(self.custom) >= 12:
            return
        tilt, azimuth = number(0, 90, 2, "°"), number(0, 360, 2, "°")
        tilt.setAccessibleName("Custom tilt")
        azimuth.setAccessibleName("Custom azimuth")
        tilt.setValue(orientation.tilt)
        azimuth.setValue(orientation.azimuth)
        remove = action("×")
        remove.setFixedWidth(28)
        remove.setToolTip("Remove comparison orientation")
        row = field_row(tilt, azimuth, remove)
        entry = (row, tilt, azimuth)
        self.custom.append(entry)
        self.custom_rows.addWidget(row)
        remove.clicked.connect(lambda: self.remove_custom(entry))
        tilt.valueChanged.connect(self.changed)
        azimuth.valueChanged.connect(self.changed)
        self.add.setEnabled(len(self.custom) < 12)
        self.changed.emit()

    def remove_custom(self, entry):
        self.custom.remove(entry)
        self.custom_rows.removeWidget(entry[0])
        entry[0].hide()
        entry[0].deleteLater()
        self.add.setEnabled(True)
        self.changed.emit()

    def set_project(self, project):
        previous = self.blockSignals(True)
        site, panel, bounds = project.site, project.panel, project.bounds
        for field, value in (
            (self.latitude, site.latitude),
            (self.longitude, site.longitude),
            (self.altitude, site.altitude),
            (self.area, panel.area),
            (self.efficiency, panel.efficiency * 100),
            (self.losses, panel.losses * 100),
            (self.albedo, panel.albedo),
            (self.tilt_min, bounds.tilt_min),
            (self.tilt_max, bounds.tilt_max),
            (self.az_start, bounds.azimuth_start),
            (self.az_end, bounds.azimuth_end),
        ):
            field.setValue(value)
        self.zone.setCurrentText(site.timezone)
        self.start.setDate(QDate(project.start))
        self.end.setDate(QDate(project.end))
        self.interval.setCurrentIndex(self.interval.findData(project.step_minutes))
        self.objective.setCurrentIndex(self.objective.findData(project.objective))
        self.set_weather(project.weather_path)
        for entry in self.custom.copy():
            self.remove_custom(entry)
        for orientation in project.custom:
            self.add_custom(orientation)
        self.blockSignals(previous)
        self.changed.emit()

    def project(self):
        return Project(
            site=Site(
                self.latitude.value(),
                self.longitude.value(),
                self.altitude.value(),
                self.zone.currentText().strip(),
            ),
            panel=Panel(
                self.area.value(),
                self.efficiency.value() / 100,
                self.losses.value() / 100,
                self.albedo.value(),
            ),
            start=self.start.date().toPython(),
            end=self.end.date().toPython(),
            step_minutes=self.interval.currentData(),
            objective=self.objective.currentData(),
            bounds=Bounds(
                self.tilt_min.value(),
                self.tilt_max.value(),
                self.az_start.value(),
                self.az_end.value(),
            ),
            custom=tuple(
                Orientation(tilt.value(), azimuth.value()) for _, tilt, azimuth in self.custom
            ),
            weather_path=self.weather_path,
        )
