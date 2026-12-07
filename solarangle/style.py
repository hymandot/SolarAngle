STYLE = """
QMainWindow, QWidget#shell { background: #edf2f3; color: #162c39; }
QWidget { font-size: 13px; color: #162c39; }
QWidget#header { background: #142e39; }
QWidget#header QLabel { color: #ffffff; }
QLabel#brand { font-size: 27px; font-weight: 700; }
QWidget#header QLabel#subtitle { color: #b6ced1; font-size: 12px; }
QLabel#mark { color: #f0ad55; font-size: 23px; font-weight: 700; }
QWidget#settings { background: #e6edef; }
QFrame#sidebarCard, QFrame#metric, QWidget#workspaceCard {
    background: white; border: 1px solid #d5e0e3; border-radius: 9px;
}
QLabel#sectionTitle { font-size: 14px; font-weight: 700; }
QLabel#pageTitle { font-size: 21px; font-weight: 700; }
QLabel#hint, QLabel#metricTitle { color: #536773; font-size: 12px; }
QLabel#metricValue { font-size: 23px; font-weight: 700; color: #176f65; }
QLabel#source { font-size: 12px; font-weight: 700; color: #216559; background: #e4f2ee;
    border-radius: 5px; padding: 5px 9px; }
QLabel#notice { color: #536773; font-size: 12px; }
QLabel#warning { color: #774813; background: #fff3df; border: 1px solid #f1dfbd;
    border-radius: 5px; padding: 6px 8px; }
QPushButton, QToolButton {
    background: #fff; border: 1px solid #c9d7db; padding: 5px 9px; border-radius: 5px;
}
QPushButton:hover, QToolButton:hover { background: #edf5f4; border-color: #6a9c97; }
QPushButton:focus, QToolButton:focus { border-color: #107a70; }
QPushButton:disabled, QToolButton:disabled { color: #829399; border-color: #dae3e5; }
QPushButton#primary { background: #107a70; color: white; font-weight: 700;
    border-color: #107a70; padding: 8px 17px; }
QPushButton#primary:hover { background: #096960; }
QPushButton#primary:disabled { background: #93afac; border-color: #93afac; }
QWidget#header QPushButton { background: #23434f; color: #f6fbfb; border-color: #48707a;
    padding: 7px 12px; }
QWidget#header QPushButton:hover { background: #345862; }
QWidget#header QPushButton:disabled { color: #8ca4ab; border-color: #395a63; }
QLineEdit, QComboBox, QDoubleSpinBox, QDateEdit {
    background: #fafcfc; border: 1px solid #cddadd; border-radius: 5px;
    min-height: 23px; padding-left: 5px;
}
QLineEdit:focus, QComboBox:focus, QDoubleSpinBox:focus, QDateEdit:focus { border-color: #107a70; }
QComboBox QAbstractItemView { background: white; color: #162c39; selection-background-color: #d6eeeb;
    selection-color: #162c39; }
QTabWidget::pane { border: 0; border-top: 1px solid #dce5e7; background: white; }
QTabBar::tab { background: #f3f7f7; border: 1px solid #e0e8ea; padding: 7px 12px;
    margin-right: 4px; border-top-left-radius: 5px; border-top-right-radius: 5px; }
QTabBar::tab:selected { background: #dff0ed; color: #0e655c; border-color: #b7dbd5;
    font-weight: 700; }
QTableWidget { background: white; alternate-background-color: #f3f7f7; gridline-color: #e1eaec;
    border: 1px solid #dbe5e8; selection-background-color: #d5efeb; selection-color: #162c39; }
QHeaderView::section { background: #eaf2f3; color: #274451; padding: 5px;
    border: 0; border-right: 1px solid #d7e4e6; font-weight: 600; }
QProgressBar { background: #dce7e9; border: 0; border-radius: 3px; max-height: 6px; min-height: 6px; }
QProgressBar::chunk { background: #107a70; border-radius: 3px; }
"""
