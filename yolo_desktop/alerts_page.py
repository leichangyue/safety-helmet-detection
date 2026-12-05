import csv
from pathlib import Path

from PySide6.QtCore import QDate, QDateTime, QSignalBlocker, QTime, Qt
from PySide6.QtWidgets import (
    QAbstractItemView, QCheckBox, QComboBox, QDateEdit, QFileDialog, QGridLayout,
    QHBoxLayout, QHeaderView, QInputDialog, QLabel, QLineEdit, QMessageBox,
    QPushButton, QSplitter, QTableWidget, QTableWidgetItem, QVBoxLayout, QWidget,
)

from .tasks import AsyncPage
from .widgets import Preview, REVIEWS, SOURCES, page_layout, time_text


def csv_text(value):
    text = str(value or "")
    return "'" + text if text.lstrip().startswith(("=", "+", "-", "@")) else text


class AlertsPage(AsyncPage):
    def __init__(self, client):
        super().__init__(client)
        self.offset = 0
        self.rows = []
        self.query = {}
        self.evidence_id = None
        self.focus_id = None
        self.queued_offset = None
        layout = page_layout(self, "告警记录", "按日期、点位和状态查找记录，核实截图后处理。")
        filters = QGridLayout()
        self.point = QLineEdit(placeholderText="输入点位名称")
        self.point.setMaxLength(80)
        self.state = QComboBox()
        self.state.addItem("全部状态", "")
        for key, name in REVIEWS.items():
            self.state.addItem(name, key)
        self.source = QComboBox()
        self.source.addItem("全部来源", "")
        for key, name in SOURCES.items():
            self.source.addItem(name, key or "unknown")
        self.trash = QCheckBox("查看回收站")
        self.dated = QCheckBox("指定日期")
        self.start = QDateEdit(QDate.currentDate().addDays(-6), calendarPopup=True)
        self.end = QDateEdit(QDate.currentDate(), calendarPopup=True)
        for date in (self.start, self.end):
            date.setDisplayFormat("yyyy-MM-dd")
            date.setEnabled(False)
            self.dated.toggled.connect(date.setEnabled)
        self.apply = QPushButton("查询")
        self.apply.setObjectName("accent")
        filters.addWidget(QLabel("点位"), 0, 0)
        filters.addWidget(self.point, 0, 1)
        filters.addWidget(self.state, 0, 2)
        filters.addWidget(self.source, 0, 3)
        filters.addWidget(self.trash, 0, 4)
        filters.addWidget(self.dated, 1, 0)
        filters.addWidget(self.start, 1, 1)
        filters.addWidget(self.end, 1, 2)
        filters.addWidget(self.apply, 1, 4)
        layout.addLayout(filters)
        self.message = QLabel("点击查询加载记录。")
        self.message.setWordWrap(True)
        layout.addWidget(self.message)
        self.table = QTableWidget(0, 4)
        self.table.setHorizontalHeaderLabels(["时间", "点位", "来源", "状态"])
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.ResizeToContents)
        self.table.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        detail = QWidget()
        detail_layout = QVBoxLayout(detail)
        self.preview = Preview("选中一条告警查看截图")
        self.detail = QLabel()
        self.detail.setTextFormat(Qt.TextFormat.PlainText)
        self.detail.setWordWrap(True)
        detail_layout.addWidget(self.preview, 1)
        detail_layout.addWidget(self.detail)
        splitter = QSplitter(Qt.Orientation.Horizontal)
        splitter.addWidget(self.table)
        splitter.addWidget(detail)
        splitter.setSizes([660, 420])
        layout.addWidget(splitter, 1)
        buttons = QHBoxLayout()
        self.actions = {}
        for verb, label in (("confirm", "确认告警"), ("dismiss", "标为误报"), ("trash", "移入回收站"),
                            ("restore", "恢复"), ("delete", "永久删除")):
            button = self.actions[verb] = QPushButton(label)
            button.clicked.connect(lambda checked=False, action=verb: self.change(action))
            buttons.addWidget(button)
        self.export = QPushButton("导出查询结果")
        self.export_selected = QPushButton("导出选中")
        self.previous = QPushButton("上一页")
        self.next = QPushButton("下一页")
        buttons.addWidget(self.export)
        buttons.addWidget(self.export_selected)
        buttons.addStretch()
        buttons.addWidget(self.previous)
        buttons.addWidget(self.next)
        layout.addLayout(buttons)
        self.apply.clicked.connect(self.apply_filters)
        self.point.returnPressed.connect(self.apply_filters)
        self.trash.toggled.connect(self.apply_filters)
        self.previous.clicked.connect(lambda: self.fetch(max(0, self.offset - 100)))
        self.next.clicked.connect(lambda: self.fetch(self.offset + 100))
        self.table.currentCellChanged.connect(self.show_detail)
        self.table.itemSelectionChanged.connect(self.update_buttons)
        self.export.clicked.connect(lambda: self.export_csv())
        self.export_selected.clicked.connect(lambda: self.export_csv(self.selected()))
        self.update_buttons()

    def apply_filters(self):
        self.focus_id = None
        query = {"trash": self.trash.isChecked()}
        for key, value in (("point", self.point.text().strip()), ("status", self.state.currentData()),
                           ("source", self.source.currentData())):
            if value:
                query[key] = value
        if self.dated.isChecked():
            if self.start.date() > self.end.date():
                self.message.setText("开始日期不能晚于结束日期。")
                return
            query["start"] = QDateTime(self.start.date(), QTime(0, 0)).toSecsSinceEpoch()
            query["end"] = QDateTime(self.end.date().addDays(1), QTime(0, 0)).toSecsSinceEpoch()
        self.query = query
        self.fetch(0)

    def prepare_record(self, identifier):
        self.focus_id = identifier
        self.point.clear()
        self.state.setCurrentIndex(self.state.findData("pending"))
        self.source.setCurrentIndex(0)
        with QSignalBlocker(self.trash):
            self.trash.setChecked(False)
        self.dated.setChecked(False)
        self.query = {"identifier": identifier}
        self.fetch(0)

    def prepare_day(self, day):
        self.focus_id = None
        self.point.clear()
        self.state.setCurrentIndex(0)
        self.source.setCurrentIndex(0)
        with QSignalBlocker(self.trash):
            self.trash.setChecked(False)
        self.dated.setChecked(True)
        self.start.setDate(day)
        self.end.setDate(day)
        self.apply_filters()

    def fetch(self, offset=None):
        offset = self.offset if offset is None else offset
        if "records" in self.pending:
            self.queued_offset = offset
            return
        query = {**self.query, "offset": offset}

        def show(data):
            if self.queued_offset is None:
                self.show_records(data, offset)

        def settled():
            if self.queued_offset is not None:
                next_offset, self.queued_offset = self.queued_offset, None
                self.fetch(next_offset)
            self.update_buttons()

        self.submit("records", lambda _: self.client.get("alerts", params=query),
                    show, self.message.setText, settled=settled)
        self.update_buttons()

    def show_records(self, items, offset):
        if not items and offset:
            self.fetch(offset - 100)
            return
        self.rows, self.offset = items, offset
        self.table.clearSelection()
        self.table.setRowCount(0)
        self.table.setRowCount(len(items))
        for row, item in enumerate(items):
            values = (time_text(item["created"]), item["point"], SOURCES.get(item["source_kind"], "未知"),
                      REVIEWS[item["status"]])
            for column, text in enumerate(values):
                self.table.setItem(row, column, QTableWidgetItem(text))
        self.message.setText(f"第 {offset // 100 + 1} 页 · {len(items)} 条记录" if items else "没有符合条件的告警。")
        self.show_detail(-1)
        if self.focus_id:
            key, self.focus_id = self.focus_id, None
            for row, item in enumerate(items):
                if item["id"] == key:
                    self.table.setCurrentCell(row, 0)
                    break

    def selected(self):
        return [self.rows[index.row()] for index in self.table.selectionModel().selectedRows()
                if index.row() < len(self.rows)]

    def update_buttons(self):
        trash = self.query.get("trash", False)
        busy = bool({"records", "change"} & self.pending)
        selection = self.selected()
        for action, button in self.actions.items():
            button.setVisible(trash == (action in {"restore", "delete"}))
            valid = any(item["status"] == "pending" for item in selection) if action in {"confirm", "dismiss"} else bool(selection)
            button.setEnabled(valid and not busy)
        self.apply.setEnabled(not busy)
        self.trash.setEnabled(not busy)
        self.previous.setEnabled(self.offset > 0 and not busy)
        self.next.setEnabled(len(self.rows) == 100 and not busy)
        self.export.setEnabled(bool(self.rows) and not busy and "export" not in self.pending)
        self.export_selected.setEnabled(bool(selection) and not busy and "export" not in self.pending)

    def show_detail(self, row, *_):
        self.preview.reset()
        self.detail.clear()
        self.evidence_id = None
        if not 0 <= row < len(self.rows):
            return
        item = self.rows[row]
        key = self.evidence_id = item["id"]
        self.detail.setText(f'{item["point"]} · {time_text(item["created"])}\n模型 {item["model"]}\n备注 {item["note"] or "—"}')

        def show(jpeg):
            if self.evidence_id == key:
                self.preview.show_jpeg(jpeg)

        def failed(message):
            if self.evidence_id == key:
                self.preview.reset(message)

        self.submit("evidence-" + key, lambda _: self.client.image(f"alerts/{key}/image"), show, failed)

    def change(self, action):
        items = self.selected()
        note = None
        if action in {"confirm", "dismiss"}:
            items = [item for item in items if item["status"] == "pending"]
            note, accepted = QInputDialog.getText(self, self.actions[action].text(), "处置备注（可选）")
            if not accepted:
                return
            if len(note) > 500:
                self.message.setText("备注最多 500 字。")
                return
        if not items:
            return
        if action in {"trash", "delete"}:
            message = f"处理选中的 {len(items)} 条记录？"
            if action == "delete":
                message += "\n记录及截图将永久删除，无法恢复。"
            if QMessageBox.question(self, self.actions[action].text(), message) != QMessageBox.StandardButton.Yes:
                return
        payload = {"ids": [item["id"] for item in items], "action": action, "note": note}

        def done(result):
            if not result["changed"]:
                QMessageBox.information(self, "记录已更新", "选中的记录状态已变化，请查看刷新后的列表。")
            self.fetch()

        self.submit("change", lambda _: self.client.post("alerts/change", json=payload),
                    done, self.message.setText, settled=self.update_buttons)
        self.update_buttons()

    def export_csv(self, selected=None):
        name, _ = QFileDialog.getSaveFileName(self, "导出查询结果", "告警记录.csv", "CSV (*.csv)")
        if not name:
            return
        query = self.query.copy()

        def write(_):
            path = Path(name)
            temp = path.with_name(path.name + ".tmp")
            try:
                with temp.open("x", newline="", encoding="utf-8-sig") as stream:
                    writer = csv.writer(stream)
                    writer.writerow(["时间", "点位", "来源", "状态", "模型", "备注"])
                    offset = 0
                    while True:
                        rows = selected if selected is not None else self.client.get(
                            "alerts", params={**query, "offset": offset})
                        for item in rows:
                            writer.writerow([time_text(item["created"]), csv_text(item["point"]),
                                             SOURCES.get(item["source_kind"], "未知"), REVIEWS[item["status"]],
                                             csv_text(item["model"]), csv_text(item["note"])])
                        if selected is not None or len(rows) < 100:
                            break
                        offset += 100
                temp.replace(path)
            except FileExistsError:
                raise RuntimeError("已有同名临时文件，请换一个导出文件名。") from None
            except Exception:
                temp.unlink(missing_ok=True)
                raise
            return name

        self.submit("export", write, lambda path: self.message.setText(f"已导出 {path}"),
                    self.message.setText, settled=self.update_buttons)
        self.update_buttons()
