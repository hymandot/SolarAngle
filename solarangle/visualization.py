from math import cos, radians, sin

import numpy as np
import pyqtgraph as pg
from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QFont, QPainter, QPen
from PySide6.QtWidgets import QFrame

from .energy import electric_energy
from .geometry import incidence_angle

INK = "#162c39"
MUTED = "#536773"
GRID = "#dbe5e8"
PAPER = "#ffffff"
TEAL = "#107a70"
GOLD = "#ce8324"
BASE = "#8ea7b0"


def plot_widget(bottom=None, left=""):
    axes = {"bottom": bottom} if bottom is not None else None
    plot = pg.PlotWidget(background=PAPER, axisItems=axes)
    plot.setMinimumHeight(245)
    plot.setLabel("left", left, color=MUTED)
    plot.showGrid(x=False, y=True, alpha=0.16)
    for position in ("left", "bottom"):
        axis = plot.getAxis(position)
        axis.setPen(GRID)
        axis.setTextPen(MUTED)
    return plot


def placeholder(plot, message):
    plot.clear()
    text = pg.TextItem(message, color=MUTED, anchor=(0.5, 0.5))
    plot.addItem(text, ignoreBounds=True)
    text.setPos(0.5, 0.5)
    plot.setRange(xRange=(0, 1), yRange=(0, 1), padding=0)


class AzimuthAxis(pg.AxisItem):
    def tickStrings(self, values, scale, spacing):
        return [f"{value % 360:g}°" for value in values]


def solar_path(plot, result=None, day=None):
    plot.clear()
    plot.hideAxis("left")
    plot.hideAxis("bottom")
    plot.setAspectLocked(True)
    plot.setRange(xRange=(-1.22, 1.22), yRange=(-1.20, 1.20), padding=0)
    angle = np.linspace(0, 2 * np.pi, 181)
    for radius in (1, 2 / 3, 1 / 3):
        plot.plot(radius * np.sin(angle), radius * np.cos(angle), pen=pg.mkPen(GRID, width=1))
    plot.plot([-1, 1], [0, 0], pen=GRID)
    plot.plot([0, 0], [-1, 1], pen=GRID)
    for text, x, y in (("N", 0, 1.12), ("S", 0, -1.12), ("E", 1.12, 0), ("W", -1.12, 0)):
        label = pg.TextItem(text, color=INK, anchor=(0.5, 0.5))
        plot.addItem(label, ignoreBounds=True)
        label.setPos(x, y)
    if result is None:
        return
    prepared = result.prepared
    solar = prepared.solar
    selected = (prepared.grid.days == day) & (solar.elevation > 0)
    if not selected.any():
        label = pg.TextItem("No sun above the horizon", color=MUTED, anchor=(0.5, 0.5))
        plot.addItem(label, ignoreBounds=True)
        return
    radius = (90 - solar.elevation[selected]) / 90
    azimuth = np.deg2rad(solar.azimuth[selected])
    east, north = radius * np.sin(azimuth), radius * np.cos(azimuth)
    indices = np.flatnonzero(selected)
    for part in np.split(np.arange(len(indices)), np.flatnonzero(np.diff(indices) > 1) + 1):
        plot.plot(east[part], north[part], pen=pg.mkPen(GOLD, width=2.5), antialias=True)
    aois = incidence_angle(
        tuple(component[selected] for component in prepared.vectors), result.search.best.orientation
    )
    local = prepared.grid.midpoints[selected].tz_convert(prepared.grid.zone)
    labels = [
        f"{stamp:%Y-%m-%d %H:%M %Z}\n"
        f"Azimuth {az:.1f}°   Elevation {el:.1f}°   Zenith {90 - el:.1f}°\n"
        f"Panel incidence {aoi:.1f}°"
        for stamp, az, el, aoi in zip(
            local, solar.azimuth[selected], solar.elevation[selected], aois
        )
    ]
    scatter = pg.ScatterPlotItem(
        east,
        north,
        data=labels,
        size=6,
        pen=None,
        brush=GOLD,
        hoverable=True,
        hoverSize=11,
        tip=lambda x, y, data: data,
    )
    plot.addItem(scatter)


