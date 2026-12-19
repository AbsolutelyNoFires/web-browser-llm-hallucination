"""Endpoint settings: persisted with QSettings, edited in a small dialog."""

from __future__ import annotations

from dataclasses import asdict, fields

from PySide6.QtCore import QObject, QSettings, Qt, QThread, Signal
from PySide6.QtWidgets import (
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QDoubleSpinBox,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QSpinBox,
    QVBoxLayout,
)

from .llm import ChatClient, EndpointConfig, LLMError


def load_config() -> EndpointConfig:
    store = QSettings()
    cfg = EndpointConfig()
    for f in fields(EndpointConfig):
        default = getattr(cfg, f.name)
        value = store.value(f"endpoint/{f.name}", default)
        try:
            setattr(cfg, f.name, type(default)(value))
        except (TypeError, ValueError):
            pass
    return cfg


def save_config(cfg: EndpointConfig) -> None:
    store = QSettings()
    for name, value in asdict(cfg).items():
        store.setValue(f"endpoint/{name}", value)


class _ModelFetcher(QThread):
    done = Signal(list, str)  # models, error

    def __init__(self, cfg: EndpointConfig, parent: QObject) -> None:
        super().__init__(parent)
        self.cfg = cfg

    def run(self) -> None:
        try:
            self.done.emit(ChatClient().list_models(self.cfg), "")
        except LLMError as exc:
            self.done.emit([], str(exc))


class SettingsDialog(QDialog):
    def __init__(self, cfg: EndpointConfig, parent=None) -> None:
        super().__init__(parent)
        self.setWindowTitle("Settings")
        self.setMinimumWidth(480)
        self._fetcher: _ModelFetcher | None = None

        self.base_url = QLineEdit(cfg.base_url)
        self.base_url.setPlaceholderText("http://localhost:11434/v1")
        self.api_key = QLineEdit(cfg.api_key)
        self.api_key.setEchoMode(QLineEdit.EchoMode.Password)
        self.api_key.setPlaceholderText("Optional for local servers")
        self.model = QComboBox()
        self.model.setEditable(True)
        self.model.setCurrentText(cfg.model)
        self.model.lineEdit().setPlaceholderText("e.g. llama3.1, gpt-4o-mini")
        self.test_button = QPushButton("Test connection")
        self.test_button.clicked.connect(self._test)
        model_row = QHBoxLayout()
        model_row.addWidget(self.model, 1)
        model_row.addWidget(self.test_button)

        self.temperature = QDoubleSpinBox()
        self.temperature.setRange(0.0, 2.0)
        self.temperature.setSingleStep(0.1)
        self.temperature.setValue(cfg.temperature)
        self.max_tokens = QSpinBox()
        self.max_tokens.setRange(256, 128000)
        self.max_tokens.setSingleStep(512)
        self.max_tokens.setValue(cfg.max_tokens)
        self.timeout = QSpinBox()
        self.timeout.setRange(10, 3600)
        self.timeout.setSuffix(" s")
        self.timeout.setValue(cfg.timeout)

        self.status = QLabel("Any OpenAI-compatible endpoint works: OpenAI, Ollama, LM Studio, llama.cpp, vLLM…")
        self.status.setWordWrap(True)
        self.status.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)

        form = QFormLayout()
        form.addRow("Endpoint URL", self.base_url)
        form.addRow("API key", self.api_key)
        form.addRow("Model", model_row)
        form.addRow("Temperature", self.temperature)
        form.addRow("Max tokens", self.max_tokens)
        form.addRow("Timeout", self.timeout)

        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Save | QDialogButtonBox.StandardButton.Cancel)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)

        layout = QVBoxLayout(self)
        layout.addLayout(form)
        layout.addWidget(self.status)
        layout.addWidget(buttons)

    def config(self) -> EndpointConfig:
        return EndpointConfig(
            base_url=self.base_url.text().strip(),
            api_key=self.api_key.text().strip(),
            model=self.model.currentText().strip(),
            temperature=self.temperature.value(),
            max_tokens=self.max_tokens.value(),
            timeout=self.timeout.value(),
        )

    def done(self, result: int) -> None:
        if self._fetcher is not None and self._fetcher.isRunning():
            self._fetcher.wait()  # list_models times out after 10 s
        super().done(result)

    def _test(self) -> None:
        self.test_button.setEnabled(False)
        self.status.setText("Knocking on the endpoint's door…")
        self._fetcher = _ModelFetcher(self.config(), self)
        self._fetcher.done.connect(self._tested)
        self._fetcher.start()

    def _tested(self, models: list, error: str) -> None:
        self.test_button.setEnabled(True)
        if error:
            self.status.setText(f"❌ {error}")
            return
        current = self.model.currentText()
        self.model.clear()
        self.model.addItems(models)
        self.model.setCurrentText(current or (models[0] if models else ""))
        self.status.setText(f"✅ Connected. {len(models)} model(s) available." if models else "✅ Connected (the server listed no models).")
