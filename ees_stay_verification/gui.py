from __future__ import annotations

import asyncio
import os
import re
import sys
import threading
from datetime import date
from typing import Any

import pycountry
from pydantic import ValidationError
from PySide6.QtCore import QDate, QSettings, QSize, Qt, QThread, QTimer, Signal
from PySide6.QtGui import QAction, QCloseEvent, QColor, QFont, QPalette
from PySide6.QtWidgets import (
    QApplication,
    QCheckBox,
    QComboBox,
    QDateEdit,
    QDialog,
    QDialogButtonBox,
    QFormLayout,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMainWindow,
    QMessageBox,
    QProgressBar,
    QPushButton,
    QStackedWidget,
    QStyle,
    QVBoxLayout,
    QWidget,
)

from .browser import BrowserAutomationError
from .history import HistoryError
from .parser import readable_value
from .profiles import ProfileRepository, ProfileStoreError, UserProfile, create_profile
from .verification import VerificationResult, VerificationService

WINDOW_TITLE = "EES Stay Verification"
MEMBER_STATE_CODES = {
    "AUT",
    "BEL",
    "BGR",
    "CHE",
    "CZE",
    "DEU",
    "DNK",
    "ESP",
    "EST",
    "FIN",
    "FRA",
    "GRC",
    "HRV",
    "HUN",
    "ISL",
    "ITA",
    "LIE",
    "LTU",
    "LUX",
    "LVA",
    "MLT",
    "NLD",
    "NOR",
    "POL",
    "PRT",
    "ROU",
    "SVK",
    "SVN",
    "SWE",
}


class VerificationThread(QThread):
    progress = Signal(str)
    succeeded = Signal(object)
    failed = Signal(str)
    cancelled = Signal()

    def __init__(self, service: VerificationService, profile: UserProfile) -> None:
        super().__init__()
        self.service = service
        self.profile = profile
        self._loop: asyncio.AbstractEventLoop | None = None
        self._task: asyncio.Task[VerificationResult] | None = None
        self._cancel_requested = threading.Event()

    def run(self) -> None:
        self._loop = asyncio.new_event_loop()
        asyncio.set_event_loop(self._loop)
        self._task = self._loop.create_task(self.service.verify(self.profile, self.progress.emit))
        if self._cancel_requested.is_set():
            self._task.cancel()
        try:
            result = self._loop.run_until_complete(self._task)
        except asyncio.CancelledError:
            self.cancelled.emit()
        except (BrowserAutomationError, HistoryError, ValidationError) as exc:
            self.failed.emit(str(exc))
        except Exception as exc:
            self.failed.emit(f"Непредвиденная ошибка: {exc}")
        else:
            self.succeeded.emit(result)
        finally:
            self._task = None
            self._loop.close()
            self._loop = None

    def cancel(self) -> None:
        self._cancel_requested.set()
        if self._loop is not None and self._task is not None:
            self._loop.call_soon_threadsafe(self._task.cancel)


