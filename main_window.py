"""主窗口：无边框置顶毛玻璃挂件 + 任务列表 + 底部内联添加 + 拖动 + 托盘。"""

from __future__ import annotations

from PySide6.QtCore import Qt, QPoint, QEvent
from PySide6.QtGui import QIcon, QPixmap, QPainter, QColor, QAction, QFont
from PySide6.QtWidgets import (
    QWidget,
    QVBoxLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QScrollArea,
    QSystemTrayIcon,
    QMenu,
    QApplication,
)

from store import Store
from widgets import TaskRow, ColorDot
from dialogs import DoneDialog, TrashDialog
from acrylic import enable_acrylic


class AddBar(QWidget):
    """底部内联添加：输入框 + 紧急度圆点，回车添加。"""

    def __init__(self, on_submit, parent=None) -> None:
        super().__init__(parent)
        self._on_submit = on_submit
        self._priority = "mid"

        self.dot = ColorDot(self._priority, self)
        self.dot.priority_changed.connect(self._set_priority)

        self.edit = QLineEdit(self)
        self.edit.setPlaceholderText("添加任务，回车确认…")
        self.edit.setStyleSheet(
            "QLineEdit { color:#fff; background: rgba(255,255,255,0.10);"
            " border:1px solid rgba(255,255,255,0.22); border-radius:6px; padding:5px 8px; }"
            "QLineEdit::placeholder { color: rgba(255,255,255,0.45); }"
        )
        self.edit.returnPressed.connect(self._submit)

        lay = QHBoxLayout(self)
        lay.setContentsMargins(8, 4, 8, 6)
        lay.setSpacing(8)
        lay.addWidget(self.dot, 0, Qt.AlignVCenter)
        lay.addWidget(self.edit, 1)

    def _set_priority(self, pri: str) -> None:
        self._priority = pri

    def _submit(self) -> None:
        text = self.edit.text().strip()
        if text:
            self._on_submit(text, self._priority)
            self.edit.clear()


