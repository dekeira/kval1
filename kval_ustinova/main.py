import sys
import os
import logging
from datetime import datetime
from PyQt6.QtWidgets import (
    QApplication, QMainWindow, QWidget, QVBoxLayout, QHBoxLayout, QTabWidget,
    QFormLayout, QLineEdit, QTextEdit, QPushButton, QLabel, QComboBox,
    QTableView, QMessageBox, QFileDialog, QHeaderView, QSplitter, QGroupBox,
    QDialog, QDateEdit, QSpinBox
)
from PyQt6.QtCore import Qt, QSortFilterProxyModel, QDate
from PyQt6.QtSql import QSqlDatabase, QSqlQuery, QSqlQueryModel


# === ЛОГИРОВАНИЕ ===
logging.basicConfig(
    level=logging.DEBUG,
    format="%(asctime)s [%(levelname)s] %(funcName)s:%(lineno)d — %(message)s",
    handlers=[logging.StreamHandler(sys.stdout)]
)
logger = logging.getLogger(__name__)


class LoginWindow(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Авторизация")
        self.resize(300, 150)
        layout = QVBoxLayout()

        self.login_input = QLineEdit()
        self.login_input.setPlaceholderText("Логин")
        self.pass_input = QLineEdit()
        self.pass_input.setPlaceholderText("Пароль")
        self.pass_input.setEchoMode(QLineEdit.EchoMode.Password)

        btn_login = QPushButton("Войти")
        btn_login.clicked.connect(self.login)

        layout.addWidget(QLabel("Сервисный центр — Вход"))
        layout.addWidget(self.login_input)
        layout.addWidget(self.pass_input)
        layout.addWidget(btn_login)
        self.setLayout(layout)

    def login(self):
        login = self.login_input.text().strip()
        password = self.pass_input.text().strip()
        if not login or not password:
            QMessageBox.warning(self, "Ошибка", "Заполните логин и пароль")
            return

        db = QSqlDatabase.database()
        if not db.isValid():
            logger.error("❌ БД не валидна")
            QMessageBox.critical(self, "Ошибка", "Нет подключения к БД")
            return

        q = QSqlQuery(db)
        q.prepare("SELECT id, full_name, role FROM users WHERE login = :login AND password = :pwd")
        q.bindValue(":login", login)
        q.bindValue(":pwd", password)
        logger.debug(f"Запрос авторизации для: {login}")

        if not q.exec():
            err = q.lastError().text()
            logger.error(f"❌ SQL-ошибка авторизации: {err}")
            QMessageBox.critical(self, "Ошибка SQL", err)
            return

        if q.next():
            user_id = q.value(0)
            full_name = q.value(1)
            role = q.value(2)
            logger.info(f"✅ Вход: {full_name} (id={user_id}, роль={role})")
            self.hide()
            self.main_window = MainWindow(user_id, full_name, role)
            self.main_window.show()
        else:
            logger.warning(f"❌ Не найден пользователь: {login}")
            QMessageBox.warning(self, "Ошибка", "Неверный логин или пароль")


class RequestDetailWindow(QDialog):
    def __init__(self, request_id: int | None, user_id: int, role: str, parent=None):
        super().__init__(parent)
        self.request_id = request_id
        self.user_id = user_id
        self.role = role
        self.setWindowTitle("Заявка на ремонт" if request_id else "Новая заявка")
        self.resize(950, 650)

        self._init_ui()
        if request_id:
            self._load_request()
        else:
            # Новая заявка — клиент = текущий пользователь
            self._set_client(user_id)

    def _init_ui(self):
        main_layout = QVBoxLayout()

        # === Группа: Заявка ===
        req_group = QGroupBox("Информация о заявке")
        req_layout = QFormLayout()

        self.client_label = QLabel("—")
        self.equipment_input = QLineEdit()
        self.model_input = QLineEdit()
        self.desc_input = QTextEdit()
        self.desc_input.setMaximumHeight(100)

        self.status_combo = QComboBox()
        self.status_combo.addItems([
            "Новая заявка", "В процессе ремонта", "Готова к выдаче", "Выполнена", "Отменена"
        ])

        self.priority_spin = QSpinBox()
        self.priority_spin.setRange(1, 5)
        self.priority_spin.setValue(2)

        req_layout.addRow("Клиент:", self.client_label)
        req_layout.addRow("Оборудование:", self.equipment_input)
        req_layout.addRow("Модель:", self.model_input)
        req_layout.addRow("Описание / Отчёт:", self.desc_input)
        req_layout.addRow("Статус:", self.status_combo)

        if self.role in ("Оператор", "Мастер"):
            req_layout.addRow("Приоритет:", self.priority_spin)

        req_group.setLayout(req_layout)

        # === Группа: Назначения (только для оператора) ===
        assign_group = QGroupBox("Назначения")
        assign_layout = QFormLayout()

        self.operator_combo = QComboBox()
        self.master_combo = QComboBox()
        self._load_staff()

        assign_layout.addRow("Оператор:", self.operator_combo)
        assign_layout.addRow("Мастер:", self.master_combo)
        assign_group.setLayout(assign_layout)

        if self.role != "Оператор":
            assign_group.setVisible(False)

        # === Взаимодействие: комментарии ===
        comm_group = QGroupBox("Комментарии и вложения")
        comm_layout = QVBoxLayout()

        # Комментарии
        self.comments_text = QTextEdit()
        self.comments_text.setReadOnly(True)
        self._load_comments()

        # Новый комментарий
        new_comm_layout = QHBoxLayout()
        self.new_comment_input = QTextEdit()
        self.new_comment_input.setMaximumHeight(60)
        btn_add_comm = QPushButton("Добавить")
        btn_add_comm.clicked.connect(self._add_comment)
        new_comm_layout.addWidget(self.new_comment_input)
        new_comm_layout.addWidget(btn_add_comm)

        # Вложения
        attach_layout = QHBoxLayout()
        self.attachments_label = QLabel("(пока нет)")
        btn_attach = QPushButton("📎 Прикрепить")
        btn_attach.clicked.connect(self._attach_file)
        attach_layout.addWidget(QLabel("Вложения:"))
        attach_layout.addWidget(self.attachments_label)
        attach_layout.addWidget(btn_attach)
        attach_layout.addStretch()

        comm_layout.addWidget(QLabel("История:"))
        comm_layout.addWidget(self.comments_text)
        comm_layout.addLayout(new_comm_layout)
        comm_layout.addLayout(attach_layout)
        comm_group.setLayout(comm_layout)

        # === Кнопки ===
        btns = QHBoxLayout()
        btn_save = QPushButton("💾 Сохранить")
        btn_save.clicked.connect(self._save)
        btn_cancel = QPushButton("Отмена")
        btn_cancel.clicked.connect(self.reject)
        btns.addWidget(btn_save)
        btns.addWidget(btn_cancel)

        main_layout.addWidget(req_group)
        main_layout.addWidget(assign_group)
        main_layout.addWidget(comm_group)
        main_layout.addLayout(btns)
        self.setLayout(main_layout)

    def _set_client(self, client_id):
        name = self._get_user_name(client_id)
        self.client_label.setText(f"{name} (ID: {client_id})")
        self.client_id = client_id

    def _load_staff(self):
        db = QSqlDatabase.database()
        q = QSqlQuery(db)

        # Операторы
        self.operator_combo.clear()
        self.operator_combo.addItem("— не назначен —", None)
        q.exec("SELECT id, full_name FROM users WHERE role = 'Оператор'")
        while q.next():
            self.operator_combo.addItem(q.value(1), q.value(0))

        # Мастера
        self.master_combo.clear()
        self.master_combo.addItem("— не назначен —", None)
        q.exec("SELECT id, full_name FROM users WHERE role = 'Мастер'")
        while q.next():
            self.master_combo.addItem(q.value(1), q.value(0))

    def _get_user_name(self, user_id):
        if not user_id:
            return "—"
        db = QSqlDatabase.database()
        q = QSqlQuery(db)
        q.prepare("SELECT full_name FROM users WHERE id = ?")
        q.addBindValue(user_id)
        if q.exec() and q.next():
            return q.value(0)
        return "—"

    def _load_request(self):
        db = QSqlDatabase.database()
        q = QSqlQuery(db)
        q.prepare("""
            SELECT client_id, equipment_type, model, description, status, priority,
                   assigned_operator_id, assigned_master_id
            FROM repair_requests WHERE id = ?
        """)
        q.addBindValue(self.request_id)
        if not (q.exec() and q.next()):
            QMessageBox.critical(self, "Ошибка", "Заявка не найдена")
            return

        self._set_client(q.value(0))
        self.equipment_input.setText(q.value(1) or "")
        self.model_input.setText(q.value(2) or "")
        self.desc_input.setPlainText(q.value(3) or "")
        self.status_combo.setCurrentText(q.value(4) or "Новая заявка")
        self.priority_spin.setValue(q.value(5) or 2)

        # Назначения
        op_id = q.value(6)
        if op_id:
            idx = self.operator_combo.findData(op_id)
            if idx >= 0:
                self.operator_combo.setCurrentIndex(idx)

        m_id = q.value(7)
        if m_id:
            idx = self.master_combo.findData(m_id)
            if idx >= 0:
                self.master_combo.setCurrentIndex(idx)

        self._load_comments()
        self._load_attachments()

    def _load_comments(self):
        if not self.request_id:
            self.comments_text.setPlainText("(сохраните заявку, чтобы добавлять комментарии)")
            return

        db = QSqlDatabase.database()
        q = QSqlQuery(db)
        q.prepare("""
            SELECT u.full_name, c.text, c.created_at
            FROM comments c
            JOIN users u ON c.user_id = u.id
            WHERE c.request_id = ?
            ORDER BY c.created_at ASC
        """)
        q.addBindValue(self.request_id)
        lines = []
        if q.exec():
            while q.next():
                author = q.value(0)
                text = q.value(1)
                dt = q.value(2).toString("yyyy-MM-dd HH:mm") if q.value(2) else "?"
                lines.append(f"[{dt}] {author}: {text}")
        self.comments_text.setPlainText("\n".join(lines) if lines else "(нет комментариев)")

    def _load_attachments(self):
        if not self.request_id:
            self.attachments_label.setText("(сохраните заявку)")
            return

        db = QSqlDatabase.database()
        q = QSqlQuery(db)
        q.prepare("SELECT file_path FROM attachments WHERE request_id = ?")
        q.addBindValue(self.request_id)
        paths = []
        if q.exec():
            while q.next():
                paths.append(os.path.basename(q.value(0)))
        self.attachments_label.setText(", ".join(paths) if paths else "(нет)")

    def _add_comment(self):
        text = self.new_comment_input.toPlainText().strip()
        if not text:
            return
        if not self.request_id:
            QMessageBox.warning(self, "Ошибка", "Сначала сохраните заявку")
            return

        db = QSqlDatabase.database()
        q = QSqlQuery(db)
        q.prepare("INSERT INTO comments (request_id, user_id, text, created_at) VALUES (?, ?, ?, ?)")
        q.addBindValue(self.request_id)
        q.addBindValue(self.user_id)
        q.addBindValue(text)
        q.addBindValue(datetime.utcnow())
        if q.exec():
            self.new_comment_input.clear()
            self._load_comments()
        else:
            QMessageBox.warning(self, "Ошибка", f"Не удалось добавить комментарий:\n{q.lastError().text()}")

    def _attach_file(self):
        if not self.request_id:
            QMessageBox.warning(self, "Ошибка", "Сначала сохраните заявку")
            return
        fname, _ = QFileDialog.getOpenFileName(self, "Выберите файл")
        if not fname:
            return

        os.makedirs("uploads", exist_ok=True)
        base = os.path.basename(fname)
        # Уникальное имя, если файл с таким именем уже есть
        dst = os.path.join("uploads", base)
        counter = 1
        while os.path.exists(dst):
            name, ext = os.path.splitext(base)
            dst = os.path.join("uploads", f"{name}_{counter}{ext}")
            counter += 1

        try:
            import shutil
            shutil.copy(fname, dst)
        except Exception as e:
            QMessageBox.critical(self, "Ошибка", f"Не скопировался файл: {e}")
            return

        db = QSqlDatabase.database()
        q = QSqlQuery(db)
        q.prepare("INSERT INTO attachments (request_id, file_path, uploaded_by_id, uploaded_at) VALUES (?, ?, ?, ?)")
        q.addBindValue(self.request_id)
        q.addBindValue(dst)
        q.addBindValue(self.user_id)
        q.addBindValue(datetime.utcnow())
        if q.exec():
            self._load_attachments()
        else:
            QMessageBox.warning(self, "Ошибка", f"Не прикрепился файл:\n{q.lastError().text()}")

    def _save(self):
        equip = self.equipment_input.text().strip()
        if not equip:
            QMessageBox.warning(self, "Ошибка", "Укажите тип оборудования")
            return

        db = QSqlDatabase.database()
        if self.request_id:
            # Обновление
            q = QSqlQuery(db)
            q.prepare("""
                UPDATE repair_requests SET
                    equipment_type = ?, model = ?, description = ?, status = ?,
                    priority = ?, assigned_operator_id = ?, assigned_master_id = ?,
                    updated_at = ?
                WHERE id = ?
            """)
            q.addBindValue(equip)
            q.addBindValue(self.model_input.text().strip())
            q.addBindValue(self.desc_input.toPlainText().strip())
            q.addBindValue(self.status_combo.currentText())
            q.addBindValue(self.priority_spin.value())
            q.addBindValue(self.operator_combo.currentData() or None)
            q.addBindValue(self.master_combo.currentData() or None)
            q.addBindValue(datetime.utcnow())
            q.addBindValue(self.request_id)
            ok = q.exec()
        else:
            # Создание
            q = QSqlQuery(db)
            q.prepare("""
                INSERT INTO repair_requests 
                (client_id, equipment_type, model, description, status, priority, created_at, updated_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """)
            q.addBindValue(self.client_id)
            q.addBindValue(equip)
            q.addBindValue(self.model_input.text().strip())
            q.addBindValue(self.desc_input.toPlainText().strip())
            q.addBindValue("Новая заявка")
            q.addBindValue(self.priority_spin.value())
            now = datetime.utcnow()
            q.addBindValue(now)
            q.addBindValue(now)
            ok = q.exec()
            if ok:
                self.request_id = q.lastInsertId()

        if ok:
            logger.info(f"✅ Заявка {'обновлена' if self.request_id else 'создана'}: id={self.request_id}")
            QMessageBox.information(self, "Успех", "Заявка сохранена")
            self.accept()
        else:
            err = q.lastError().text()
            logger.error(f"❌ Ошибка сохранения заявки: {err}")
            QMessageBox.critical(self, "Ошибка", f"Не удалось сохранить:\n{err}")


class MainWindow(QMainWindow):
    def __init__(self, user_id: int, full_name: str, role: str):
        super().__init__()
        self.user_id = user_id
        self.full_name = full_name
        self.role = role

        self.setWindowTitle(f"Сервисный центр — {full_name} ({role})")
        self.resize(1200, 700)

        # Проверка БД (логируется внутри)
        self._check_db_integrity()

        tabs = QTabWidget()
        tabs.addTab(self._create_all_requests_tab(), "Все заявки")

        if role == "Заказчик":
            tabs.addTab(self._create_my_requests_tab(), "Мои заявки")
        elif role == "Оператор":
            tabs.addTab(self._create_operator_tab(), "Оператор")
        elif role == "Мастер":
            tabs.addTab(self._create_master_tab(), "Мастер")

        self.setCentralWidget(tabs)

    def _check_db_integrity(self):
        """Простая проверка: есть ли хотя бы 1 пользователь и 1 заявка"""
        db = QSqlDatabase.database()
        q = QSqlQuery(db)
        q.exec("SELECT COUNT(*) FROM users")
        users = q.next() and q.value(0) or 0
        q.exec("SELECT COUNT(*) FROM repair_requests")
        reqs = q.next() and q.value(0) or 0
        logger.info(f"📊 БД: пользователей = {users}, заявок = {reqs}")
        if users == 0:
            logger.warning("⚠️ Нет пользователей! Выполните seed_data()")

    def _create_all_requests_tab(self):
        model = self._create_request_model("""
            SELECT 
                r.id,
                u.full_name AS client,
                r.equipment_type,
                r.model,
                r.status,
                r.priority,
                COALESCE(op.full_name, '—') AS operator,
                COALESCE(m.full_name, '—') AS master
            FROM repair_requests r
            LEFT JOIN users u ON r.client_id = u.id
            LEFT JOIN users op ON r.assigned_operator_id = op.id
            LEFT JOIN users m ON r.assigned_master_id = m.id
            ORDER BY r.updated_at DESC
        """, "Все заявки")
        return self._make_table_tab(model, "Все заявки", can_create=False)

    def _create_my_requests_tab(self):
        model = self._create_request_model(f"""
            SELECT r.id, r.equipment_type, r.model, r.status, r.priority
            FROM repair_requests r
            WHERE r.client_id = {self.user_id}
            ORDER BY r.updated_at DESC
        """, "Мои заявки")
        return self._make_table_tab(model, "Мои заявки", can_create=True)

    def _create_operator_tab(self):
        model = self._create_request_model("""
            SELECT 
                r.id,
                u.full_name AS client,
                r.equipment_type,
                r.model,
                r.status,
                r.priority
            FROM repair_requests r
            JOIN users u ON r.client_id = u.id
            WHERE r.status IN ('Новая заявка', 'В процессе ремонта')
            ORDER BY r.priority DESC, r.created_at ASC
        """, "Оператор")
        return self._make_table_tab(model, "Оператор", can_create=False)

    def _create_master_tab(self):
        model = self._create_request_model(f"""
            SELECT 
                r.id,
                u.full_name AS client,
                r.equipment_type,
                r.model,
                r.status,
                r.priority
            FROM repair_requests r
            JOIN users u ON r.client_id = u.id
            WHERE r.assigned_master_id = {self.user_id}
            ORDER BY r.priority DESC, r.updated_at DESC
        """, "Мастер")
        return self._make_table_tab(model, "Мастер", can_create=False)

    def _create_request_model(self, query: str, title: str):
        logger.debug(f"Запрос [{title}]:\n{query}")
        model = QSqlQueryModel()
        model.setQuery(query)
        err = model.lastError()
        if err.isValid():
            logger.error(f"❌ SQL-ошибка в [{title}]: {err.text()}")
        else:
            logger.debug(f"✅ [{title}]: строк = {model.rowCount()}, колонок = {model.columnCount()}")
        return model

    def _make_table_tab(self, model, title: str, can_create: bool):
        widget = QWidget()
        layout = QVBoxLayout()

        # Кнопки
        btn_layout = QHBoxLayout()
        if can_create:
            btn_new = QPushButton("➕ Новая заявка")
            btn_new.clicked.connect(self._create_new_request)
            btn_layout.addWidget(btn_new)
        btn_refresh = QPushButton("🔄 Обновить")
        btn_refresh.clicked.connect(lambda: model.setQuery(model.query().lastQuery()))
        btn_layout.addWidget(btn_refresh)
        btn_layout.addStretch()

        # Таблица
        table = QTableView()
        table.setModel(model)
        table.horizontalHeader().setStretchLastSection(True)
        table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.ResizeToContents)
        table.setSelectionBehavior(QTableView.SelectionBehavior.SelectRows)
        table.doubleClicked.connect(lambda idx: self._open_request_detail(model, idx))

        layout.addLayout(btn_layout)
        layout.addWidget(QLabel(title))
        layout.addWidget(table)
        widget.setLayout(layout)
        return widget

    def _open_request_detail(self, model, index):
        # Получаем id из первой колонки (должна быть r.id)
        request_id = model.data(model.index(index.row(), 0))
        if request_id:
            logger.info(f"Открытие заявки id={request_id}")
            detail = RequestDetailWindow(request_id, self.user_id, self.role, self)
            if detail.exec():
                # Обновить все таблицы
                self._refresh_all_tables()
        else:
            QMessageBox.warning(self, "Ошибка", "Не удалось определить ID заявки")

    def _create_new_request(self):
        detail = RequestDetailWindow(None, self.user_id, self.role, self)
        if detail.exec():
            self._refresh_all_tables()

    def _refresh_all_tables(self):
        """Обновить все вкладки (просто переустановить запрос)"""
        for i in range(self.centralWidget().count()):
            widget = self.centralWidget().widget(i)
            for child in widget.findChildren(QTableView):
                model = child.model()
                if isinstance(model, QSqlQueryModel):
                    model.setQuery(model.query().lastQuery())


def main():
    app = QApplication(sys.argv)

    db = QSqlDatabase.addDatabase("QPSQL")
    db.setHostName("localhost")
    db.setPort(5432)
    db.setDatabaseName("kval")
    db.setUserName("postgres")
    db.setPassword("postgres")

    logger.info("Подключение к БД...")
    if not db.open():
        err = db.lastError()
        logger.critical(f"❌ Ошибка подключения: {err.driverText()} | {err.databaseText()}")
        QMessageBox.critical(None, "Ошибка БД", f"Не удалось подключиться:\n{err.text()}")
        sys.exit(1)
    else:
        logger.info("✅ Подключение успешно")

    login = LoginWindow()
    login.show()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()