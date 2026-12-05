import json

from PySide6.QtCore import QSignalBlocker, QTimer, Qt
from PySide6.QtWidgets import (
    QCheckBox, QDoubleSpinBox, QGridLayout, QHBoxLayout, QLabel, QPlainTextEdit, QPushButton,
    QSlider, QVBoxLayout, QWidget,
)

from .model_picker import ModelPicker
from .tasks import AsyncPage
from .widgets import page_layout, section_panel


AUDIO_STATES = {"disabled": "已关闭", "starting": "正在初始化", "ready": "可播报",
                "unavailable": "不可用，请查看服务日志"}


class SettingsPage(AsyncPage):
    def __init__(self, client, service, settings, blocks_switch):
        super().__init__(client)
        self.service = service
        self.settings = settings
        layout = page_layout(self, "设置", "播报由检测主机发出。检测视频时仅保存告警记录。")
        self.connection = QLabel("服务地址  " + service.url)
        self.model = QLabel("模型状态待确认")
        self.model.setWordWrap(True)
        self.status = QLabel("正在连接检测服务")
        self.message = QLabel()
        self.message.setWordWrap(True)
        self.model_picker = ModelPicker(client, not service.external, blocks_switch)
        detection, detection_layout = section_panel("模型与检测规则")
        detection_layout.addWidget(self.model_picker)
        policy = QGridLayout()
        policy.setColumnStretch(1, 1)
        self.fields = {}
        for index, (key, label, low, high, default, step) in enumerate((
            ("confidence", "置信度", .05, .99, .5, .05),
            ("alert_seconds", "持续时间（秒）", .5, 60, 3, .5),
            ("speech_interval", "播报间隔（秒）", 0, 120, 10, 1),
        )):
            field = self.fields[key] = QDoubleSpinBox(minimum=low, maximum=high, value=default,
                                                      singleStep=step, decimals=2)
            field.setAccessibleName(label)
            policy.addWidget(QLabel(label), index, 0)
            if key == "confidence":
                slider = QSlider(Qt.Orientation.Horizontal)
                slider.setRange(5, 99)
                slider.setValue(50)
                slider.setAccessibleName("置信度滑条")
                slider.setMinimumWidth(75)
                slider.valueChanged.connect(lambda value, spin=field: spin.setValue(value / 100))
                field.valueChanged.connect(lambda value, slider=slider: slider.setValue(round(value * 100)))
                policy.addWidget(slider, index, 1)
            policy.addWidget(field, index, 2)
        self.save_policy = QPushButton("应用检测设置")
        self.save_policy.setEnabled(False)
        policy.addWidget(self.save_policy, 3, 2)
        detection_layout.addLayout(policy)
        layout.addWidget(detection)
        self.policy_loaded = False
        row = QHBoxLayout()
        self.audio = QCheckBox("启用现场语音")
        self.audio.setEnabled(False)
        self.test = QPushButton("语音试听")
        self.test.setEnabled(False)
        self.restart = QPushButton("启动本地服务")
        self.restart.setVisible(not service.external)
        for widget in (self.audio, self.test, self.status):
            row.addWidget(widget)
        row.addStretch()
        voice, voice_layout = section_panel("现场播报")
        voice_layout.addLayout(row)
        layout.addWidget(voice)
        layout.addWidget(self.message)
        details_button = QPushButton("诊断信息")
        details_button.setCheckable(True)
        layout.addWidget(details_button)
        details = QWidget()
        details_layout = QVBoxLayout(details)
        details_layout.addWidget(self.connection)
        details_layout.addWidget(self.model)
        if not service.external:
            details_layout.addWidget(self.restart)
        self.logs = QPlainTextEdit(readOnly=True)
        self.logs.setPlainText(service.log or ("服务日志由远程主机管理。" if service.external else ""))
        details_layout.addWidget(self.logs, 1)
        layout.addWidget(details)
        layout.addStretch(1)
        details.hide()
        details_button.toggled.connect(details.setVisible)
        service.log_changed.connect(self.update_log)
        self.restart.clicked.connect(service.start)
        self.audio.toggled.connect(self.configure)
        self.save_policy.clicked.connect(self.configure_policy)
        self.test.clicked.connect(self.test_audio)
        self.timer = QTimer(self, interval=1200)
        self.timer.timeout.connect(self.refresh)
        self.timer.start()

    def update_log(self, text):
        self.logs.setPlainText(text)
        bar = self.logs.verticalScrollBar()
        bar.setValue(bar.maximum())

    def refresh(self):
        if not self.isVisible() or "configure" in self.pending:
            return
        self.model_picker.refresh()
        self.submit("info", lambda _: self.client.get("info"), self.show_info, self.offline)

    def show_info(self, info):
        if "configure" in self.pending:
            return
        availability = "权重文件可用" if info["weights_present"] else "找不到权重文件"
        self.model.setText(f'{info["model"]} · {availability}')
        self.restart.setEnabled(False)
        if info.get("alert_history_version", 0) < 2:
            self.offline("远程服务版本过旧，请更新后重试。")
            return
        self.show_audio(info["audio"])
        if not self.policy_loaded:
            self.submit("policy", lambda _: self.client.get("settings"), self.load_policy,
                        self.message.setText)

    def load_policy(self, values):
        for key, field in self.fields.items():
            field.setValue(values[key])
        self.policy_loaded = True
        self.save_policy.setEnabled(True)

    def configure_policy(self):
        values = {name: field.value() for name, field in self.fields.items()}
        self.save_policy.setEnabled(False)

        def done(result):
            self.load_policy(result)
            if not self.service.external:
                self.settings.setValue("detection", json.dumps(result))
            self.message.setText("检测设置已应用。")

        def failed(message):
            self.message.setText(message)
            self.save_policy.setEnabled(True)

        self.submit("apply-policy", lambda _: self.client.patch("settings", json=values),
                    done, failed)

    def show_audio(self, status):
        with QSignalBlocker(self.audio):
            self.audio.setChecked(status["enabled"])
        self.audio.setEnabled(True)
        self.status.setText(AUDIO_STATES.get(status["state"], "状态未知"))
        self.test.setEnabled(status["state"] == "ready")

    def offline(self, message):
        self.audio.setEnabled(False)
        self.test.setEnabled(False)
        self.save_policy.setEnabled(False)
        self.policy_loaded = False
        self.restart.setEnabled(True)
        self.status.setText(message)

    def configure(self, enabled):
        self.audio.setEnabled(False)
        self.message.clear()

        def done(result):
            if not self.service.external:
                self.settings.setValue("audio", result["enabled"])
            self.show_audio(result)

        self.submit("configure", lambda _: self.client.patch("audio", json={"enabled": enabled}),
                    done, self.offline)

    def test_audio(self):
        self.submit("audio-test", lambda _: self.client.post("audio/test"),
                    lambda _: self.message.setText("已提交试听，请确认主机扬声器有声音。"),
                    self.message.setText)