class ProfileDialog(QDialog):
    def __init__(self, parent: QWidget | None = None, profile: UserProfile | None = None) -> None:
        super().__init__(parent)
        self.profile = profile
        self.setWindowTitle("Новый пользователь" if profile is None else "Редактирование пользователя")
        self.setMinimumWidth(520)

        self.name_edit = QLineEdit()
        self.name_edit.setPlaceholderText("Например, Анна")

        self.document_type_combo = QComboBox()
        self.document_type_combo.addItem("Обычный паспорт", "P")

        self.passport_edit = QLineEdit()
        self.passport_edit.setPlaceholderText("Номер проездного документа")
        self.passport_edit.setEchoMode(QLineEdit.EchoMode.Password)

        self.show_passport = QCheckBox("Показывать номер")
        self.show_passport.toggled.connect(self._toggle_passport_visibility)

        self.issuing_country_combo = self._country_combo()
        self.member_state_combo = self._country_combo(member_states_only=True)

        today = QDate.currentDate()
        self.entry_date_edit = self._date_edit(today)
        self.exit_date_edit = self._date_edit(today.addDays(1))

        form = QFormLayout()
        form.setHorizontalSpacing(24)
        form.setVerticalSpacing(14)
        form.addRow("Имя пользователя", self.name_edit)
        form.addRow("Тип документа", self.document_type_combo)

        passport_layout = QVBoxLayout()
        passport_layout.setSpacing(4)
        passport_layout.addWidget(self.passport_edit)
        passport_layout.addWidget(self.show_passport)
        form.addRow("Номер паспорта", passport_layout)

        form.addRow("Страна выдачи", self.issuing_country_combo)
        form.addRow("Страна назначения", self.member_state_combo)
        form.addRow("Дата въезда", self.entry_date_edit)
        form.addRow("Дата выезда", self.exit_date_edit)

        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Save | QDialogButtonBox.StandardButton.Cancel
        )
        buttons.button(QDialogButtonBox.StandardButton.Save).setText("Сохранить")
        buttons.button(QDialogButtonBox.StandardButton.Cancel).setText("Отмена")
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 24, 24, 24)
        layout.setSpacing(22)
        layout.addLayout(form)
        layout.addWidget(buttons)

        if profile is not None:
            self._fill(profile)

    def accept(self) -> None:
        if not self.name_edit.text().strip():
            self._show_validation_error("Введите имя пользователя.")
            return
        if not self.passport_edit.text().strip():
            self._show_validation_error("Введите номер паспорта.")
            return
        if self._combo_code(self.issuing_country_combo) is None:
            self._show_validation_error("Выберите страну выдачи из списка.")
            return
        if self._combo_code(self.member_state_combo) is None:
            self._show_validation_error("Выберите страну назначения из списка.")
            return
        if self.exit_date_edit.date() < self.entry_date_edit.date():
            self._show_validation_error("Дата выезда не может быть раньше даты въезда.")
            return
        super().accept()

    def result_profile(self) -> UserProfile:
        profile = create_profile(
            name=self.name_edit.text(),
            document_type=str(self.document_type_combo.currentData()),
            passport_number=self.passport_edit.text(),
            issuing_country=self._combo_code(self.issuing_country_combo) or "",
            member_state=self._combo_code(self.member_state_combo) or "",
            entry_date=self._to_date(self.entry_date_edit.date()),
            exit_date=self._to_date(self.exit_date_edit.date()),
        )
        if self.profile is None:
            return profile
        return self.profile.with_changes(name=profile.name, config=profile.config)

    def _fill(self, profile: UserProfile) -> None:
        config = profile.config
        self.name_edit.setText(profile.name)
        self.passport_edit.setText(config.passport_number)
        self._select_code(self.document_type_combo, config.document_type)
        self._select_code(self.issuing_country_combo, config.issuing_country)
        self._select_code(self.member_state_combo, config.member_state)
        self.entry_date_edit.setDate(self._to_qdate(config.entry_date))
        self.exit_date_edit.setDate(self._to_qdate(config.exit_date))

    def _toggle_passport_visibility(self, checked: bool) -> None:
        mode = QLineEdit.EchoMode.Normal if checked else QLineEdit.EchoMode.Password
        self.passport_edit.setEchoMode(mode)

    def _show_validation_error(self, message: str) -> None:
        QMessageBox.warning(self, "Проверьте данные", message)

    @staticmethod
    def _country_combo(member_states_only: bool = False) -> QComboBox:
        combo = QComboBox()
        combo.setEditable(True)
        combo.setInsertPolicy(QComboBox.InsertPolicy.NoInsert)
        combo.setMaxVisibleItems(16)
        combo.lineEdit().setPlaceholderText("Начните вводить страну")

        countries = sorted(pycountry.countries, key=lambda country: country.name)
        for country in countries:
            code = country.alpha_3
            if member_states_only and code not in MEMBER_STATE_CODES:
                continue
            combo.addItem(f"{country.name} ({code})", code)
        combo.setCurrentIndex(-1)
        return combo

    @staticmethod
    def _date_edit(value: QDate) -> QDateEdit:
        editor = QDateEdit(value)
        editor.setCalendarPopup(True)
        editor.setDisplayFormat("dd.MM.yyyy")
        editor.setMinimumDate(QDate.currentDate().addYears(-1))
        editor.setMaximumDate(QDate.currentDate().addYears(10))
        return editor

    @staticmethod
    def _combo_code(combo: QComboBox) -> str | None:
        text = combo.currentText().strip().upper()
        direct_match = re.fullmatch(r"[A-Z]{3}", text)
        suffix_match = re.search(r"\(([A-Z]{3})\)$", text)
        if direct_match:
            return text
        if suffix_match:
            return suffix_match.group(1)

        current_index = combo.currentIndex()
        data = combo.currentData()
        if (
            current_index >= 0
            and isinstance(data, str)
            and combo.itemText(current_index) == combo.currentText()
        ):
            return data
        return None

    @staticmethod
    def _select_code(combo: QComboBox, code: str) -> None:
        index = combo.findData(code.upper())
        if index >= 0:
            combo.setCurrentIndex(index)
        else:
            combo.setEditText(code.upper())

    @staticmethod
    def _to_qdate(value: date) -> QDate:
        return QDate(value.year, value.month, value.day)

    @staticmethod
    def _to_date(value: QDate) -> date:
        return date(value.year(), value.month(), value.day())