class MainWindow(QWidget):
    def __init__(self) -> None:
        super().__init__()
        self.store = Store()
        self._acrylic_on = False
        self._drag_pos: QPoint | None = None
        self._titlebar_height = 32

        self.setWindowFlags(
            Qt.FramelessWindowHint
            | Qt.WindowStaysOnTopHint
        )
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setAttribute(Qt.WA_MouseTracking)
        self.resize(280, 360)

        self._build_ui()
        self._build_tray()
        self.refresh()

    def _build_ui(self) -> None:
        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        # 标题栏
        bar = QWidget(self)
        bar.setObjectName("titlebar")
        bar.setFixedHeight(self._titlebar_height)
        bar_lay = QHBoxLayout(bar)
        bar_lay.setContentsMargins(10, 4, 6, 4)
        title = QLabel("待办", bar)
        tf = QFont()
        tf.setPointSize(11)
        tf.setBold(True)
        title.setFont(tf)
        title.setStyleSheet("color:#fff; background: transparent;")
        self.min_btn = QPushButton("—", bar)
        self.min_btn.setFixedSize(22, 22)
        self.min_btn.setCursor(Qt.PointingHandCursor)
        self.min_btn.setToolTip("最小化到托盘")
        self.min_btn.setStyleSheet(
            "QPushButton { color:#ddd; background:transparent; border:none; font-size:14px; }"
            "QPushButton:hover { color:#fff; }"
        )
        self.min_btn.clicked.connect(self._minimize_to_tray)
        bar_lay.addWidget(title)
        bar_lay.addStretch(1)
        bar_lay.addWidget(self.min_btn)

        # 让标题栏空白区域也能拖动窗口
        def _bar_mouse_press(event):
            if event.button() == Qt.LeftButton:
                # 将 bar 本地坐标转换为 MainWindow 本地坐标
                global_pos = event.globalPos()
                if self._is_titlebar_drag(global_pos):
                    self._drag_pos = global_pos - self.frameGeometry().topLeft()
                    event.accept()
                    return
            # 不处理则调用原始的 QWidget.mousePressEvent
            QWidget.mousePressEvent(bar, event)

        def _bar_mouse_move(event):
            if self._drag_pos is not None and event.buttons() & Qt.LeftButton:
                self.move(event.globalPos() - self._drag_pos)
                event.accept()
                return
            QWidget.mouseMoveEvent(bar, event)

        def _bar_mouse_release(event):
            self._drag_pos = None
            QWidget.mouseReleaseEvent(bar, event)

        bar.mousePressEvent = _bar_mouse_press
        bar.mouseMoveEvent = _bar_mouse_move
        bar.mouseReleaseEvent = _bar_mouse_release
        title.mousePressEvent = _bar_mouse_press
        title.mouseMoveEvent = _bar_mouse_move
        title.mouseReleaseEvent = _bar_mouse_release
        root.addWidget(bar)

        # 任务列表
        self.scroll = QScrollArea(self)
        self.scroll.setWidgetResizable(True)
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.scroll.setStyleSheet(
            "QScrollArea { background: transparent; border: none; }"
            "QScrollBar:vertical { background: transparent; width:6px; }"
            "QScrollBar::handle:vertical { background: rgba(255,255,255,0.25); border-radius:3px; }"
            "QScrollBar::add-line, QScrollBar::sub-line { height:0; }"
        )
        self.list_host = QWidget()
        self.list_host.setStyleSheet("background: transparent;")
        self.list_lay = QVBoxLayout(self.list_host)
        self.list_lay.setContentsMargins(4, 2, 4, 2)
        self.list_lay.setSpacing(2)
        self.list_lay.addStretch(1)  # 底部 stretch，确保任务项顶部对齐
        self.scroll.setWidget(self.list_host)
        root.addWidget(self.scroll, 1)

        # 底部添加栏
        self.add_bar = AddBar(self._on_add, self)
        root.addWidget(self.add_bar)

    def _minimize_to_tray(self) -> None:
        self.hide()

    # ---------- 鼠标拖动（用 y 坐标判断，不依赖 childAt）----------
    def _is_titlebar_drag(self, global_pos: QPoint) -> bool:
        """判断全局坐标是否在标题栏拖动区域（排除最小化按钮）"""
        local_pos = self.mapFromGlobal(global_pos)
        if local_pos.y() >= self._titlebar_height:
            return False
        if self.min_btn.geometry().contains(local_pos):
            return False
        return True

    def mousePressEvent(self, event) -> None:
        if event.button() == Qt.LeftButton:
            if self._is_titlebar_drag(event.globalPos()):
                self._drag_pos = event.globalPos() - self.frameGeometry().topLeft()
                event.accept()
                return
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event) -> None:
        if self._drag_pos is not None and event.buttons() & Qt.LeftButton:
            self.move(event.globalPos() - self._drag_pos)
            event.accept()
            return
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event) -> None:
        self._drag_pos = None
        super().mouseReleaseEvent(event)

    # 不重写 wheelEvent，让 Qt 的 QScrollArea 原生处理滚轮

    def _build_tray(self) -> None:
        self.tray = QSystemTrayIcon(self._make_icon(), self)
        self.tray.setToolTip("桌面待办")
        menu = QMenu()
        act_show = QAction("显示挂件", self)
        act_show.triggered.connect(self._show_widget)
        act_done = QAction("查看已完成…", self)
        act_done.triggered.connect(self._open_done)
        act_trash = QAction("回收站…", self)
        act_trash.triggered.connect(self._open_trash)
        act_quit = QAction("退出", self)
        act_quit.triggered.connect(QApplication.quit)
        menu.addAction(act_show)
        menu.addSeparator()
        menu.addAction(act_done)
        menu.addAction(act_trash)
        menu.addSeparator()
        menu.addAction(act_quit)
        self.tray.setContextMenu(menu)
        self.tray.activated.connect(self._on_tray_activated)
        self.tray.show()

    def _make_icon(self) -> QIcon:
        pix = QPixmap(32, 32)
        pix.fill(Qt.transparent)
        p = QPainter(pix)
        p.setRenderHint(QPainter.Antialiasing)
        p.setBrush(QColor("#4f8cff"))
        p.setPen(Qt.NoPen)
        p.drawRoundedRect(4, 4, 24, 24, 6, 6)
        p.setPen(QColor("#ffffff"))
        f = QFont()
        f.setBold(True)
        f.setPointSize(14)
        p.setFont(f)
        p.drawText(pix.rect(), Qt.AlignCenter, "✓")
        p.end()
        return QIcon(pix)

    # ---------- 毛玻璃 ----------
    def showEvent(self, event) -> None:
        super().showEvent(event)
        # 暂时禁用 acrylic 测试鼠标事件
        # if not self._acrylic_on:
        #     self._acrylic_on = enable_acrylic(int(self.winId()))

    def paintEvent(self, event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setBrush(QColor(24, 24, 30, 0 if self._acrylic_on else 200))
        p.setPen(Qt.NoPen)
        p.drawRoundedRect(self.rect(), 12, 12)

    # ---------- 任务流 ----------
    def refresh(self) -> None:
        # 清掉所有任务项，但保留最后的 stretch
        while self.list_lay.count() > 1:
            item = self.list_lay.takeAt(0)
            w = item.widget()
            if w:
                w.deleteLater()
        # 在 stretch 之前插入新的任务项
        for task in self.store.active_sorted():
            row = TaskRow(task, self.list_host)
            row.completed.connect(self._on_complete)
            row.trashed.connect(self._on_trash)
            row.edited.connect(self._on_edit)
            row.priority_changed.connect(self._on_priority)
            self.list_lay.insertWidget(self.list_lay.count() - 1, row)

    def _on_add(self, text: str, priority: str) -> None:
        self.store.add(text, priority)
        self.refresh()

    def _on_complete(self, task_id: str) -> None:
        self.store.complete(task_id)
        self.refresh()

    def _on_trash(self, task_id: str) -> None:
        self.store.to_trash(task_id)
        self.refresh()

    def _on_edit(self, task_id: str, text: str) -> None:
        self.store.edit(task_id, text)

    def _on_priority(self, task_id: str, priority: str) -> None:
        self.store.set_priority(task_id, priority)
        self.refresh()

    # ---------- 托盘动作 ----------
    def _show_widget(self) -> None:
        self.show()
        self.raise_()
        self.activateWindow()

    def _on_tray_activated(self, reason) -> None:
        if reason == QSystemTrayIcon.Trigger:
            if self.isVisible():
                self.hide()
            else:
                self._show_widget()

    def _open_done(self) -> None:
        DoneDialog(self.store, self).exec()

    def _open_trash(self) -> None:
        TrashDialog(self.store, on_change=self.refresh, parent=self).exec()

    def closeEvent(self, event) -> None:
        event.ignore()
        self.hide()
