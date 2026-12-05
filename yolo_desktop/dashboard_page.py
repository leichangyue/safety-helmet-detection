from PySide6.QtCore import QDate, Qt, Signal
from PySide6.QtWidgets import (
    QHBoxLayout, QLabel, QListWidget, QListWidgetItem, QProgressBar, QPushButton, QSizePolicy,
)

from .tasks import AsyncPage
from .widgets import REVIEWS, SOURCES, page_layout, section_panel, time_text


class DashboardPage(AsyncPage):
    day_requested = Signal(QDate)
    record_requested = Signal(str)

    def __init__(self, client):
        super().__init__(client)
        layout = page_layout(self, "数据看板", "查看告警变化、处置进度和待处理记录。")
        cards = QHBoxLayout()
        cards.setSpacing(12)
        self.values = {}
        for key, name, hint in (
            ("today", "今日告警", "今天生成的告警"),
            ("pending", "待处理", "仍待核实的告警"),
            ("reviewed_today", "今日已处理", "今天确认或标为误报"),
        ):
            card, content = section_panel(name)
            value = self.values[key] = QLabel("—")
            value.setObjectName("metricWarning" if key == "pending" else "metric")
            footnote = QLabel(hint)
            footnote.setObjectName("muted")
            content.addWidget(value)
            content.addWidget(footnote)
            cards.addWidget(card, 1)
        layout.addLayout(cards)
        body = QHBoxLayout()
        body.setSpacing(12)
        chart, trend = section_panel("近 7 天告警")
        trend.setSpacing(9)
        self.days = []
        for _ in range(7):
            row = QHBoxLayout()
            button = QPushButton("—")
            button.setEnabled(False)
            button.setObjectName("chartDay")
            bar = QProgressBar(textVisible=False)
            bar.setObjectName("trendBar")
            bar.setRange(0, 1)
            bar.setValue(0)
            bar.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
            number = QLabel("—")
            number.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
            number.setMinimumWidth(35)
            row.addWidget(button)
            row.addWidget(bar, 1)
            row.addWidget(number)
            trend.addLayout(row)
            button.clicked.connect(lambda _, target=button: self.day_requested.emit(target.property("date")))
            self.days.append((button, bar, number))
        trend.addStretch()
        body.addWidget(chart, 3)
        summary, summary_layout = section_panel("待处理最久")
        self.pending_list = QListWidget()
        self.pending_list.setMinimumHeight(110)
        self.pending_list.setMaximumHeight(184)
        self.pending_list.itemActivated.connect(
            lambda item: self.record_requested.emit(item.data(Qt.ItemDataRole.UserRole)))
        summary_layout.addWidget(self.pending_list, 1)
        self.empty = QLabel("暂无待处理告警")
        self.empty.setObjectName("muted")
        summary_layout.addWidget(self.empty)
        self.statuses = QLabel()
        self.statuses.setWordWrap(True)
        summary_layout.addWidget(self.statuses)
        self.sources = QLabel()
        self.sources.setWordWrap(True)
        self.sources.setObjectName("muted")
        summary_layout.addWidget(self.sources)
        body.addWidget(summary, 2)
        layout.addLayout(body)
        self.message = QLabel("正在读取统计…")
        self.message.setObjectName("muted")
        layout.addWidget(self.message)
        layout.addStretch(1)

    def refresh(self):
        self.submit("stats", lambda _: self.client.get("alerts/statistics"),
                    self.show_statistics, self.message.setText)

    def show_statistics(self, data):
        for key, label in self.values.items():
            label.setText(str(data[key]))
        largest = max(1, *(entry["total"] for entry in data["days"]))
        for (button, bar, number), item in zip(self.days, data["days"]):
            day = QDate.fromString(item["date"], "yyyy-MM-dd")
            button.setText(day.toString("MM-dd"))
            button.setProperty("date", day)
            button.setToolTip(day.toString("yyyy-MM-dd") + " 的告警记录")
            button.setEnabled(True)
            bar.setRange(0, largest)
            bar.setValue(item["total"])
            number.setText(str(item["total"]))
        self.pending_list.clear()
        for record in data["oldest_pending"]:
            item = QListWidgetItem(f'{record["point"]}\n{time_text(record["created"])}')
            item.setData(Qt.ItemDataRole.UserRole, record["id"])
            self.pending_list.addItem(item)
        has_pending = self.pending_list.count() > 0
        self.pending_list.setVisible(has_pending)
        self.empty.setVisible(not has_pending)
        counts = "  ·  ".join(f'{label} {data["statuses"].get(key, 0)}' for key, label in REVIEWS.items())
        self.statuses.setText("全部记录  " + counts)
        sources = "  ·  ".join(f"{SOURCES.get(key, '旧记录')} {value}" for key, value in sorted(data["sources"].items()))
        self.sources.setText("近 7 天来源  " + (sources or "暂无"))
        self.message.setText("按检测主机日期统计，回收站记录已排除。")