class ProfilesPage(QWidget):
    create_requested = Signal()
    edit_requested = Signal()
    delete_requested = Signal()
    verify_requested = Signal()

    def __init__(self) -> None:
        super().__init__()
        title = QLabel("Пользователи")
        title.setObjectName("pageTitle")
        subtitle = QLabel("Выберите пользователя для проверки или добавьте нового.")
        subtitle.setObjectName("subtitle")

        self.list_widget = QListWidget()
        self.list_widget.setObjectName("profilesList")
        self.list_widget.setAlternatingRowColors(True)
        self.list_widget.itemDoubleClicked.connect(lambda _item: self.verify_requested.emit())
        self.list_widget.currentItemChanged.connect(self._selection_changed)

        self.empty_label = QLabel("Пока нет сохранённых пользователей")
        self.empty_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.empty_label.setObjectName("emptyLabel")

        list_stack = QStackedWidget()
        list_stack.addWidget(self.empty_label)
        list_stack.addWidget(self.list_widget)
        self.list_stack = list_stack

        self.create_button = QPushButton("Новый пользователь")
        self.create_button.setIcon(self.style().standardIcon(QStyle.StandardPixmap.SP_FileDialogNewFolder))
        self.create_button.clicked.connect(self.create_requested)

        self.edit_button = QPushButton("Редактировать")
        self.edit_button.clicked.connect(self.edit_requested)

        self.delete_button = QPushButton()
        self.delete_button.setIcon(self.style().standardIcon(QStyle.StandardPixmap.SP_TrashIcon))
        self.delete_button.setToolTip("Удалить пользователя")
        self.delete_button.setFixedSize(40, 40)
        self.delete_button.clicked.connect(self.delete_requested)

        self.verify_button = QPushButton("Начать проверку")
        self.verify_button.setObjectName("primaryButton")
        self.verify_button.setIcon(self.style().standardIcon(QStyle.StandardPixmap.SP_ArrowForward))
        self.verify_button.clicked.connect(self.verify_requested)

        actions = QHBoxLayout()
        actions.setSpacing(10)
        actions.addWidget(self.create_button)
        actions.addWidget(self.edit_button)
        actions.addWidget(self.delete_button)
        actions.addStretch()
        actions.addWidget(self.verify_button)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(36, 32, 36, 32)
        layout.setSpacing(18)
        layout.addWidget(title)
        layout.addWidget(subtitle)
        layout.addSpacing(4)
        layout.addWidget(list_stack, 1)
        layout.addLayout(actions)
        self._selection_changed()

    def set_profiles(self, profiles: list[UserProfile], selected_id: str | None = None) -> None:
        self.list_widget.clear()
        selected_row = 0
        for row, profile in enumerate(profiles):
            passport = profile.config.passport_number
            masked_passport = f"•••• {passport[-4:]}" if len(passport) > 4 else "••••"
            item = QListWidgetItem(
                f"{profile.name}\n"
                f"{profile.config.issuing_country}  ·  {masked_passport}  ·  "
                f"{profile.config.entry_date:%d.%m.%Y} - {profile.config.exit_date:%d.%m.%Y}"
            )
            item.setData(Qt.ItemDataRole.UserRole, profile)
            item.setSizeHint(QSize(0, 66))
            self.list_widget.addItem(item)
            if selected_id == str(profile.id):
                selected_row = row

        self.list_stack.setCurrentIndex(1 if profiles else 0)
        if profiles:
            self.list_widget.setCurrentRow(selected_row)
        self._selection_changed()

    def selected_profile(self) -> UserProfile | None:
        item = self.list_widget.currentItem()
        profile = item.data(Qt.ItemDataRole.UserRole) if item is not None else None
        return profile if isinstance(profile, UserProfile) else None

    def _selection_changed(self, *_args: Any) -> None:
        has_selection = self.selected_profile() is not None
        self.edit_button.setEnabled(has_selection)
        self.delete_button.setEnabled(has_selection)
        self.verify_button.setEnabled(has_selection)


