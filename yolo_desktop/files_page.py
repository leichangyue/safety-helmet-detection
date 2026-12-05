import base64
from pathlib import Path
from threading import Event

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QCheckBox, QFileDialog, QHBoxLayout, QLabel, QListWidget, QListWidgetItem, QMessageBox, QProgressBar,
    QPushButton, QSplitter,
)

from .tasks import AsyncPage
from .widgets import Preview, page_layout


EXTENSIONS = {".jpg", ".jpeg", ".png", ".bmp", ".webp"}


class FilesPage(AsyncPage):
    def __init__(self, client):
        super().__init__(client)
        self.cancel = Event()
        self.results = []
        self.setAcceptDrops(True)
        layout = page_layout(self, "图片检测", "选择图片开始检测，也可以直接拖入图片。")
        self.heading = layout.itemAt(0).widget()
        self.description = layout.itemAt(1).widget()
        row = QHBoxLayout()
        self.images = QPushButton("选择图片")
        self.images.setObjectName("accent")
        self.folder = QPushButton("选择文件夹")
        self.folder.setObjectName("accent")
        self.stop = QPushButton("停止批量处理")
        self.save = QPushButton("保存选中标注图")
        for button in (self.images, self.folder, self.stop, self.save):
            row.addWidget(button)
        self.violations_only = QCheckBox("仅看疑似违规")
        row.addWidget(self.violations_only)
        row.addStretch()
        layout.addLayout(row)
        self.message = QLabel()
        self.message.setWordWrap(True)
        self.progress = QProgressBar()
        self.progress.hide()
        layout.addWidget(self.message)
        layout.addWidget(self.progress)
        splitter = QSplitter()
        self.list = QListWidget()
        self.preview = Preview("选择一张检测结果")
        splitter.addWidget(self.list)
        splitter.addWidget(self.preview)
        splitter.setSizes([320, 760])
        self.list.hide()
        layout.addWidget(splitter, 1)
        self.stop.setEnabled(False)
        self.save.setEnabled(False)
        self.images.clicked.connect(self.choose_images)
        self.folder.clicked.connect(self.choose_folder)
        self.stop.clicked.connect(self.cancel.set)
        self.save.clicked.connect(self.save_result)
        self.list.currentRowChanged.connect(self.show_result)
        self.violations_only.toggled.connect(self.filter_results)
        self.set_kind("images")

    def set_kind(self, kind):
        folder = kind == "folder"
        self.heading.setText("文件夹检测" if folder else "图片检测")
        self.description.setText("选择或拖入一个图片文件夹。" if folder else "选择或拖入一张或多张图片。")
        self.images.setVisible(not folder)
        self.folder.setVisible(folder)

    def dragEnterEvent(self, event):
        if event.mimeData().hasUrls() and all(url.isLocalFile() for url in event.mimeData().urls()):
            event.acceptProposedAction()

    def dropEvent(self, event):
        paths = [Path(url.toLocalFile()) for url in event.mimeData().urls()]
        if "batch" in self.pending:
            self.message.setText("正在处理图片，请先完成或停止当前批次。")
        elif len(paths) == 1 and paths[0].is_dir():
            self.inspect_folder(paths[0])
        elif paths and all(path.suffix.lower() in EXTENSIONS and path.is_file() for path in paths):
            self.run_batch(lambda: paths)
        else:
            self.message.setText("请拖入图片或一个图片文件夹。")
        event.acceptProposedAction()

    def choose_images(self):
        names, _ = QFileDialog.getOpenFileNames(self, "选择图片", "", "图片 (*.jpg *.jpeg *.png *.bmp *.webp)")
        if names:
            self.run_batch(lambda: [Path(name) for name in names])

    def choose_folder(self):
        directory = QFileDialog.getExistingDirectory(self, "选择图片文件夹")
        if directory:
            self.inspect_folder(Path(directory))

    def inspect_folder(self, directory):
        self.run_batch(lambda: sorted(path for path in directory.rglob("*")
                                      if path.suffix.lower() in EXTENSIONS and path.is_file()))

    def run_batch(self, select):
        self.cancel.clear()
        self.results.clear()
        self.list.clear()
        self.list.hide()
        self.preview.reset()
        self.progress.setRange(0, 0)
        self.progress.show()
        self.message.setText("正在读取文件")
        self.images.setEnabled(False)
        self.folder.setEnabled(False)
        self.stop.setEnabled(True)

        def run(report):
            files = select()
            report((len(files), None))
            for path in files:
                if self.cancel.is_set():
                    break
                try:
                    data = self.client.upload("images", path)
                    result = path, base64.b64decode(data["jpeg"]), data["violation"], None
                except (RuntimeError, OSError, ValueError) as error:
                    result = path, None, False, str(error)
                report((len(files), result))
            return len(files)

        self.submit("batch", run, self.complete, self.message.setText,
                    progress=self.append_result, settled=self.end_batch)

    def append_result(self, update):
        size, item = update
        if item is None:
            self.progress.setRange(0, max(size, 1))
            self.progress.setValue(0)
            return
        self.results.append(item)
        self.list.show()
        self.append_list_item(len(self.results) - 1)
        self.progress.setValue(len(self.results))
        if self.list.currentRow() < 0 and self.list.count():
            self.list.setCurrentRow(0)

    def append_list_item(self, index):
        item = self.results[index]
        path, _, violation, error = item
        if self.violations_only.isChecked() and not violation:
            return
        state = "失败" if error else "疑似违规" if violation else "未检出违规"
        entry = QListWidgetItem(f"{state}  ·  {path.name}")
        entry.setData(Qt.ItemDataRole.UserRole, index)
        self.list.addItem(entry)

    def filter_results(self):
        self.list.clear()
        for index in range(len(self.results)):
            self.append_list_item(index)
        if self.list.count():
            self.list.setCurrentRow(0)

    def complete(self, total):
        if not total:
            self.message.setText("文件夹内未找到支持的图片。")
        else:
            errors = sum(item[3] is not None for item in self.results)
            self.message.setText(f"已处理 {len(self.results)} / {total} 张，失败 {errors} 张。")

    def end_batch(self):
        self.images.setEnabled(True)
        self.folder.setEnabled(True)
        self.stop.setEnabled(False)

    def show_result(self, row):
        if row < 0:
            self.save.setEnabled(False)
            self.preview.reset()
            return
        path, jpeg, _, error = self.results[self.list.item(row).data(Qt.ItemDataRole.UserRole)]
        self.preview.reset(error)
        if jpeg:
            self.preview.show_jpeg(jpeg)
        self.message.setText(str(path))
        self.save.setEnabled(bool(jpeg))

    def save_result(self):
        item = self.list.currentItem()
        if item is None:
            return
        path, jpeg, _, _ = self.results[item.data(Qt.ItemDataRole.UserRole)]
        filename, _ = QFileDialog.getSaveFileName(self, "保存标注图", path.stem + "-检测.jpg", "JPEG (*.jpg)")
        if filename:
            try:
                Path(filename).write_bytes(jpeg)
            except OSError as error:
                QMessageBox.warning(self, "保存失败", str(error))

