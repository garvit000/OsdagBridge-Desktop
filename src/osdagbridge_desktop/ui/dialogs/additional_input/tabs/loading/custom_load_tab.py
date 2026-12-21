import os

from PySide6.QtCore import Qt, QSize, QTimer
from PySide6.QtGui import QDoubleValidator
from PySide6.QtWidgets import (
    QButtonGroup,
    QCheckBox,
    QComboBox,
    QFileDialog,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QScrollArea,
    QSplitter,
    QStackedWidget,
    QSizePolicy,
    QTableWidget,
    QTableWidgetItem,
    QHeaderView,
    QVBoxLayout,
    QWidget,
)

from osdagbridge_desktop.ui.dialogs.tabs.common import apply_field_style
from osdagbridge_desktop.ui.dialogs.custom_messagebox import CustomMessageBox, MessageBoxType
from osdagbridge_desktop.ui.dialogs.additional_input.drawings.custom_load_canvas import CustomLoadCanvas
from osdagbridge_core.bridge_types.plate_girder.ui_fields_additional_input import CUSTOM_LOAD_TAB_SCHEMA
from osdagbridge_core.core.utils.common import KEY_CARRIAGEWAY_WIDTH, KEY_SPAN


class CustomLoadTab(QWidget):

    def __init__(self, owner):
        super().__init__(owner)
        self.owner = owner
        self.custom_load_items = getattr(owner, "custom_load_items", [])
        owner.custom_load_items = self.custom_load_items
        self.schema = CUSTOM_LOAD_TAB_SCHEMA
        self._editing_load_data = None
        self._update_timer = QTimer(self)
        self._update_timer.setSingleShot(True)
        self._update_timer.setInterval(100)
        self._update_timer.timeout.connect(self._update_visualization)
        self._build_ui()

    def _build_ui(self):
        owner = self.owner
        schema = self.schema

        self.setStyleSheet("background-color: #f0f0f0;")
        
        main_layout = QVBoxLayout(self)
        main_layout.setContentsMargins(0, 0, 0, 0)
        main_layout.setSpacing(0)
        
        scroll_area = QScrollArea()
        scroll_area.setWidgetResizable(True)
        scroll_area.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        scroll_area.setStyleSheet("QScrollArea { border: none; background-color: #f0f0f0; }")
        
        scroll_content = QWidget()
        scroll_content.setStyleSheet("background-color: #f0f0f0;")
        
        page_layout = QVBoxLayout(scroll_content)
        page_layout.setContentsMargins(8, 8, 8, 8)
        page_layout.setSpacing(8)

        label_style = "font-size: 11px; color: #2a2a2a; background: transparent; border: none;"
        heading_style = "font-size: 11px; font-weight: 700; color: #1a1a1a; background: transparent; border: none;"

        label_width = schema.get("label_width", 280)
        field_width = schema.get("field_width", 140)

        h_splitter = QSplitter(Qt.Horizontal)
        h_splitter.setHandleWidth(8)
        h_splitter.setChildrenCollapsible(False)

        left_pane = QWidget()
        left_pane.setStyleSheet("background: transparent;")
        left_layout = QVBoxLayout(left_pane)
        left_layout.setContentsMargins(0, 0, 0, 0)
        left_layout.setSpacing(10)

        diagram = QFrame()
        diagram.setMinimumSize(QSize(400, 300))
        diagram.setStyleSheet(
            "QFrame { border: 1px solid #a0a0a0; border-radius: 3px; background-color: #f8f9fa; }"
        )
        diagram_layout = QVBoxLayout(diagram)
        diagram_layout.setContentsMargins(0, 0, 0, 0)

        toggle_layout = QHBoxLayout()
        toggle_layout.setContentsMargins(10, 10, 10, 0)

        self.btn_cross_section = QPushButton("Cross-Section")
        self.btn_elevation = QPushButton("Elevation")

        self.btn_cross_section.setCheckable(True)
        self.btn_elevation.setCheckable(True)
        self.btn_cross_section.setChecked(True)

        self.view_btn_group = QButtonGroup(self)
        self.view_btn_group.addButton(self.btn_cross_section, 0)
        self.view_btn_group.addButton(self.btn_elevation, 1)

        btn_style = """
            QPushButton {
                background: #ffffff;
                border: 1px solid #a0a0a0;
                border-radius: 4px;
                padding: 6px 12px;
                font-size: 11px;
                font-weight: 600;
                color: #2a2a2a;
            }
            QPushButton:checked {
                background: #90AF13;
                border: 1px solid #90AF13;
                color: #ffffff;
            }
        """
        self.btn_cross_section.setStyleSheet(btn_style)
        self.btn_elevation.setStyleSheet(btn_style)

        toggle_layout.addWidget(self.btn_cross_section)
        toggle_layout.addWidget(self.btn_elevation)
        toggle_layout.addStretch()

        diagram_layout.addLayout(toggle_layout)

        canvas_container = QWidget()
        canvas_container.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        canvas_container_layout = QGridLayout(canvas_container)
        canvas_container_layout.setContentsMargins(0, 0, 0, 0)
        canvas_container_layout.setSpacing(0)

        self.canvas = CustomLoadCanvas()
        canvas_container_layout.addWidget(self.canvas, 0, 0)

        self.zoom_overlay_2d = QWidget()
        self.zoom_overlay_2d.setObjectName("zoomControls")
        self.zoom_overlay_2d.setAttribute(Qt.WA_TranslucentBackground)
        zoom_layout = QVBoxLayout(self.zoom_overlay_2d)
        zoom_layout.setContentsMargins(0, 15, 15, 0)
        zoom_layout.setSpacing(6)
        zoom_layout.setAlignment(Qt.AlignTop | Qt.AlignRight)

        self.btn_zoom_in = QPushButton("+")
        self.btn_zoom_out = QPushButton("-")
        self.btn_zoom_reset = QPushButton("Reset")

        zoom_btn_style = """
            QPushButton {
                background: #ffffff;
                border: 1px solid #c0c0c0;
                border-radius: 4px;
                min-width: 32px;
                max-width: 60px;
                padding: 6px;
                font-size: 14px;
                font-weight: bold;
                color: #2a2a2a;
            }
            QPushButton:hover { background: #f8f9fa; border: 1px solid #90AF13; }
            QPushButton:pressed { background: #e9ecef; }
        """
        self.btn_zoom_in.setStyleSheet(zoom_btn_style)
        self.btn_zoom_out.setStyleSheet(zoom_btn_style)
        self.btn_zoom_reset.setStyleSheet(zoom_btn_style.replace("14px", "11px"))

        zoom_layout.addWidget(self.btn_zoom_in)
        zoom_layout.addWidget(self.btn_zoom_out)
        zoom_layout.addWidget(self.btn_zoom_reset)

        canvas_container_layout.addWidget(self.zoom_overlay_2d, 0, 0, Qt.AlignTop | Qt.AlignRight)

        diagram_layout.addWidget(canvas_container, 1)

        save_diagram_layout = QHBoxLayout()
        save_diagram_layout.setContentsMargins(10, 0, 10, 10)
        self.btn_save_diagram = QPushButton("Save Diagram")
        self.btn_save_diagram.setStyleSheet("""
            QPushButton {
                background: #ffffff;
                border: 1px solid #a0a0a0;
                border-radius: 3px;
                padding: 4px 10px;
                font-size: 11px;
                color: #2a2a2a;
            }
            QPushButton:hover { background: #f0f0f0; }
        """)
        save_diagram_layout.addStretch()
        save_diagram_layout.addWidget(self.btn_save_diagram)

        diagram_layout.addLayout(save_diagram_layout)
        left_layout.addWidget(diagram)

        input_card = QFrame()
        input_card.setStyleSheet(
            "QFrame { "
            "   border: 1px solid #bcbcbc; "
            "   border-radius: 4px; "
            "   background-color: #ececec; "
            "}"
        )
        input_layout = QVBoxLayout(input_card)
        input_layout.setContentsMargins(10, 10, 10, 10)
        input_layout.setSpacing(8)

        title = QLabel("Create Custom Load:")
        title.setStyleSheet(heading_style)
        input_layout.addWidget(title)

        all_fields_layout = QVBoxLayout()
        all_fields_layout.setContentsMargins(0, 0, 0, 0)
        all_fields_layout.setSpacing(10)

        load_case_field = schema["fields"]["load_case"]
        load_case_row = QHBoxLayout()
        load_case_row.setSpacing(8)
        
        lbl = QLabel(load_case_field["label"])
        lbl.setStyleSheet(label_style)
        lbl.setFixedWidth(label_width)
        
        owner.custom_load_case_combo = QComboBox()
        owner.custom_load_case_combo.addItems(schema["load_case_choices"])
        owner.custom_load_case_combo.setFixedWidth(field_width)
        apply_field_style(owner.custom_load_case_combo)
        
        load_case_row.addWidget(lbl)
        load_case_row.addWidget(owner.custom_load_case_combo)
        
        custom_name_field = schema["fields"]["custom_load_case_name"]
        owner.custom_load_case_name_input = QLineEdit()
        owner.custom_load_case_name_input.setPlaceholderText(custom_name_field["placeholder"])
        owner.custom_load_case_name_input.setFixedWidth(field_width)
        owner.custom_load_case_name_input.setEnabled(custom_name_field["enabled"])
        apply_field_style(owner.custom_load_case_name_input)
        
        load_case_row.addWidget(owner.custom_load_case_name_input)
        load_case_row.addStretch()
        all_fields_layout.addLayout(load_case_row)

        load_type_field = schema["fields"]["load_type"]
        load_type_row = QHBoxLayout()
        load_type_row.setSpacing(8)
        
        lbl = QLabel(load_type_field["label"])
        lbl.setStyleSheet(label_style)
        lbl.setFixedWidth(label_width)
        
        owner.custom_load_type_combo = QComboBox()
        owner.custom_load_type_combo.addItems(schema["load_type_choices"])
        owner.custom_load_type_combo.setFixedWidth(field_width * 2 + 8)
        apply_field_style(owner.custom_load_type_combo)
        
        load_type_row.addWidget(lbl)
        load_type_row.addWidget(owner.custom_load_type_combo)
        load_type_row.addStretch()
        all_fields_layout.addLayout(load_type_row)

        magnitude_field = schema["fields"]["magnitude"]
        magnitude_row = QHBoxLayout()
        magnitude_row.setSpacing(8)

        self.magnitude_label = QLabel(magnitude_field["label"])
        self.magnitude_label.setStyleSheet(label_style)
        self.magnitude_label.setFixedWidth(label_width)

        owner.custom_load_magnitude_input = QLineEdit()
        owner.custom_load_magnitude_input.setFixedWidth(field_width * 2 + 8)
        apply_field_style(owner.custom_load_magnitude_input)
        self._apply_validator(owner.custom_load_magnitude_input, magnitude_field.get("validator"))

        magnitude_row.addWidget(self.magnitude_label)
        magnitude_row.addWidget(owner.custom_load_magnitude_input)
        magnitude_row.addStretch()
        all_fields_layout.addLayout(magnitude_row)

        input_layout.addLayout(all_fields_layout)

        self.custom_load_stack = QStackedWidget()
        self.custom_load_stack.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        self.custom_load_stack.setStyleSheet(
            "QStackedWidget { border: none; background: transparent; }"
            "QWidget#customPointWidget, QWidget#customLineWidget { background: transparent; }"
        )

        point_widget = QWidget()
        point_widget.setObjectName("customPointWidget")
        point_layout = QVBoxLayout(point_widget)
        point_layout.setContentsMargins(0, 0, 0, 0)
        point_layout.setSpacing(10)

        point_left_field = schema["fields"]["point_left"]
        point_bearing_field = schema["fields"]["point_bearing"]

        point_coords_row = QHBoxLayout()
        point_coords_row.setSpacing(4)

        point_label = QLabel(point_left_field["label"])
        point_label.setStyleSheet(label_style)
        point_label.setFixedWidth(label_width)

        point_x_container = QVBoxLayout()
        point_x_container.setSpacing(4)
        point_x_lbl = QLabel(point_left_field["sub_label"])
        point_x_lbl.setStyleSheet("font-size: 9px; color: #505050;")
        point_x_lbl.setAlignment(Qt.AlignCenter)
        owner.custom_point_left_input = QLineEdit()
        owner.custom_point_left_input.setFixedWidth(field_width + 2)
        apply_field_style(owner.custom_point_left_input)
        self._apply_validator(owner.custom_point_left_input, point_left_field.get("validator"))
        point_x_container.addWidget(point_x_lbl)
        point_x_container.addWidget(owner.custom_point_left_input)

        point_z_container = QVBoxLayout()
        point_z_container.setSpacing(4)
        point_z_lbl = QLabel(point_bearing_field["sub_label"])
        point_z_lbl.setStyleSheet("font-size: 9px; color: #505050;")
        point_z_lbl.setAlignment(Qt.AlignCenter)
        owner.custom_point_bearing_input = QLineEdit()
        owner.custom_point_bearing_input.setFixedWidth(field_width + 2)
        apply_field_style(owner.custom_point_bearing_input)
        self._apply_validator(owner.custom_point_bearing_input, point_bearing_field.get("validator"))
        point_z_container.addWidget(point_z_lbl)
        point_z_container.addWidget(owner.custom_point_bearing_input)

        point_coords_row.addWidget(point_label)
        point_coords_row.addLayout(point_x_container)
        point_coords_row.addLayout(point_z_container)
        point_coords_row.addStretch()
        point_layout.addLayout(point_coords_row)
        point_layout.addStretch()

        self.custom_load_stack.addWidget(point_widget)

        line_widget = QWidget()
        line_widget.setObjectName("customLineWidget")
        line_layout = QVBoxLayout(line_widget)
        line_layout.setContentsMargins(0, 0, 0, 0)
        line_layout.setSpacing(10)

        line_left_start_field = schema["fields"]["line_left_start"]
        line_bearing_start_field = schema["fields"]["line_bearing_start"]

        start_coord_row = QHBoxLayout()
        start_coord_row.setSpacing(4)

        start_label = QLabel(line_left_start_field["label"])
        start_label.setStyleSheet(label_style)
        start_label.setFixedWidth(label_width)

        start_x_container = QVBoxLayout()
        start_x_container.setSpacing(4)
        start_x_lbl = QLabel(line_left_start_field["sub_label"])
        start_x_lbl.setStyleSheet("font-size: 9px; color: #505050;")
        start_x_lbl.setAlignment(Qt.AlignCenter)
        owner.custom_line_left_start = QLineEdit()
        owner.custom_line_left_start.setFixedWidth(field_width + 2)
        apply_field_style(owner.custom_line_left_start)
        self._apply_validator(owner.custom_line_left_start, line_left_start_field.get("validator"))
        start_x_container.addWidget(start_x_lbl)
        start_x_container.addWidget(owner.custom_line_left_start)

        start_z_container = QVBoxLayout()
        start_z_container.setSpacing(4)
        start_z_lbl = QLabel(line_bearing_start_field["sub_label"])
        start_z_lbl.setStyleSheet("font-size: 9px; color: #505050;")
        start_z_lbl.setAlignment(Qt.AlignCenter)
        owner.custom_line_bearing_start = QLineEdit()
        owner.custom_line_bearing_start.setFixedWidth(field_width + 2)
        apply_field_style(owner.custom_line_bearing_start)
        self._apply_validator(owner.custom_line_bearing_start, line_bearing_start_field.get("validator"))
        start_z_container.addWidget(start_z_lbl)
        start_z_container.addWidget(owner.custom_line_bearing_start)

        start_coord_row.addWidget(start_label)
        start_coord_row.addLayout(start_x_container)
        start_coord_row.addLayout(start_z_container)
        start_coord_row.addStretch()
        line_layout.addLayout(start_coord_row)

        line_left_end_field = schema["fields"]["line_left_end"]
        line_bearing_end_field = schema["fields"]["line_bearing_end"]

        end_coord_row = QHBoxLayout()
        end_coord_row.setSpacing(4)

        end_label = QLabel(line_left_end_field["label"])
        end_label.setStyleSheet(label_style)
        end_label.setFixedWidth(label_width)

        end_x_container = QVBoxLayout()
        end_x_container.setSpacing(4)
        end_x_lbl = QLabel(line_left_end_field["sub_label"])
        end_x_lbl.setStyleSheet("font-size: 9px; color: #505050;")
        end_x_lbl.setAlignment(Qt.AlignCenter)
        owner.custom_line_left_end = QLineEdit()
        owner.custom_line_left_end.setFixedWidth(field_width + 2)
        apply_field_style(owner.custom_line_left_end)
        self._apply_validator(owner.custom_line_left_end, line_left_end_field.get("validator"))
        end_x_container.addWidget(end_x_lbl)
        end_x_container.addWidget(owner.custom_line_left_end)

        end_z_container = QVBoxLayout()
        end_z_container.setSpacing(4)
        end_z_lbl = QLabel(line_bearing_end_field["sub_label"])
        end_z_lbl.setStyleSheet("font-size: 9px; color: #505050;")
        end_z_lbl.setAlignment(Qt.AlignCenter)
        owner.custom_line_bearing_end = QLineEdit()
        owner.custom_line_bearing_end.setFixedWidth(field_width + 2)
        apply_field_style(owner.custom_line_bearing_end)
        self._apply_validator(owner.custom_line_bearing_end, line_bearing_end_field.get("validator"))
        end_z_container.addWidget(end_z_lbl)
        end_z_container.addWidget(owner.custom_line_bearing_end)

        end_coord_row.addWidget(end_label)
        end_coord_row.addLayout(end_x_container)
        end_coord_row.addLayout(end_z_container)
        end_coord_row.addStretch()
        line_layout.addLayout(end_coord_row)

        self.custom_load_stack.addWidget(line_widget)

        input_layout.addWidget(self.custom_load_stack)

        save_btn = QPushButton("Save")
        save_btn.setMinimumWidth(120) 
        save_btn.setFixedHeight(28)
        save_btn.setStyleSheet(
            "QPushButton { "
            "   background: #ffffff; "
            "   border: 1px solid #a0a0a0; "
            "   border-radius: 3px; "
            "   padding: 3px 8px; "
            "   font-size: 11px; "
            "   color: #2a2a2a; "
            "} "
            "QPushButton:hover { background: #f0f0f0; } "
            "QPushButton:pressed { background: #e0e0e0; }"
        )


        save_row = QHBoxLayout()
        save_row.setContentsMargins(0, 12, 0, 0)

        save_row.addStretch()         
        save_row.addWidget(save_btn) 
        save_row.addStretch()          

        input_layout.addLayout(save_row)


        left_layout.addWidget(input_card)

        list_card = QFrame()
        list_card.setStyleSheet(
            "QFrame { "
            "   border: 1px solid #bcbcbc; "
            "   border-radius: 4px; "
            "   background-color: #ececec; "
            "}"
        )
        list_card.setMinimumHeight(250)
        list_layout = QVBoxLayout(list_card)
        list_layout.setContentsMargins(4, 10, 10, 10)
        list_layout.setSpacing(8)

        list_title = QLabel("Saved Custom Load")
        list_title.setStyleSheet(heading_style)
        list_layout.addWidget(list_title)

        controls_row = QHBoxLayout()
        controls_row.setSpacing(6)
        owner.custom_edit_btn = QPushButton("Edit")
        owner.custom_delete_btn = QPushButton("Delete")
        for btn in (owner.custom_edit_btn, owner.custom_delete_btn):
            btn.setFixedWidth(55)
            btn.setStyleSheet(
                "QPushButton { background: #ffffff; border: 1px solid #a0a0a0; border-radius: 3px; padding: 3px 8px; font-size: 11px; color: #2a2a2a; }"
                "QPushButton:hover { background: #f0f0f0; }"
                "QPushButton:pressed { background: #e0e0e0; }"
            )
            controls_row.addWidget(btn)
        controls_row.addStretch()
        list_layout.addLayout(controls_row)
        # ---- Table wrapper to ensure visible borders ----
        table_frame = QFrame()
        table_frame.setStyleSheet(
            """
            QFrame {
                border: none;
                background: #ffffff;
            }
            """
        )

        table_layout = QVBoxLayout(table_frame)
        table_layout.setContentsMargins(0, 0, 0, 0)
        table_layout.setSpacing(0)
        
        self.custom_load_table = QTableWidget(0, 4)
    
        self.custom_load_table.setFrameStyle(QFrame.NoFrame)
        self.custom_load_table.setContentsMargins(0, 0, 0, 0)
        self.custom_load_table.viewport().setContentsMargins(0, 0, 0, 0)
        self.custom_load_table.setShowGrid(True)

        self.custom_load_table.setHorizontalHeaderLabels([
            "Load Case",
            "Load Type",
            "Magnitude",
            "Coordinates"
        ])
        
        self.custom_load_table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        self.custom_load_table.verticalHeader().setVisible(False)
        self.custom_load_table.setSelectionBehavior(QTableWidget.SelectRows)
        self.custom_load_table.setSelectionMode(QTableWidget.SingleSelection)
        self.custom_load_table.setCornerButtonEnabled(False)
        self.custom_load_table.setStyleSheet(
            """
            QTableWidget {
                background: #ffffff;
                border: 1px solid #a0a0a0;
                gridline-color: #d0d0d0;
            }

            QTableWidget::viewport {
                border: none;
                background: #ffffff;
            }

            QTableWidget::item {
                padding: 4px;
                font-size: 10px;
                color: #3a3a3a;
                border-bottom: 1px solid #c0c0c0;
            }

            QTableWidget::item:selected {
                background: #d0e8ff;
            }

            QHeaderView::section {
                color: #2a2a2a;
                background: #f0f0f0;
                font-size: 10px;
                font-weight: 600;
                padding: 5px;
                border: none;
                border-right: 1px solid #d0d0d0;
                border-bottom: 1px solid #d0d0d0;
            }
            """
        )

        self.custom_load_table.setMinimumHeight(180)

        table_layout.addWidget(self.custom_load_table)
        list_layout.addWidget(table_frame)

        left_layout.addWidget(list_card)
        left_layout.addStretch()

        desc_box = QFrame()
        desc_box.setMinimumWidth(260)
        desc_box.setStyleSheet(
            "QFrame { "
            "   border: 1px solid #bcbcbc; "
            "   border-radius: 4px; "
            "   background-color: #ececec; "
            "}"
        )
        desc_box_layout = QVBoxLayout(desc_box)
        desc_box_layout.setContentsMargins(15, 15, 15, 15)
        desc_box_layout.setSpacing(12)

        desc_title = QLabel("Custom Load View & Configuration")
        desc_title.setStyleSheet(
            "font-size: 13px; font-weight: 700; color: #1a1a1a; "
            "background: transparent; border: none; padding-bottom: 5px;"
        )
        desc_box_layout.addWidget(desc_title)

        line = QFrame()
        line.setFrameShape(QFrame.HLine)
        line.setFrameShadow(QFrame.Plain)
        line.setStyleSheet("color: #bcbcbc; background: #bcbcbc; max-height: 1px; border: none;")
        desc_box_layout.addWidget(line)

        desc_text = QLabel(
            "<div style='color: #2a2a2a; line-height: 1.5;'>"
            "<p style='margin-bottom: 10px;'>This tab allows for the definition of user-specified loads. "
            "The diagram updates instantly to show the correct load placement relative to the bridge geometry.</p>"
            "<b style='color: #90AF13;'>Available View Modes:</b>"
            "<ul style='margin: 5px 0 12px 15px;'>"
            "<li><b>Cross-Section:</b> Shows the transverse position of loads across the bridge width and girders.</li>"
            "<li><b>Elevation:</b> Shows the longitudinal position of loads along the span length.</li>"
            "</ul>"
            "<b style='color: #444444;'>How to add a load:</b>"
            "<ol style='margin: 5px 0 12px 15px;'>"
            "<li>Select the <b>Load Case</b> (Dead, Live, etc.) and enter a name if Custom.</li>"
            "<li>Choose a <b>Load Type</b> (Point, Line, or Area) from the dropdown.</li>"
            "<li>Enter the <b>Magnitude</b> and <b>Distances</b> from the reference edges.</li>"
            "<li>Click <b>Save</b> to add the current load to the table below.</li>"
            "</ol>"
            "<p style='margin-top: 5px; color: #555;'>"
            "Saved loads can be modified using the <b>Edit</b> button or removed using the <b>Delete</b> button.</p>"
            "</div>"
        )
        desc_text.setWordWrap(True)
        desc_text.setTextFormat(Qt.RichText)
        desc_text.setStyleSheet("font-size: 11px; background: transparent; border: none;")
        desc_box_layout.addWidget(desc_text)
        desc_box_layout.addStretch()

        h_splitter.addWidget(left_pane)
        h_splitter.addWidget(desc_box)
        h_splitter.setStretchFactor(0, 3)
        h_splitter.setStretchFactor(1, 1)
        page_layout.addWidget(h_splitter)

        scroll_area.setWidget(scroll_content)
        main_layout.addWidget(scroll_area)

        owner.custom_load_type_combo.currentTextChanged.connect(self._on_custom_load_type_changed)
        self._on_custom_load_type_changed(owner.custom_load_type_combo.currentText())

        owner.custom_load_case_combo.currentTextChanged.connect(self._schedule_update)
        owner.custom_load_case_name_input.textChanged.connect(self._schedule_update)
        owner.custom_load_type_combo.currentTextChanged.connect(self._schedule_update)
        owner.custom_load_magnitude_input.textChanged.connect(self._schedule_update)
        owner.custom_point_left_input.textChanged.connect(self._schedule_update)
        owner.custom_point_bearing_input.textChanged.connect(self._schedule_update)
        owner.custom_line_left_start.textChanged.connect(self._schedule_update)
        owner.custom_line_left_end.textChanged.connect(self._schedule_update)
        owner.custom_line_bearing_start.textChanged.connect(self._schedule_update)
        owner.custom_line_bearing_end.textChanged.connect(self._schedule_update)

        save_btn.clicked.connect(self._on_save_custom_load)
        owner.custom_delete_btn.clicked.connect(self._on_delete_custom_load)
        owner.custom_edit_btn.clicked.connect(self._on_edit_custom_load)
        owner.custom_load_case_combo.currentTextChanged.connect(self._on_load_case_changed)
        self.view_btn_group.buttonClicked.connect(self._on_view_toggled)
        self.btn_save_diagram.clicked.connect(self._on_save_diagram)

        self.btn_zoom_in.clicked.connect(self.canvas.zoom_in)
        self.btn_zoom_out.clicked.connect(self.canvas.zoom_out)
        self.btn_zoom_reset.clicked.connect(self.canvas.reset_view)

        self._refresh_custom_load_table()
        self._update_visualization()

    def _apply_validator(self, widget, validator_config):
        if not validator_config:
            return
        
        if validator_config["type"] == "double_range":
            validator = QDoubleValidator(
                validator_config["bottom"],
                validator_config["top"],
                validator_config.get("decimals", 2),
                widget
            )
            validator.setNotation(QDoubleValidator.StandardNotation)
            widget.setValidator(validator)

    def _schedule_update(self, *args):
        self._update_timer.start()

    def _update_visualization(self, *args):
        owner = self.owner
        load_type = owner.custom_load_type_combo.currentText().lower()

        load_case = owner.custom_load_case_combo.currentText()
        if load_case == "Custom":
            load_name = owner.custom_load_case_name_input.text().strip() or "Custom"
        else:
            load_name = load_case

        load_data = {
            "type": load_type,
            "dist_left_start": 0.0,
            "dist_left_end": 0.0,
            "dist_bear_start": 0.0,
            "dist_bear_end": 0.0,
            "name": load_name,
            "magnitude": owner.custom_load_magnitude_input.text().strip(),
        }

        try:
            if load_type == "point":
                val_l = owner.custom_point_left_input.text().strip()
                val_b = owner.custom_point_bearing_input.text().strip()
                if val_l:
                    load_data["dist_left_start"] = float(val_l)
                    load_data["dist_left_end"] = float(val_l)
                if val_b:
                    load_data["dist_bear_start"] = float(val_b)
                    load_data["dist_bear_end"] = float(val_b)
            else:
                ls = owner.custom_line_left_start.text().strip()
                le = owner.custom_line_left_end.text().strip()
                bs = owner.custom_line_bearing_start.text().strip()
                be = owner.custom_line_bearing_end.text().strip()

                if ls:
                    load_data["dist_left_start"] = float(ls)
                if le:
                    load_data["dist_left_end"] = float(le)
                if not le and ls:
                    load_data["dist_left_end"] = float(ls)
                if not ls and le:
                    load_data["dist_left_start"] = float(le)

                if bs:
                    load_data["dist_bear_start"] = float(bs)
                if be:
                    load_data["dist_bear_end"] = float(be)
                if not be and bs:
                    load_data["dist_bear_end"] = float(bs)
                if not bs and be:
                    load_data["dist_bear_start"] = float(be)
        except ValueError:
            pass

        bridge_width = 10.0
        span_length = 20.0
        try:
            working = getattr(owner, "working_input_dict", None)
            if isinstance(working, dict):
                bw = working.get(KEY_CARRIAGEWAY_WIDTH)
                if bw:
                    bridge_width = float(bw)
                sp = working.get(KEY_SPAN)
                if sp:
                    span_length = float(sp)
        except (ValueError, TypeError, KeyError):
            pass

        self.canvas.set_load_data(load_data, bridge_width, span_length)

    def _on_view_toggled(self, btn):
        btn_id = self.view_btn_group.id(btn)
        if btn_id == 0:
            self.canvas.set_view("cross_section")
        elif btn_id == 1:
            self.canvas.set_view("elevation")

    def _on_save_diagram(self):
        path, _ = QFileDialog.getSaveFileName(self, "Save Diagram", "load_diagram.png", "Images (*.png)")
        if path:
            pixmap = self.canvas.grab()
            pixmap.save(path, "PNG")
            CustomMessageBox(title="Success", text=f"Saved: {os.path.basename(path)}", buttons=["OK"], dialogType=MessageBoxType.Success).exec()

    def _on_custom_load_type_changed(self, text):
        if text == "Point":
            self.custom_load_stack.setCurrentIndex(0)
            self.magnitude_label.setText("Magnitude (kN):")
        elif text == "Line":
            self.custom_load_stack.setCurrentIndex(1)
            self.magnitude_label.setText("Magnitude (kN/m):")
        elif text == "Area":
            self.custom_load_stack.setCurrentIndex(1)
            self.magnitude_label.setText("Magnitude (kN/m²):")

    def _on_load_case_changed(self, text):
        is_custom = (text == "Custom")
        self.owner.custom_load_case_name_input.setEnabled(is_custom)
        if not is_custom:
            self.owner.custom_load_case_name_input.clear()

    def _refresh_custom_load_table(self):
        self.custom_load_table.setRowCount(0)
        
        for row_idx, load_data in enumerate(self.custom_load_items):
            self.custom_load_table.insertRow(row_idx)
            
            load_case = load_data.get("load_case", "")
            if load_case == "Custom":
                load_case_display = load_data.get("custom_load_case_name", "custom")
            else:
                load_case_display = load_case
            
            item = QTableWidgetItem(load_case_display)
            item.setFlags(item.flags() & ~Qt.ItemIsEditable)
            self.custom_load_table.setItem(row_idx, 0, item)
            
            load_type = load_data.get("load_type", "")
            item = QTableWidgetItem(load_type)
            item.setFlags(item.flags() & ~Qt.ItemIsEditable)
            self.custom_load_table.setItem(row_idx, 1, item)

            mag = load_data.get("magnitude", "")
            unit = "kN" if load_type == "Point" else ("kN/m²" if load_type == "Area" else "kN/m")
            mag_display = f"{mag} {unit}" if mag else ""
            item = QTableWidgetItem(mag_display)
            item.setFlags(item.flags() & ~Qt.ItemIsEditable)
            self.custom_load_table.setItem(row_idx, 2, item)
            
            if load_type == "Point":
                x = load_data.get("point_left", "")
                z = load_data.get("point_bearing", "")
                coords = f"({x}, {z})"
            elif load_type == "Area":
                x1 = load_data.get("line_left_start", "")
                z1 = load_data.get("line_bearing_start", "")
                x2 = load_data.get("line_left_end", "")
                z2 = load_data.get("line_bearing_end", "")
                coords = f"({x1}, {z1}), ({x2}, {z1}), ({x2}, {z2}), ({x1}, {z2})"
            else:
                x1 = load_data.get("line_left_start", "")
                z1 = load_data.get("line_bearing_start", "")
                x2 = load_data.get("line_left_end", "")
                z2 = load_data.get("line_bearing_end", "")
                coords = f"({x1}, {z1}), ({x2}, {z2})"

            item = QTableWidgetItem(coords)
            item.setFlags(item.flags() & ~Qt.ItemIsEditable)
            self.custom_load_table.setItem(row_idx, 3, item)

    def _on_save_custom_load(self):
        owner = self.owner
        
        load_data = {
            "load_case": owner.custom_load_case_combo.currentText(),
            "load_type": owner.custom_load_type_combo.currentText(),
            "magnitude": owner.custom_load_magnitude_input.text().strip(),
        }

        if not load_data["magnitude"]:
            CustomMessageBox(title="Invalid Input", text="Please provide a magnitude.", buttons=["OK"], dialogType=MessageBoxType.Warning).exec()
            return
        try:
            if float(load_data["magnitude"]) <= 0:
                CustomMessageBox(title="Invalid Input", text="Magnitude must be greater than zero.", buttons=["OK"], dialogType=MessageBoxType.Warning).exec()
                return
        except ValueError:
            CustomMessageBox(title="Invalid Input", text="Magnitude must be numeric.", buttons=["OK"], dialogType=MessageBoxType.Warning).exec()
            return
        
        if owner.custom_load_case_combo.currentText() == "Custom":
            custom_name = owner.custom_load_case_name_input.text().strip()
            if not custom_name:
                CustomMessageBox(title="Invalid Input", text="Please provide a name for the Custom load case.", buttons=["OK"], dialogType=MessageBoxType.Warning).exec()
                return
            load_data["custom_load_case_name"] = custom_name
        
        if owner.custom_load_type_combo.currentText() == "Point":
            point_l = owner.custom_point_left_input.text().strip()
            point_b = owner.custom_point_bearing_input.text().strip()
            if not point_l or not point_b:
                CustomMessageBox(title="Invalid Input", text="Please fill in all coordinate fields for the Point load.", buttons=["OK"], dialogType=MessageBoxType.Warning).exec()
                return
            load_data["point_left"] = point_l
            load_data["point_bearing"] = point_b
        else:
            line_l_start = owner.custom_line_left_start.text().strip()
            line_l_end = owner.custom_line_left_end.text().strip()
            line_b_start = owner.custom_line_bearing_start.text().strip()
            line_b_end = owner.custom_line_bearing_end.text().strip()
            
            if not line_l_start or not line_l_end or not line_b_start or not line_b_end:
                CustomMessageBox(title="Invalid Input", text="Please fill in all coordinate fields for the Line/Area load.", buttons=["OK"], dialogType=MessageBoxType.Warning).exec()
                return
            
            try:
                if float(line_l_start) > float(line_l_end):
                    CustomMessageBox(title="Invalid Input", text="Start X coordinate (X\u2081) cannot be greater than End X coordinate (X\u2082).", buttons=["OK"], dialogType=MessageBoxType.Warning).exec()
                    return
                if float(line_b_start) > float(line_b_end):
                    CustomMessageBox(title="Invalid Input", text="Start Z coordinate (Z\u2081) cannot be greater than End Z coordinate (Z\u2082).", buttons=["OK"], dialogType=MessageBoxType.Warning).exec()
                    return
            except ValueError:
                CustomMessageBox(title="Invalid Input", text="Coordinate fields must be numeric.", buttons=["OK"], dialogType=MessageBoxType.Warning).exec()
                return

            load_data["line_left_start"] = line_l_start
            load_data["line_left_end"] = line_l_end
            load_data["line_bearing_start"] = line_b_start
            load_data["line_bearing_end"] = line_b_end
        
        if hasattr(self, '_editing_load_data') and self._editing_load_data:
            for i, item in enumerate(self.custom_load_items):
                if item == self._editing_load_data:
                    self.custom_load_items[i] = load_data
                    break
            self._editing_load_data = None
        else:
            self.custom_load_items.append(load_data)
        
        self._clear_inputs()
        self._refresh_custom_load_table()
        
        CustomMessageBox(title="Saved", text="Custom load has been saved.", buttons=["OK"], dialogType=MessageBoxType.Success).exec()

    def _on_edit_custom_load(self):
        selected_rows = self.custom_load_table.selectionModel().selectedRows()
        
        if len(selected_rows) == 0:
            CustomMessageBox(title="Edit", text="Please select one custom load to edit.", buttons=["OK"], dialogType=MessageBoxType.Information).exec()
            return
        
        if len(selected_rows) > 1:
            CustomMessageBox(title="Edit", text="Please select only one custom load to edit.", buttons=["OK"], dialogType=MessageBoxType.Information).exec()
            return
        
        row_idx = selected_rows[0].row()
        load_data = self.custom_load_items[row_idx]
        self._editing_load_data = load_data
        
        owner = self.owner
        
        load_case = load_data.get("load_case", "DL")
        index = owner.custom_load_case_combo.findText(load_case)
        if index >= 0:
            owner.custom_load_case_combo.setCurrentIndex(index)
        
        if load_case == "Custom":
            owner.custom_load_case_name_input.setText(load_data.get("custom_load_case_name", ""))
        
        load_type = load_data.get("load_type", "Point")
        index = owner.custom_load_type_combo.findText(load_type)
        if index >= 0:
            owner.custom_load_type_combo.setCurrentIndex(index)

        owner.custom_load_magnitude_input.setText(load_data.get("magnitude", ""))
        
        if load_type == "Point":
            owner.custom_point_left_input.setText(load_data.get("point_left", ""))
            owner.custom_point_bearing_input.setText(load_data.get("point_bearing", ""))
        else:
            owner.custom_line_left_start.setText(load_data.get("line_left_start", ""))
            owner.custom_line_left_end.setText(load_data.get("line_left_end", ""))
            owner.custom_line_bearing_start.setText(load_data.get("line_bearing_start", ""))
            owner.custom_line_bearing_end.setText(load_data.get("line_bearing_end", ""))

    def _on_delete_custom_load(self):
        selected_rows = self.custom_load_table.selectionModel().selectedRows()
        
        if len(selected_rows) == 0:
            CustomMessageBox(title="Delete", text="Please select at least one custom load to delete.", buttons=["OK"], dialogType=MessageBoxType.Information).exec()
            return
        
        rows_to_delete = sorted([row.row() for row in selected_rows], reverse=True)
        
        for row_idx in rows_to_delete:
            if 0 <= row_idx < len(self.custom_load_items):
                if self._editing_load_data == self.custom_load_items[row_idx]:
                    self._editing_load_data = None
                del self.custom_load_items[row_idx]

        self.custom_load_table.clearSelection()
        self._refresh_custom_load_table()
        
        CustomMessageBox(title="Deleted", text=f"{len(rows_to_delete)} custom load(s) deleted.", buttons=["OK"], dialogType=MessageBoxType.Information).exec()

    def _clear_inputs(self):
        owner = self.owner
        owner.custom_load_case_combo.setCurrentIndex(0)
        owner.custom_load_case_name_input.clear()
        owner.custom_load_type_combo.setCurrentIndex(0)
        owner.custom_load_magnitude_input.clear()
        owner.custom_point_left_input.clear()
        owner.custom_point_bearing_input.clear()
        owner.custom_line_left_start.clear()
        owner.custom_line_left_end.clear()
        owner.custom_line_bearing_start.clear()
        owner.custom_line_bearing_end.clear()

    def reset_defaults(self):
        self._clear_inputs()
        self.owner.custom_load_case_name_input.setEnabled(False)
        self.custom_load_items.clear()
        self._refresh_custom_load_table()
        if hasattr(self, '_editing_load_data'):
            self._editing_load_data = None