class RunningPage(QWidget):
    cancel_requested = Signal()

    def __init__(self) -> None:
        super().__init__()
        self.title = QLabel("Выполняется проверка")
        self.title.setObjectName("pageTitle")
        self.user_label = QLabel()
        self.user_label.setObjectName("subtitle")

        self.progress_bar = QProgressBar()
        self.progress_bar.setRange(0, 0)
        self.progress_bar.setTextVisible(False)

        self.status_label = QLabel()
        self.status_label.setObjectName("runningStatus")
        self.status_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.status_label.setWordWrap(True)

        hint = QLabel("Не закрывайте окно браузера. CAPTCHA всегда решается вручную.")
        hint.setObjectName("hint")
        hint.setAlignment(Qt.AlignmentFlag.AlignCenter)
        hint.setWordWrap(True)

        self.cancel_button = QPushButton("Отменить")
        self.cancel_button.clicked.connect(self.cancel_requested)

        center = QVBoxLayout()
        center.setSpacing(18)
        center.addStretch()
        center.addWidget(self.progress_bar)
        center.addWidget(self.status_label)
        center.addWidget(hint)
        center.addStretch()

        button_row = QHBoxLayout()
        button_row.addStretch()
        button_row.addWidget(self.cancel_button)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(36, 32, 36, 32)
        layout.addWidget(self.title)
        layout.addWidget(self.user_label)
        layout.addLayout(center, 1)
        layout.addLayout(button_row)

    def start(self, profile: UserProfile) -> None:
        self.user_label.setText(profile.name)
        self.status_label.setText("Подготавливаем проверку…")
        self.cancel_button.setEnabled(True)

    def set_status(self, message: str) -> None:
        self.status_label.setText(message)

    def show_cancelling(self) -> None:
        self.status_label.setText("Отменяем проверку…")
        self.cancel_button.setEnabled(False)


