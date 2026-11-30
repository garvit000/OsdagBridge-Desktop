from PySide6.QtCore import QEvent, QObject, QPoint, Qt
from PySide6.QtWidgets import QComboBox, QLineEdit, QSizePolicy

def apply_field_style(widget):
    widget.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
    widget.setMinimumHeight(28)

    if isinstance(widget, QComboBox):
        # QComboBox.__init__ under Fusion disables the vertical scrollbar when
        # SH_ComboBox_Popup is active; restore it alongside combobox-popup: 0.
        widget.view().setVerticalScrollBarPolicy(Qt.ScrollBarAsNeeded)
        widget.setStyleSheet("""
            QComboBox{
                combobox-popup: 0;
                padding: 1px 7px;
                border: 1px solid black;
                border-radius: 5px;
                background-color: white;
                color: black;
            }
            QComboBox::drop-down{
                subcontrol-origin: padding;
                subcontrol-position: top right;
                border-left: 0px;
            }
            QComboBox::down-arrow{
                image: url(:/vectors/arrow_down_light.svg);
                width: 20px;
                height: 20px;
                margin-right: 8px;
            }
            QComboBox QAbstractItemView{
                background-color: white;
                border: 1px solid black;
                color: black;
            }
            QComboBox:disabled{
                padding: 1px 7px;
                border: 1px solid #666;
                border-radius: 5px;
                background-color: #f1f1f1;
                color: #666;
            }
            QComboBox QAbstractItemView::item:disabled {
                color: #a0a0a0;
                background-color: #f1f1f1;
            }
        """)
    elif isinstance(widget, QLineEdit):
        widget.setStyleSheet("""
            QLineEdit {
                padding: 1px 7px;
                border: 1px solid #070707;
                border-radius: 6px;
                background-color: white;
                color: #000000;
            }
            QLineEdit[error='true'] {
                padding: 1px 7px;
                border: 1px solid #FF0000;
                border-radius: 6px;
                background-color: white;
                color: #000000;
            }
            QLineEdit:disabled {
                padding: 1px 7px;
                border: 1px solid #070707;
                border-radius: 6px;
                background-color: #f1f1f1;
                color: #666;
            }
            QLineEdit[error='true']:disabled {
                padding: 1px 7px;
                border: 1px solid #FF0000;
                border-radius: 6px;
                background-color: #f1f1f1;
                color: #666;
            }
        """)




LOADCASE_POPUP_STYLE = """
QComboBox { combobox-popup: 0; }
QComboBox QAbstractItemView { border: 1px solid #90AF13; outline: 0; }
QComboBox QAbstractItemView::item { padding: 4px 10px; }
QComboBox QAbstractItemView::item:selected { background-color: #90AF13; color: white; }
QComboBox QAbstractItemView QScrollBar:vertical { width: 8px; background: #f0f0f0; }
QComboBox QAbstractItemView QScrollBar::handle:vertical { background: #b0b0b0; border-radius: 4px; min-height: 24px; }
QComboBox QAbstractItemView QScrollBar::add-line, QComboBox QAbstractItemView QScrollBar::sub-line { height: 0; }
"""


class _DropBelow(QObject):
    """macOS opens a combo's list over the box; move it to just under the box, kept on screen."""
    def eventFilter(self, popup, event):
        if event.type() == QEvent.Show:
            combo, screen = self.parent(), self.parent().screen().availableGeometry()
            below = combo.mapToGlobal(QPoint(0, combo.height()))
            popup.move(below.x(), min(below.y(), screen.bottom() - popup.height()))
        return False


def setup_loadcase_combo(combo):
    """Load case dropdown: two-line items under the box with a visible scrollbar; hovering an item spells out DL, LL, EQ, ..."""
    from osdagbridge_core.utils.common import load_abbreviation_legend
    for i in range(combo.count()):
        name = combo.itemText(i)
        combo.setItemData(i, "\n".join([name, *load_abbreviation_legend(name)]), Qt.ToolTipRole)
    combo.setStyleSheet(combo.styleSheet().replace(LOADCASE_POPUP_STYLE, "") + LOADCASE_POPUP_STYLE)
    combo.setMaxVisibleItems(10)
    combo.view().setWordWrap(True)  # long names wrap onto a second line at the box's width
    combo.view().setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOn)
    if not combo.findChild(_DropBelow):
        combo.view().window().installEventFilter(_DropBelow(combo))
