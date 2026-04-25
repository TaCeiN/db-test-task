import os
import sqlite3
import sys
from PyQt5.QtCore import Qt
from PyQt5.QtGui import QColor, QPixmap, QStandardItem, QStandardItemModel
from PyQt5.QtWidgets import QApplication,QFileDialog,QFrame,QHBoxLayout,QLabel,QMainWindow,QMessageBox,QPushButton,QSplitter,QTreeView,QVBoxLayout,QWidget


DB_NAME = "task"
TABLE_NAME = "hierarhy"


def color_for_state(state):
    if state == 0:
        return "#ffd7d7"
    if state == 1:
        return "#fff3bf"
    if state == 2:
        return "#d3f9d8"
    return ""


def build_tree(rows):
    by_id = {}
    roots = []

    for row in rows:
        item = dict(row)
        item["children"] = []
        by_id[item["id"]] = item

    for item in by_id.values():
        parent_id = item["id_parent"]
        if parent_id in by_id:
            by_id[parent_id]["children"].append(item)
        else:
            roots.append(item)

    return roots


def open_db(db_path):
    con = sqlite3.connect(db_path)
    con.row_factory = sqlite3.Row
    return con


def load_rows(con):
    sql = "select id, id_parent, name, image, state from {} order by id".format(TABLE_NAME)
    return con.execute(sql).fetchall()


def new_child_row(new_id, parent_id, name):
    return {
        "id": new_id,
        "id_parent": parent_id,
        "name": name,
        "image": None,
        "state": 0,
        "children": [],
    }


def normalize_image_bytes(image_value):
    if image_value is None:
        return None
    if isinstance(image_value, memoryview):
        return image_value.tobytes()
    if isinstance(image_value, bytearray):
        return bytes(image_value)
    if isinstance(image_value, bytes):
        return image_value
    return None


def image_marker(image_value):
    return "+" if normalize_image_bytes(image_value) else "-"


def collect_subtree_ids(con, root_id):
    result = []
    stack = [root_id]
    while stack:
        current = stack.pop()
        result.append(current)
        child_rows = con.execute(
            "select id from {} where id_parent = ?".format(TABLE_NAME),
            (current,),
        ).fetchall()
        for row in child_rows:
            stack.append(int(row[0]))
    return result