def monthly_plot(plot, result):
    plot.clear()
    table = result.tables["monthly"]
    x = np.arange(len(table))
    plot.addItem(
        pg.BarGraphItem(
            x=x - 0.2,
            height=table.horizontal_electricity_kwh.fillna(0),
            width=0.36,
            brush=BASE,
            pen=None,
        )
    )
    plot.addItem(
        pg.BarGraphItem(
            x=x + 0.2, height=table.electricity_kwh.fillna(0), width=0.36, brush=TEAL, pen=None
        )
    )
    stride = max(1, (len(x) + 11) // 12)
    plot.getAxis("bottom").setTicks(
        [list(zip(x[::stride], table.index[::stride].strftime("%b %y")))]
    )
    plot.enableAutoRange()
    plot.autoRange()


def comparison_plot(plot, result):
    plot.clear()
    panel = result.project.panel
    x = np.arange(len(result.comparisons))
    labels, entries = zip(*result.comparisons)
    values = [electric_energy(entry.irradiation, panel) for entry in entries]
    colors = [TEAL] + [BASE if entry.eligible else "#d2dce0" for entry in entries[1:]]
    plot.addItem(pg.BarGraphItem(x=x, height=values, width=0.6, brushes=colors, pen=None))
    plot.getAxis("bottom").setTicks([list(zip(x, labels))])
    plot.enableAutoRange()
    plot.autoRange()


def bin_edges(centers):
    if len(centers) == 1:
        return centers[0] + np.array([-0.5, 0.5])
    return np.r_[centers[0], (centers[:-1] + centers[1:]) / 2, centers[-1]]


def heatmap_plot(plot, result, colorbar):
    plot.clear()
    search = result.search
    azimuths = search.azimuths
    heatmap = search.heatmap
    if result.project.bounds.azimuth_span == 360:
        azimuths = np.r_[azimuths, azimuths[0] + 360]
        heatmap = np.column_stack((heatmap, heatmap[:, 0]))
    x, y = np.meshgrid(bin_edges(azimuths), bin_edges(search.tilts))
    best = search.best.orientation
    x_best = (best.azimuth - azimuths[0]) % 360 + azimuths[0]
    low, high = float(np.min(heatmap)), float(np.max(heatmap))
    span = high - low
    margin = max(0.001, low * 1e-6)
    levels = (low, high) if span else (low - margin, high + margin)
    mesh = pg.PColorMeshItem(x, y, heatmap, levels=levels)
    plot.addItem(mesh)
    colorbar.setLevels(levels)
    scale = np.linspace(low + 0.04 * span, high - 0.04 * span, 5) if span else [low]
    digits = 2 if span < 10 else 0
    ticks = [(float(value), f"{value:,.{digits}f}") for value in scale]
    colorbar.axis.setTicks([ticks])
    colorbar.setImageItem(mesh)
    colorbar.show()
    plot.plot(
        [x_best],
        [best.tilt],
        pen=None,
        symbol="o",
        symbolSize=11,
        symbolPen=pg.mkPen(PAPER, width=2),
        symbolBrush=INK,
    )
    plot.enableAutoRange()
    plot.autoRange()


class OrientationDiagram(QFrame):
    def __init__(self):
        super().__init__()
        self.orientation = None
        self.setMinimumSize(205, 200)
        self.setAccessibleName("Panel orientation diagram")

    def set_orientation(self, orientation):
        self.orientation = orientation
        self.setAccessibleDescription(
            f"Tilt {orientation.tilt:g} degrees, azimuth {orientation.azimuth:g} degrees"
            if orientation
            else "Run optimization to display panel orientation."
        )
        self.update()

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.fillRect(self.rect(), QColor(PAPER))
        width, height = self.width(), self.height()
        painter.setPen(QColor(MUTED))
        painter.setFont(QFont("Segoe UI", 9))
        align = Qt.AlignmentFlag.AlignCenter
        if self.orientation is None:
            painter.drawText(self.rect(), align, "Run optimization to view tilt and azimuth")
            return
        angle = radians(self.orientation.azimuth)
        center = QPointF(width / 2, height * 0.28)
        radius = min(width * 0.24, height * 0.19)
        painter.setPen(QPen(QColor(GRID), 1.2))
        painter.drawEllipse(center, radius, radius)
        painter.drawLine(center + QPointF(-radius, 0), center + QPointF(radius, 0))
        painter.drawLine(center + QPointF(0, -radius), center + QPointF(0, radius))
        painter.setPen(QColor(MUTED))
        painter.drawText(QRectF(center.x() - 10, center.y() - radius - 19, 20, 17), align, "N")
        painter.drawText(QRectF(center.x() + radius + 1, center.y() - 9, 20, 17), align, "E")
        if self.orientation.tilt > 0:
            painter.setPen(QPen(QColor(TEAL), 3))
            tip = center + QPointF(radius * sin(angle), -radius * cos(angle))
            painter.drawLine(center, tip)
            painter.setBrush(QColor(TEAL))
            painter.drawEllipse(tip, 4, 4)
        painter.setPen(QColor(INK))
        bearing = (
            f"{self.orientation.azimuth:g}° azimuth" if self.orientation.tilt else "Horizontal"
        )
        painter.drawText(QRectF(0, height * 0.49, width, 22), align, bearing)
        tilt = radians(self.orientation.tilt)
        ground = height * 0.84
        length = min(width * 0.34, height * 0.21)
        foot = QPointF(width * 0.65, ground)
        painter.setPen(QPen(QColor(GRID), 2))
        painter.drawLine(QPointF(width * 0.20, ground), QPointF(width * 0.80, ground))
        painter.setPen(QPen(QColor(TEAL), 5, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
        painter.drawLine(foot, foot - QPointF(length * cos(tilt), length * sin(tilt)))
        painter.setPen(QColor(INK))
        painter.drawText(
            QRectF(0, ground + 4, width, 24), align, f"{self.orientation.tilt:g}° tilt"
        )
