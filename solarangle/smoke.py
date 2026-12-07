import json

from PySide6.QtCore import QTimer
from PySide6.QtGui import QImage


def configure_smoke(application, window, output):
    output.mkdir(parents=True, exist_ok=True)
    state = {}

    def finish(error=None, bundle=None):
        if window.thread is not None:
            if error:
                window.request_cancel()
            QTimer.singleShot(30, lambda: finish(error, bundle))
            return
        status = {"passed": error is None, "error": error, **state}
        if bundle:
            status["bundle"] = bundle.name
        (output / "smoke.json").write_text(json.dumps(status, indent=2) + "\n", encoding="utf-8")
        application.exit(1 if error else 0)

    def complete(path):
        plots = ("solar_path", "orientation", "monthly", "heatmap", "comparison")
        for plot in plots:
            if QImage(str(path / f"{plot}.png")).isNull():
                finish(f"Unreadable {plot} chart")
                return
        if not (path / "report.html").is_file() or not (path / "intervals.csv").is_file():
            finish("Report or interval export is missing")
            return
        finish(bundle=path)

    def export():
        if window.thread is not None:
            QTimer.singleShot(30, export)
            return
        try:
            project_path = output / "project.json"
            window.save_path(project_path)
            if not window.grab().save(str(output / "window.png"), "PNG"):
                finish("Could not save GUI screenshot")
                return
            for index, name in enumerate(("solar", "monthly", "heatmap", "comparison")):
                window.tabs.setCurrentIndex(index)
                window.tabs.currentWidget().layout().activate()
                if not window.grab().save(str(output / f"window-{name}.png"), "PNG"):
                    finish(f"Could not save {name} screenshot")
                    return
            window.tabs.setCurrentIndex(0)
            window.start_export(output)
        except (OSError, RuntimeError, ValueError) as error:
            finish(str(error))

    def ready(result):
        state.update(
            {
                "objective_poa_kwh_m2": result.search.best.irradiation,
                "electricity_kwh": result.electricity,
                "evaluated": result.search.count,
                "source": result.prepared.irradiance.source,
                "timezone": result.project.site.timezone,
            }
        )
        QTimer.singleShot(0, export)

    window.analysis_ready.connect(ready)
    window.export_ready.connect(complete)
    window.operation_failed.connect(finish)
    QTimer.singleShot(90_000, lambda: finish("Timed out during GUI smoke test"))