class ResultPage(QWidget):
    back_requested = Signal()
    repeat_requested = Signal()

    def __init__(self) -> None:
        super().__init__()
        self.title = QLabel("Результат проверки")
        self.title.setObjectName("pageTitle")
        self.user_label = QLabel()
        self.user_label.setObjectName("subtitle")

        self.status_value = QLabel()
        self.status_value.setObjectName("resultStatus")
        self.status_value.setAlignment(Qt.AlignmentFlag.AlignCenter)

        self.change_label = QLabel()
        self.change_label.setObjectName("statusChange")
        self.change_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.change_label.setWordWrap(True)

        details = QFrame()
        details.setObjectName("resultDetails")
        details_layout = QGridLayout(details)
        details_layout.setContentsMargins(24, 20, 24, 20)
        details_layout.setHorizontalSpacing(30)
        details_layout.setVerticalSpacing(14)
        self.detail_values: dict[str, QLabel] = {}
        rows = [
            ("entry_days", "Осталось дней на дату въезда"),
            ("exit_days", "Осталось дней на дату выезда"),
            ("tcn_type", "Категория путешественника"),
            ("authorisation", "Разрешение на въезд"),
            ("country", "Разрешённая страна"),
            ("captcha", "CAPTCHA"),
        ]
        for row, (key, label_text) in enumerate(rows):
            label = QLabel(label_text)
            label.setObjectName("detailLabel")
            value = QLabel()
            value.setObjectName("detailValue")
            value.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
            details_layout.addWidget(label, row, 0)
            details_layout.addWidget(value, row, 1)
            self.detail_values[key] = value
        details_layout.setColumnStretch(1, 1)

        self.back_button = QPushButton("К списку пользователей")
        self.back_button.clicked.connect(self.back_requested)
        self.repeat_button = QPushButton("Проверить ещё раз")
        self.repeat_button.setObjectName("primaryButton")
        self.repeat_button.clicked.connect(self.repeat_requested)

        actions = QHBoxLayout()
        actions.addWidget(self.back_button)
        actions.addStretch()
        actions.addWidget(self.repeat_button)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(36, 32, 36, 32)
        layout.setSpacing(18)
        layout.addWidget(self.title)
        layout.addWidget(self.user_label)
        layout.addWidget(self.status_value)
        layout.addWidget(self.change_label)
        layout.addWidget(details)
        layout.addStretch()
        layout.addLayout(actions)

    def show_result(self, profile: UserProfile, result: VerificationResult) -> None:
        response = result.response
        verification = response.verification_status
        stay = verification.intended_period_of_stay if verification else None
        authorisation = verification.entry_authorisation if verification else None
        captcha = response.captcha_status

        self.user_label.setText(profile.name)
        status = gui_value(result.current_status)
        self.status_value.setText(status)
        self.status_value.setProperty("resultKind", self._status_kind(result.current_status))
        self.style().unpolish(self.status_value)
        self.style().polish(self.status_value)

        self.detail_values["entry_days"].setText(
            gui_value(stay.remaining_days_on_entry if stay else None)
        )
        self.detail_values["exit_days"].setText(
            gui_value(stay.remaining_days_on_exit if stay else None)
        )
        self.detail_values["tcn_type"].setText(
            gui_value(verification.tcn_type if verification else None)
        )
        self.detail_values["authorisation"].setText(
            gui_value(authorisation.entry_authorisation_type if authorisation else None)
        )
        self.detail_values["country"].setText(
            gui_value(stay.authorised_country if stay else None)
        )
        self.detail_values["captcha"].setText(
            gui_value(captcha.status if captcha else None)
        )

        if result.status_changed:
            self.change_label.setText(
                f"Статус изменился: {gui_value(result.previous_status)} → "
                f"{gui_value(result.current_status)}"
            )
            self.change_label.show()
        else:
            self.change_label.hide()

    @staticmethod
    def _status_kind(status: str | None) -> str:
        normalized = (status or "").upper()
        if normalized in {"OK", "VALID", "AUTHORISED", "AUTHORIZED"}:
            return "success"
        if normalized in {"NOT_OK", "INVALID", "REFUSED", "DENIED"}:
            return "danger"
        return "neutral"


