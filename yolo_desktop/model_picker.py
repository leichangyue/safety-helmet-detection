from PySide6.QtCore import QSignalBlocker, Qt
from PySide6.QtWidgets import QComboBox, QFileDialog, QHBoxLayout, QLabel

from .tasks import AsyncPage


class ModelPicker(AsyncPage):
    def __init__(self, client, local, blocks_switch):
        super().__init__(client)
        self.local = local
        self.blocks_switch = blocks_switch
        self.catalog = None
        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        self.models = QComboBox()
        self.models.setAccessibleName("检测模型")
        self.models.setMinimumWidth(228)
        self.models.setMaximumWidth(380)
        self.models.addItem("正在读取模型…")
        self.models.setEnabled(False)
        self.notice = QLabel()
        self.notice.setTextFormat(Qt.TextFormat.PlainText)
        self.notice.setWordWrap(True)
        layout.addWidget(QLabel("检测模型"))
        layout.addWidget(self.models)
        layout.addWidget(self.notice, 1)
        self.models.activated.connect(self.choose)

    def refresh(self):
        if "switch" not in self.pending:
            self.submit("catalog", lambda _: self.client.get("models"), self.show_catalog, self.offline)

    def offline(self, message):
        self.models.setEnabled(False)
        self.notice.setText(message)

    def show_catalog(self, catalog):
        if "switch" in self.pending:
            return
        if catalog == self.catalog and self.models.isEnabled():
            return
        self.restore(catalog)

    def restore(self, catalog):
        self.catalog = catalog
        active = catalog["active"]
        names = [active] + [name for name in catalog["available"] if name != active]
        with QSignalBlocker(self.models):
            self.models.clear()
            for name in names:
                label = self.models.fontMetrics().elidedText(name, Qt.TextElideMode.ElideMiddle, 190)
                self.models.addItem(label, name)
                self.models.setItemData(self.models.count() - 1, name, Qt.ItemDataRole.ToolTipRole)
            if self.local and catalog["local_import"]:
                self.models.addItem("导入本地模型…", None)
            self.models.setCurrentIndex(0)
        self.models.setToolTip(active)
        self.models.setEnabled(True)

    def choose(self, index):
        name = self.models.itemData(index)
        if name == self.catalog["active"]:
            return
        if self.blocks_switch():
            self.notice.setText("请先暂停实时检测，并结束当前文件任务。")
            self.restore(self.catalog)
            return
        payload = {"name": name}
        if name is None:
            path, _ = QFileDialog.getOpenFileName(self, "选择可信的本地权重", "", "YOLO 权重 (*.pt)")
            if not path:
                self.restore(self.catalog)
                return
            payload = {"local_path": path}
        self.models.setEnabled(False)
        self.notice.setText("正在加载模型…")

        def done(data):
            self.restore({**self.catalog, "active": data["active"]})
            self.notice.setText("模型已切换")

        def failed(message):
            self.restore(self.catalog)
            self.notice.setText(message)

        self.submit("switch", lambda _: self.client.post("models", json=payload, timeout=90), done, failed)
