import os
from datetime import date
from pathlib import Path
from time import monotonic

from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from solarangle.gui import MainWindow
from solarangle.persistence import open_project

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
EXAMPLE = Path(__file__).resolve().parents[1] / "examples" / "denver_weather_example.json"


def wait_until(predicate, timeout=20):
    stop = monotonic() + timeout
    while not predicate() and monotonic() < stop:
        QTest.qWait(20)
    assert predicate()


def test_single_window_weather_workflow(tmp_path):
    app = QApplication.instance() or QApplication([])
    window = MainWindow()
    window.resize(1100, 720)
    window.show()
    errors = []
    exports = []
    window.operation_failed.connect(errors.append)
    window.export_ready.connect(exports.append)
    window.load_path(EXAMPLE)
    window.run_button.click()
    wait_until(lambda: window.thread is None)
    assert not errors
    assert window.result.project.step_minutes == 60
    assert window.source.text() == "Weather-based estimate"
    assert window.solar_day.date().toPython() == date(2025, 6, 22)
    assert window.export_button.isEnabled()
    assert window.comparison_table.rowCount() == 4
    window.tabs.setCurrentIndex(2)
    app.processEvents()
    assert window.colorbar.axis.geometry().width() >= 45
    project = tmp_path / "settings.json"
    window.save_path(project)
    assert open_project(project) == open_project(EXAMPLE)
    window.start_export(tmp_path)
    wait_until(lambda: window.thread is None)
    assert not errors
    assert exports and (exports[0] / "report.html").is_file()
    for name in ("solar_path", "orientation", "monthly", "heatmap", "comparison"):
        assert (exports[0] / f"{name}.png").read_bytes().startswith(b"\x89PNG")
    window.settings.latitude.setValue(30)
    assert not window.export_button.isEnabled()
    window.load_path(EXAMPLE)
    window.close()
    app.processEvents()


def test_user_can_cancel_worker():
    app = QApplication.instance() or QApplication([])
    window = MainWindow()
    window.show()
    window.start_analysis()
    window.request_cancel()
    wait_until(lambda: window.thread is None)
    assert window.status.text() == "Operation canceled"
    assert window.result is None
    assert window.run_button.isEnabled()
    window.close()
    app.processEvents()
