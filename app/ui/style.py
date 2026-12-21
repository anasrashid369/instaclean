"""Minimal functional stylesheet. The full design system is a separate milestone."""

STYLESHEET = """
QWidget { font-family: "Segoe UI"; font-size: 10pt; color: #1f2328; }
QMainWindow, QStackedWidget > QWidget { background: #f6f7f9; }
#nav { background: #1f2430; border: none; color: #d7dbe3; font-size: 10.5pt; padding-top: 8px; }
#nav::item { padding: 9px 16px; }
#nav::item:selected { background: #3b5bdb; color: white; }
#nav::item:hover:!selected { background: #2b3242; }
#brand { background: #1f2430; color: white; font-size: 14pt; font-weight: 600; padding: 14px 16px; }
#modeBadge { background: #f59f00; color: #1f2328; font-weight: 600; padding: 4px 16px; }
#pageTitle { font-size: 17pt; font-weight: 600; }
#muted { color: #6b7280; }
#error { color: #c92a2a; }
#notice { background: #fff8e1; border: 1px solid #f0d58c; border-radius: 6px; padding: 8px; }
#emptyState { color: #6b7280; font-size: 11pt; padding: 30px; background: white;
              border: 1px dashed #cfd4dc; border-radius: 8px; }
#statCard { background: white; border: 1px solid #e3e6eb; border-radius: 8px; }
#statValue { font-size: 20pt; font-weight: 600; }
#statTitle { font-weight: 600; }
#num { font-weight: 600; qproperty-alignment: AlignRight; }
QGroupBox { background: white; border: 1px solid #e3e6eb; border-radius: 8px; margin-top: 14px;
            padding: 10px; }
QGroupBox::title { subcontrol-origin: margin; left: 10px; padding: 0 4px; font-weight: 600; }
QPushButton { background: white; border: 1px solid #c9ced6; border-radius: 6px;
              padding: 6px 12px; }
QPushButton:hover { background: #eef1f5; }
QPushButton:disabled { color: #a0a6b0; background: #f1f2f4; }
QPushButton#primary { background: #3b5bdb; color: white; border-color: #3b5bdb; }
QPushButton#primary:hover { background: #364fc7; }
QPushButton#danger { color: #c92a2a; border-color: #e5a5a5; }
QLineEdit, QComboBox, QSpinBox, QPlainTextEdit { background: white; border: 1px solid #c9ced6;
              border-radius: 5px; padding: 4px 6px; }
QTableView { background: white; border: 1px solid #e3e6eb; gridline-color: #eef0f3;
             alternate-background-color: #fafbfc; selection-background-color: #dbe4ff;
             selection-color: #1f2328; }
QHeaderView::section { background: #f1f3f5; border: none; border-bottom: 1px solid #e3e6eb;
                       padding: 5px; font-weight: 600; }
QTableView::item:selected { background: #dbe4ff; color: #1f2328; }
QScrollArea { border: none; background: transparent; }
QScrollArea > QWidget > QWidget { background: #f6f7f9; }
QSpinBox { max-width: 160px; }
QTextBrowser { background: white; border: 1px solid #e3e6eb; border-radius: 6px; }
QTabWidget::pane { border: none; }
QStatusBar { background: #eef0f3; }
"""
