"""已完成列表 & 回收站 管理窗口。"""

from __future__ import annotations

from datetime import datetime

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QDialog,
    QVBoxLayout,
    QHBoxLayout,
    QLabel,
    QListWidget,
    QListWidgetItem,
    QPushButton,
    QWidget,
    QApplication,
)

from widgets import PRIORITY_COLORS


def _fmt(iso: str | None) -> str:
    if not iso:
        return ""
    try:
        return datetime.fromisoformat(iso).strftime("%Y-%m-%d %H:%M")
    except ValueError:
        return iso


_DIALOG_QSS = """
QDialog { background: #1e1e26; }
QLabel#title { color:#fff; font-size:14px; font-weight:bold; }
QListWidget {
    background: #262630; color:#eee; border:1px solid #3a3a46;
    border-radius:6px; padding:4px;
}
QListWidget::item { padding:6px 4px; border-bottom:1px solid #33333f; }
QPushButton {
    color:#eee; background:#33333f; border:none; border-radius:5px;
    padding:6px 12px;
}
QPushButton:hover { background:#44444f; }
"""


class DoneDialog(QDialog):
    """已完成任务：按完成时间倒序，带时间，便于做日报。"""

    def __init__(self, store, parent=None) -> None:
        super().__init__(parent)
        self.store = store
        self.setWindowTitle("已完成任务")
        self.resize(420, 460)
        self.setStyleSheet(_DIALOG_QSS)

        lay = QVBoxLayout(self)
        title = QLabel("已完成任务（按完成时间倒序）", self)
        title.setObjectName("title")
        lay.addWidget(title)

        self.list = QListWidget(self)
        lay.addWidget(self.list, 1)

        btn_row = QHBoxLayout()
        copy_btn = QPushButton("复制为日报文本", self)
        copy_btn.clicked.connect(self._copy_report)
        close_btn = QPushButton("关闭", self)
        close_btn.clicked.connect(self.accept)
        btn_row.addWidget(copy_btn)
        btn_row.addStretch(1)
        btn_row.addWidget(close_btn)
        lay.addLayout(btn_row)

        self._reload()

    def _reload(self) -> None:
        self.list.clear()
        for t in self.store.done_sorted():
            it = QListWidgetItem(f"[{_fmt(t.get('done_at'))}]  {t['text']}")
            it.setForeground(PRIORITY_COLORS.get(t.get("priority", "mid")))
            self.list.addItem(it)

    def _copy_report(self) -> None:
        lines = [
            f"- {t['text']}  ({_fmt(t.get('done_at'))})"
            for t in self.store.done_sorted()
        ]
        QApplication.clipboard().setText("\n".join(lines))


class TrashDialog(QDialog):
    """回收站：可还原 / 彻底删除 / 清空。"""

    def __init__(self, store, on_change=None, parent=None) -> None:
        super().__init__(parent)
        self.store = store
        self._on_change = on_change
        self.setWindowTitle("回收站")
        self.resize(420, 460)
        self.setStyleSheet(_DIALOG_QSS)

        lay = QVBoxLayout(self)
        title = QLabel("回收站", self)
        title.setObjectName("title")
        lay.addWidget(title)

        self.list = QListWidget(self)
        self.list.setSelectionMode(QListWidget.SingleSelection)
        lay.addWidget(self.list, 1)

        btn_row = QHBoxLayout()
        restore_btn = QPushButton("还原选中", self)
        restore_btn.clicked.connect(self._restore)
        del_btn = QPushButton("彻底删除选中", self)
        del_btn.clicked.connect(self._delete)
        empty_btn = QPushButton("清空回收站", self)
        empty_btn.clicked.connect(self._empty)
        close_btn = QPushButton("关闭", self)
        close_btn.clicked.connect(self.accept)
        btn_row.addWidget(restore_btn)
        btn_row.addWidget(del_btn)
        btn_row.addWidget(empty_btn)
        btn_row.addStretch(1)
        btn_row.addWidget(close_btn)
        lay.addLayout(btn_row)

        self._reload()

    def _reload(self) -> None:
        self.list.clear()
        for t in self.store.trash_sorted():
            it = QListWidgetItem(f"[{_fmt(t.get('trashed_at'))}]  {t['text']}")
            it.setData(Qt.UserRole, t["id"])
            it.setForeground(PRIORITY_COLORS.get(t.get("priority", "mid")))
            self.list.addItem(it)

    def _selected_id(self) -> str | None:
        it = self.list.currentItem()
        return it.data(Qt.UserRole) if it else None

    def _notify(self) -> None:
        if self._on_change:
            self._on_change()

    def _restore(self) -> None:
        tid = self._selected_id()
        if tid:
            self.store.restore(tid)
            self._reload()
            self._notify()

    def _delete(self) -> None:
        tid = self._selected_id()
        if tid:
            self.store.delete_forever(tid)
            self._reload()

    def _empty(self) -> None:
        self.store.empty_trash()
        self._reload()