def start_app():

    class MainWindow(QMainWindow):
        def __init__(self, db_path):
            super().__init__()
            self.con = open_db(db_path)
            self.loading = False
            self.current_image_data = None

            self.setWindowTitle("Редактор дерева SQLite")
            self.resize(1220, 720)
            self.setStyleSheet(
                """
                QMainWindow {
                    background: #f5f5f5;
                }
                QFrame#panel {
                    background: white;
                    border: 1px solid #d0d0d0;
                    border-radius: 6px;
                }
                QTreeView {
                    border: 1px solid #cfcfcf;
                    border-radius: 4px;
                    background: #ffffff;
                    alternate-background-color: #f7f7f7;
                    selection-background-color: #dbe8ff;
                    selection-color: #000000;
                }
                QTreeView::item {
                    height: 24px;
                }
                QPushButton {
                    background: #efefef;
                    border: 1px solid #c7c7c7;
                    border-radius: 4px;
                    padding: 5px 10px;
                    color: #222222;
                }
                QPushButton:hover {
                    background: #e5e5e5;
                }
                QPushButton:pressed {
                    background: #dbdbdb;
                }
                QPushButton#danger {
                    background: #fce8e8;
                    border-color: #e2b8b8;
                    color: #7a2222;
                }
                QPushButton#danger:hover {
                    background: #f8dede;
                }
                QLabel#previewTitle {
                    font-size: 13px;
                    font-weight: 600;
                    color: #222222;
                }
                QLabel#previewHint {
                    font-size: 12px;
                    color: #666666;
                }
                QLabel#imageBox {
                    border: 1px dashed #bdbdbd;
                    border-radius: 6px;
                    background: #fafafa;
                    color: #666666;
                }
                """
            )

            root = QWidget()
            root_layout = QVBoxLayout(root)
            root_layout.setContentsMargins(10, 10, 10, 10)
            root_layout.setSpacing(8)

            self.tree = QTreeView()
            self.model = QStandardItemModel()
            self.model.setHorizontalHeaderLabels(["id", "id_parent", "Название", "Изображение", "state"])
            self.tree.setModel(self.model)
            self.tree.setAlternatingRowColors(True)
            self.tree.selectionModel().currentChanged.connect(self.show_image)

            left_panel = QFrame()
            left_panel.setObjectName("panel")
            left_layout = QVBoxLayout(left_panel)
            left_layout.setContentsMargins(8, 8, 8, 8)
            left_layout.setSpacing(8)
            left_layout.addWidget(self.tree)

            self.btn_add_root = QPushButton("Добавить корень")
            self.btn_add_root.clicked.connect(self.add_root)
            self.btn_add_child = QPushButton("Добавить дочерний")
            self.btn_add_child.clicked.connect(self.add_child)
            self.btn_delete = QPushButton("Удалить узел")
            self.btn_delete.setObjectName("danger")
            self.btn_delete.clicked.connect(self.delete_selected)
            self.btn_refresh = QPushButton("Обновить")
            self.btn_refresh.clicked.connect(self.load_data)
            self.btn_set_0 = QPushButton("Статус 0")
            self.btn_set_0.clicked.connect(lambda: self.set_state_for_selected(0))
            self.btn_set_1 = QPushButton("Статус 1")
            self.btn_set_1.clicked.connect(lambda: self.set_state_for_selected(1))
            self.btn_set_2 = QPushButton("Статус 2")
            self.btn_set_2.clicked.connect(lambda: self.set_state_for_selected(2))
            self.btn_set_img = QPushButton("Загрузить изображение")
            self.btn_set_img.clicked.connect(self.load_image_for_selected)
            self.btn_clear_img = QPushButton("Очистить изображение")
            self.btn_clear_img.clicked.connect(self.clear_image_for_selected)

            actions_1 = QHBoxLayout()
            actions_1.setSpacing(6)
            actions_1.addWidget(self.btn_add_root)
            actions_1.addWidget(self.btn_add_child)
            actions_1.addWidget(self.btn_delete)
            actions_1.addWidget(self.btn_refresh)

            actions_2 = QHBoxLayout()
            actions_2.setSpacing(6)
            actions_2.addWidget(self.btn_set_0)
            actions_2.addWidget(self.btn_set_1)
            actions_2.addWidget(self.btn_set_2)

            actions_3 = QHBoxLayout()
            actions_3.setSpacing(6)
            actions_3.addWidget(self.btn_set_img)
            actions_3.addWidget(self.btn_clear_img)

            left_layout.addLayout(actions_1)
            left_layout.addLayout(actions_2)
            left_layout.addLayout(actions_3)

            right_panel = QFrame()
            right_panel.setObjectName("panel")
            right_layout = QVBoxLayout(right_panel)
            right_layout.setContentsMargins(8, 8, 8, 8)
            right_layout.setSpacing(6)

            preview_title = QLabel("Предпросмотр изображения")
            preview_title.setObjectName("previewTitle")
            preview_hint = QLabel("Выберите элемент в дереве слева")
            preview_hint.setObjectName("previewHint")

            self.image_label = QLabel("Нет изображения")
            self.image_label.setObjectName("imageBox")
            self.image_label.setAlignment(Qt.AlignCenter)
            self.image_label.setMinimumWidth(380)
            self.image_label.setMinimumHeight(420)

            right_layout.addWidget(preview_title)
            right_layout.addWidget(preview_hint)
            right_layout.addWidget(self.image_label, 1)

            splitter = QSplitter(Qt.Horizontal)
            splitter.addWidget(left_panel)
            splitter.addWidget(right_panel)
            splitter.setStretchFactor(0, 3)
            splitter.setStretchFactor(1, 2)

            root_layout.addWidget(splitter, 1)
            self.setCentralWidget(root)

            self.model.itemChanged.connect(self.save_changed_item)
            self.load_data()

        def make_item(self, text, editable=True):
            item = QStandardItem("" if text is None else str(text))
            item.setEditable(editable)
            return item

        def make_image_item(self, image_value):
            item = QStandardItem(image_marker(image_value))
            item.setEditable(False)
            item.setTextAlignment(Qt.AlignCenter)
            return item

        def make_row(self, row):
            image_data = normalize_image_bytes(row["image"])
            id_item = self.make_item(row["id"], False)
            parent_item = self.make_item(row["id_parent"], False)
            name_item = self.make_item(row["name"], True)
            image_item = self.make_image_item(image_data)
            state_item = self.make_item(row["state"], False)
            id_item.setData(image_data, Qt.UserRole)

            color = color_for_state(row["state"])
            if color:
                name_item.setBackground(QColor(color))

            return [id_item, parent_item, name_item, image_item, state_item]

        def add_rows(self, parent_item, rows):
            for row in rows:
                qt_row = self.make_row(row)
                if parent_item is None:
                    self.model.appendRow(qt_row)
                else:
                    parent_item.appendRow(qt_row)
                self.add_rows(qt_row[0], row["children"])

        def get_selected_id(self):
            index = self.tree.currentIndex()
            if not index.isValid():
                return None
            id_index = index.sibling(index.row(), 0)
            return int(self.model.itemFromIndex(id_index).text())

        def load_data(self):
            self.loading = True
            self.model.removeRows(0, self.model.rowCount())

            rows = load_rows(self.con)
            tree_rows = build_tree(rows)
            self.add_rows(None, tree_rows)

            self.tree.hideColumn(0)
            self.tree.hideColumn(1)
            self.tree.hideColumn(4)
            self.tree.expandAll()
            self.tree.resizeColumnToContents(2)
            self.tree.resizeColumnToContents(3)
            self.loading = False

            if self.model.rowCount() > 0:
                self.tree.setCurrentIndex(self.model.index(0, 2))
            else:
                self.current_image_data = None
                self.update_image_label()

        def save_changed_item(self, item):
            if self.loading:
                return
            if item.column() != 2:
                return

            item_id = self.get_selected_id()
            if item_id is None:
                return
            self.con.execute("update {} set name = ? where id = ?".format(TABLE_NAME), (item.text(), item_id))
            self.con.commit()

        def update_image_label(self):
            self.image_label.clear()

            if not self.current_image_data:
                self.image_label.setText("Нет изображения")
                return

            pixmap = QPixmap()
            ok = pixmap.loadFromData(self.current_image_data)
            if not ok:
                self.image_label.setText("Неверный формат")
                return

            scaled = pixmap.scaled(
                max(1, self.image_label.width() - 12),
                max(1, self.image_label.height() - 12),
                Qt.KeepAspectRatio,
                Qt.SmoothTransformation,
            )
            self.image_label.setPixmap(scaled)

        def show_image(self, current, previous=None):
            if not current.isValid():
                self.current_image_data = None
                self.update_image_label()
                return

            id_item = self.model.itemFromIndex(current.sibling(current.row(), 0))
            self.current_image_data = normalize_image_bytes(id_item.data(Qt.UserRole))
            self.update_image_label()

        def resizeEvent(self, event):
            super().resizeEvent(event)
            self.update_image_label()

        def add_root(self):
            name = "Новый корень"
            cur = self.con.cursor()
            cur.execute(
                "insert into {} (id_parent, name, image, state) values (?, ?, ?, ?)".format(TABLE_NAME),
                (None, name, None, 0),
            )
            self.con.commit()
            self.load_data()

        def add_child(self):
            parent_id = self.get_selected_id()
            name = "Новый элемент"
            cur = self.con.cursor()
            cur.execute(
                "insert into {} (id_parent, name, image, state) values (?, ?, ?, ?)".format(TABLE_NAME),
                (parent_id, name, None, 0),
            )
            self.con.commit()
            self.load_data()

        def delete_selected(self):
            selected_id = self.get_selected_id()
            if selected_id is None:
                return

            answer = QMessageBox.question(
                self,
                "Подтверждение удаления",
                "Удалить выбранный узел вместе со всеми дочерними элементами?",
            )
            if answer != QMessageBox.Yes:
                return

            ids = collect_subtree_ids(self.con, selected_id)
            placeholders = ",".join(["?"] * len(ids))
            self.con.execute("delete from {} where id in ({})".format(TABLE_NAME, placeholders), ids)
            self.con.commit()
            self.load_data()

        def set_state_for_selected(self, state_value):
            index = self.tree.currentIndex()
            if not index.isValid():
                return

            selected_id = self.get_selected_id()
            self.con.execute(
                "update {} set state = ? where id = ?".format(TABLE_NAME),
                (state_value, selected_id),
            )
            self.con.commit()

            state_item = self.model.itemFromIndex(index.sibling(index.row(), 4))
            state_item.setText(str(state_value))
            name_item = self.model.itemFromIndex(index.sibling(index.row(), 2))
            name_item.setBackground(QColor(color_for_state(state_value)))

        def load_image_for_selected(self):
            index = self.tree.currentIndex()
            if not index.isValid():
                return

            file_path, _ = QFileDialog.getOpenFileName(
                self,
                "Выберите изображение",
                "",
                "Изображения (*.png *.bmp *.jpg *.jpeg)",
            )
            if not file_path:
                return

            with open(file_path, "rb") as f:
                data = f.read()

            selected_id = self.get_selected_id()
            self.con.execute(
                "update {} set image = ? where id = ?".format(TABLE_NAME),
                (sqlite3.Binary(data), selected_id),
            )
            self.con.commit()

            id_item = self.model.itemFromIndex(index.sibling(index.row(), 0))
            id_item.setData(data, Qt.UserRole)
            image_item = self.model.itemFromIndex(index.sibling(index.row(), 3))
            image_item.setText(image_marker(data))
            self.current_image_data = data
            self.update_image_label()

        def clear_image_for_selected(self):
            index = self.tree.currentIndex()
            if not index.isValid():
                return

            selected_id = self.get_selected_id()
            self.con.execute(
                "update {} set image = NULL where id = ?".format(TABLE_NAME),
                (selected_id,),
            )
            self.con.commit()

            id_item = self.model.itemFromIndex(index.sibling(index.row(), 0))
            id_item.setData(None, Qt.UserRole)
            image_item = self.model.itemFromIndex(index.sibling(index.row(), 3))
            image_item.setText("-")
            self.current_image_data = None
            self.update_image_label()

    app = QApplication(sys.argv)

    default_db = os.path.join(os.path.dirname(os.path.abspath(__file__)), DB_NAME)
    db_path, _ = QFileDialog.getOpenFileName(
        None,
        "Выберите файл SQLite",
        default_db,
        "SQLite (*.db *.sqlite *.sqlite3);;Все файлы (*.*)",
    )
    if not db_path:
        return

    window = MainWindow(db_path)
    window.show()
    sys.exit(app.exec_())


if __name__ == "__main__":
    start_app()
