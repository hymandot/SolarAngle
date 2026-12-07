import argparse
import os
import sys
from pathlib import Path


def main():
    parser = argparse.ArgumentParser(prog="SolarAngle")
    parser.add_argument("project", nargs="?", type=Path)
    parser.add_argument("--smoke-test", type=Path, metavar="OUTPUT_DIRECTORY")
    args = parser.parse_args()
    if args.smoke_test:
        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

    from PySide6.QtCore import QTimer
    from PySide6.QtGui import QFont, QFontDatabase
    from PySide6.QtWidgets import QApplication

    from .gui import MainWindow

    application = QApplication([sys.argv[0]])
    application.setApplicationName("SolarAngle")
    application.setStyle("Fusion")
    font = "Segoe UI" if "Segoe UI" in QFontDatabase.families() else "DejaVu Sans"
    application.setFont(QFont(font, 10))
    window = MainWindow()
    window.show()
    if args.smoke_test:
        from .smoke import configure_smoke

        configure_smoke(application, window, args.smoke_test)
    if args.project:
        try:
            window.load_path(args.project)
        except (OSError, ValueError) as error:
            message = str(error)
            QTimer.singleShot(0, lambda: window.on_failure(message))
            return application.exec()
    QTimer.singleShot(0, window.start_analysis)
    return application.exec()


if __name__ == "__main__":
    sys.exit(main())