class MainWindow(QMainWindow):
    def __init__(self) -> None:
        super().__init__()
        self.repository = ProfileRepository()
        self.service = VerificationService(self.repository.paths)
        self.settings = QSettings("EES Stay Verification", "EES Stay Verification")
        self.worker: VerificationThread | None = None
        self.active_profile: UserProfile | None = None

        self.profiles_page = ProfilesPage()
        self.running_page = RunningPage()
        self.result_page = ResultPage()
        self.stack = QStackedWidget()
        self.stack.addWidget(self.profiles_page)
        self.stack.addWidget(self.running_page)
        self.stack.addWidget(self.result_page)
        self.setCentralWidget(self.stack)

        self.profiles_page.create_requested.connect(self.create_profile)
        self.profiles_page.edit_requested.connect(self.edit_profile)
        self.profiles_page.delete_requested.connect(self.delete_profile)
        self.profiles_page.verify_requested.connect(self.start_verification)
        self.running_page.cancel_requested.connect(self.cancel_verification)
        self.result_page.back_requested.connect(self.show_profiles)
        self.result_page.repeat_requested.connect(self.start_verification)

        self.setWindowTitle(WINDOW_TITLE)
        self.setMinimumSize(760, 600)
        self.resize(860, 680)
        self._add_menu_actions()

        try:
            self.repository.import_legacy_configs()
            self.refresh_profiles()
        except ProfileStoreError as exc:
            QMessageBox.critical(self, "Ошибка данных", str(exc))

    def create_profile(self) -> None:
        dialog = ProfileDialog(self)
        if dialog.exec() != QDialog.DialogCode.Accepted:
            return
        self._save_dialog_profile(dialog)

    def edit_profile(self) -> None:
        profile = self.profiles_page.selected_profile()
        if profile is None:
            return
        dialog = ProfileDialog(self, profile)
        if dialog.exec() != QDialog.DialogCode.Accepted:
            return
        self._save_dialog_profile(dialog)

    def delete_profile(self) -> None:
        profile = self.profiles_page.selected_profile()
        if profile is None:
            return

        answer = QMessageBox.question(
            self,
            "Удалить пользователя?",
            (
                f"Удалить пользователя «{profile.name}»?\n\n"
                "Также будут удалены его история проверок и данные браузера."
            ),
            QMessageBox.StandardButton.Delete | QMessageBox.StandardButton.Cancel,
            QMessageBox.StandardButton.Cancel,
        )
        if answer != QMessageBox.StandardButton.Delete:
            return

        try:
            self.repository.delete(profile.id)
            self.refresh_profiles()
        except (ProfileStoreError, OSError) as exc:
            QMessageBox.critical(self, "Не удалось удалить пользователя", str(exc))

    def start_verification(self) -> None:
        if self.worker is not None and self.worker.isRunning():
            return

        profile = self.profiles_page.selected_profile() or self.active_profile
        if profile is None:
            return
        self.active_profile = profile
        self.settings.setValue("last_profile_id", str(profile.id))

        self.running_page.start(profile)
        self.stack.setCurrentWidget(self.running_page)

        self.worker = VerificationThread(self.service, profile)
        self.worker.progress.connect(self.running_page.set_status)
        self.worker.succeeded.connect(self._verification_succeeded)
        self.worker.failed.connect(self._verification_failed)
        self.worker.cancelled.connect(self._verification_cancelled)
        self.worker.finished.connect(self._worker_finished)
        self.worker.start()

    def cancel_verification(self) -> None:
        if self.worker is None or not self.worker.isRunning():
            return
        self.running_page.show_cancelling()
        self.worker.cancel()

    def show_profiles(self) -> None:
        self.refresh_profiles()
        self.stack.setCurrentWidget(self.profiles_page)

    def refresh_profiles(self) -> None:
        selected_profile = self.profiles_page.selected_profile()
        selected_id = str(selected_profile.id) if selected_profile else None
        if selected_id is None:
            stored_id = self.settings.value("last_profile_id")
            selected_id = str(stored_id) if stored_id else None
        self.profiles_page.set_profiles(self.repository.list(), selected_id)

    def closeEvent(self, event: QCloseEvent) -> None:
        if self.worker is None or not self.worker.isRunning():
            event.accept()
            return

        answer = QMessageBox.question(
            self,
            "Прервать проверку?",
            "Сейчас выполняется проверка. Прервать её и закрыть приложение?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if answer == QMessageBox.StandardButton.No:
            event.ignore()
            return

        self.worker.cancel()
        if not self.worker.wait(10_000):
            QMessageBox.warning(
                self,
                "Закрытие ещё выполняется",
                "Браузер ещё завершает работу. Повторите закрытие через несколько секунд.",
            )
            event.ignore()
            return
        event.accept()

    def _save_dialog_profile(self, dialog: ProfileDialog) -> None:
        try:
            profile = self.repository.save(dialog.result_profile())
        except (ProfileStoreError, ValidationError) as exc:
            QMessageBox.warning(self, "Не удалось сохранить", str(exc))
            return
        self.settings.setValue("last_profile_id", str(profile.id))
        self.refresh_profiles()

    def _verification_succeeded(self, result: object) -> None:
        if not isinstance(result, VerificationResult) or self.active_profile is None:
            self._verification_failed("Приложение получило результат в неизвестном формате.")
            return
        self.result_page.show_result(self.active_profile, result)
        self.stack.setCurrentWidget(self.result_page)
        if result.history_error is not None:
            QMessageBox.warning(
                self,
                "История не сохранена",
                f"Результат получен, но не удалось сохранить историю:\n{result.history_error}",
            )

    def _verification_failed(self, message: str) -> None:
        QMessageBox.critical(self, "Проверка не выполнена", message)
        self.show_profiles()

    def _verification_cancelled(self) -> None:
        self.show_profiles()

    def _worker_finished(self) -> None:
        if self.worker is not None:
            self.worker.deleteLater()
        self.worker = None

    def _add_menu_actions(self) -> None:
        new_action = QAction("Новый пользователь", self)
        new_action.setShortcut("Ctrl+N")
        new_action.triggered.connect(self.create_profile)
        self.addAction(new_action)

        close_action = QAction("Закрыть", self)
        close_action.setShortcut("Ctrl+Q")
        close_action.triggered.connect(self.close)
        self.addAction(close_action)


def apply_style(application: QApplication) -> None:
    application.setStyle("Fusion")
    application.setFont(QFont("Arial", 13))
    palette = QPalette()
    palette.setColor(QPalette.ColorRole.Window, QColor("#f4f6f5"))
    palette.setColor(QPalette.ColorRole.WindowText, QColor("#17211d"))
    palette.setColor(QPalette.ColorRole.Base, QColor("#ffffff"))
    palette.setColor(QPalette.ColorRole.AlternateBase, QColor("#f6f8f7"))
    palette.setColor(QPalette.ColorRole.Text, QColor("#17211d"))
    palette.setColor(QPalette.ColorRole.Button, QColor("#ffffff"))
    palette.setColor(QPalette.ColorRole.ButtonText, QColor("#17211d"))
    palette.setColor(QPalette.ColorRole.Highlight, QColor("#176b4d"))
    palette.setColor(QPalette.ColorRole.HighlightedText, QColor("#ffffff"))
    palette.setColor(QPalette.ColorRole.PlaceholderText, QColor("#7b8580"))
    application.setPalette(palette)
    application.setStyleSheet(
        """
        QWidget {
            color: #17211d;
        }
        QMainWindow, QDialog {
            background: #f4f6f5;
            color: #17211d;
        }
        QDialog QLabel, QDialog QCheckBox {
            color: #17211d;
        }
        QLabel#pageTitle {
            color: #17211d;
            font-size: 28px;
            font-weight: 700;
        }
        QLabel#subtitle, QLabel#hint {
            color: #64706a;
            font-size: 13px;
        }
        QLabel#emptyLabel {
            color: #7b8580;
            font-size: 15px;
        }
        QListWidget#profilesList {
            background: #ffffff;
            border: 1px solid #d8dfdb;
            border-radius: 6px;
            outline: none;
            padding: 5px;
        }
        QListWidget#profilesList::item {
            border-bottom: 1px solid #edf0ee;
            padding: 9px 12px;
        }
        QListWidget#profilesList::item:selected {
            background: #dcebe4;
            color: #17211d;
        }
        QPushButton {
            background: #ffffff;
            color: #17211d;
            border: 1px solid #c8d0cc;
            border-radius: 5px;
            min-height: 38px;
            padding: 0 16px;
        }
        QPushButton:hover {
            background: #edf2ef;
            border-color: #95a19b;
        }
        QPushButton:disabled {
            background: #eaedeb;
            color: #9aa29e;
            border-color: #dde1df;
        }
        QPushButton#primaryButton {
            background: #176b4d;
            border-color: #176b4d;
            color: white;
            font-weight: 600;
        }
        QPushButton#primaryButton:hover {
            background: #12583f;
        }
        QLineEdit, QComboBox, QDateEdit {
            background: #ffffff;
            color: #17211d;
            border: 1px solid #c8d0cc;
            border-radius: 4px;
            min-height: 36px;
            padding: 0 10px;
            selection-background-color: #176b4d;
        }
        QLineEdit:focus, QComboBox:focus, QDateEdit:focus {
            border: 2px solid #176b4d;
        }
        QComboBox QAbstractItemView {
            background: #ffffff;
            color: #17211d;
            selection-background-color: #dcebe4;
            selection-color: #17211d;
        }
        QProgressBar {
            background: #dce2df;
            border: none;
            border-radius: 4px;
            height: 8px;
            max-width: 560px;
        }
        QProgressBar::chunk {
            background: #176b4d;
            border-radius: 4px;
        }
        QLabel#runningStatus {
            color: #17211d;
            font-size: 19px;
            font-weight: 600;
        }
        QFrame#resultDetails {
            background: #ffffff;
            border: 1px solid #d8dfdb;
            border-radius: 6px;
        }
        QLabel#resultStatus {
            border-radius: 6px;
            font-size: 28px;
            font-weight: 700;
            padding: 20px;
        }
        QLabel#resultStatus[resultKind="success"] {
            background: #d9eee4;
            color: #145c43;
        }
        QLabel#resultStatus[resultKind="danger"] {
            background: #f8dedb;
            color: #9f3027;
        }
        QLabel#resultStatus[resultKind="neutral"] {
            background: #e7eaec;
            color: #3e484d;
        }
        QLabel#statusChange {
            background: #fff0cc;
            color: #70520c;
            border-radius: 5px;
            padding: 10px;
            font-weight: 600;
        }
        QLabel#detailLabel {
            color: #64706a;
        }
        QLabel#detailValue {
            color: #17211d;
            font-weight: 600;
        }
        """
    )


def gui_value(value: Any) -> str:
    if value is None:
        return "Нет данных"
    if value is True:
        return "Да"
    if value is False:
        return "Нет"
    return readable_value(value)


def main() -> int:
    application = QApplication(sys.argv)
    application.setApplicationName(WINDOW_TITLE)
    application.setOrganizationName("EES Stay Verification")
    apply_style(application)

    window = MainWindow()
    window.show()
    auto_close_ms = os.environ.get("EES_STAY_VERIFICATION_GUI_AUTO_CLOSE_MS")
    if auto_close_ms is not None:
        try:
            QTimer.singleShot(int(auto_close_ms), application.quit)
        except ValueError:
            pass
    return application.exec()


if __name__ == "__main__":
    raise SystemExit(main())
