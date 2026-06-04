"""任务行控件 + 紧急度色块 + 内联编辑 + 完成动画。"""

from __future__ import annotations

from PySide6.QtCore import (
    Qt,
    Signal,
    Property,
    QPropertyAnimation,
    QEasingCurve,
    QSequentialAnimationGroup,
    QPoint,
)
from PySide6.QtGui import (
    QColor,
    QPainter,
    QFont,
    QPen,
    QAction,
    QIcon,
    QPixmap,
    QWheelEvent,
)
from PySide6.QtWidgets import (
    QWidget,
    QLabel,
    QLineEdit,
    QHBoxLayout,
    QPushButton,
    QGraphicsOpacityEffect,
    QMenu,
    QScrollArea,
    QApplication,
)

# 紧急度颜色
PRIORITY_COLORS = {
    "high": QColor("#ff5c5c"),  # 红
    "mid": QColor("#ffcf3f"),   # 黄
    "low": QColor("#4fd97a"),   # 绿
}


class ColorDot(QWidget):
    """紧急度小圆点，点击弹出三色菜单选择。

    hover 时显示完成勾选圈，点击即完成。
    正常状态显示优先级色块。
    """

    priority_changed = Signal(str)  # 用户选了新优先级
    completed = Signal()  # 用户点击完成

    def __init__(self, priority: str, parent=None) -> None:
        super().__init__(parent)
        self._priority = priority
        self._hover = False
        self.setFixedSize(18, 18)
        self.setCursor(Qt.PointingHandCursor)
        self.setToolTip("点击色块改紧急度 / hover后点勾完成")
        self.setMouseTracking(True)

    def priority(self) -> str:
        return self._priority

    def set_priority(self, p: str) -> None:
        if p != self._priority:
            self._priority = p
            self.update()

    def set_hover(self, hovered: bool) -> None:
        """由父容器 TaskRow 调用，设置 hover 状态"""
        if self._hover != hovered:
            self._hover = hovered
            self.update()

    def mousePressEvent(self, event) -> None:
        if event.button() == Qt.LeftButton:
            if self._hover:
                # hover 状态下点击 = 完成
                self.completed.emit()
            else:
                # 正常状态点击 = 弹出紧急度菜单
                self._show_menu()
            event.accept()
            return
        super().mousePressEvent(event)

    def paintEvent(self, _event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)

        if self._hover:
            # hover 状态：显示白色勾
            pen = QPen(QColor("#ffffff"), 2)
            p.setPen(pen)
            p.drawLine(4, 9, 7, 12)
            p.drawLine(7, 12, 13, 5)
        else:
            # 正常状态：显示优先级色块
            color = PRIORITY_COLORS.get(self._priority, PRIORITY_COLORS["mid"])
            p.setBrush(color)
            p.setPen(Qt.NoPen)
            p.drawEllipse(4, 4, 10, 10)

    def _show_menu(self) -> None:
        menu = QMenu(self)
        menu.setStyleSheet(
            "QMenu { background: #2a2a35; color: #eee; border: 1px solid #444;"
            " border-radius: 6px; padding: 4px; }"
            "QMenu::item { padding: 4px 4px; border-radius: 3px; min-width: 50px; }"
            "QMenu::item:selected { background: rgba(255,255,255,0.1); }"
        )
        items = [
            ("high", "🔴 高"),
            ("mid", "🟡 中"),
            ("low", "🟢 低"),
        ]
        for pri, label in items:
            act = QAction(label, menu)
            act.setData(pri)
            menu.addAction(act)

        action = menu.exec(self.mapToGlobal(QPoint(0, self.height() + 4)))
        if action:
            new_pri = action.data()
            if new_pri != self._priority:
                self.set_priority(new_pri)
                self.priority_changed.emit(new_pri)


class TaskLabel(QLabel):
    """任务文字。支持删除线进度动画 (strike 0..1)，hover 显示 I 形光标。

    忽略所有鼠标事件，让事件冒泡到父容器处理。
    """

    def __init__(self, text: str, parent=None) -> None:
        super().__init__(text, parent)
        self._strike = 0.0
        self.setCursor(Qt.IBeamCursor)
        self.setMouseTracking(True)
        f = QFont()
        f.setPointSize(11)
        f.setBold(True)
        self.setFont(f)
        self.setStyleSheet("color: #ffffff; background: transparent;")

    def get_strike(self) -> float:
        return self._strike

    def set_strike(self, v: float) -> None:
        self._strike = v
        self.update()

    strike = Property(float, get_strike, set_strike)

    def mousePressEvent(self, event) -> None:
        event.ignore()  # 不处理，让事件冒泡到 TaskRow

    def paintEvent(self, event) -> None:
        super().paintEvent(event)
        if self._strike <= 0:
            return
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        metrics = self.fontMetrics()
        text_w = min(metrics.horizontalAdvance(self.text()), self.width())
        y = self.height() // 2
        pen = QPen(QColor("#ffffff"))
        pen.setWidth(2)
        p.setPen(pen)
        p.drawLine(0, y, int(text_w * self._strike), y)


class TaskRow(QWidget):
    """一行任务。

    交互：
      - hover 整行 → 左侧色块变勾，点勾 = 完成（删除线→淡出）
      - 点文字 = 进入内联编辑（回车存 / Esc 取消）
      - hover 右侧 × = 删到回收站
      - 点色块（非 hover）→ 弹出三色菜单选紧急度
    """

    completed = Signal(str)        # task_id
    trashed = Signal(str)          # task_id
    edited = Signal(str, str)      # task_id, new_text
    priority_changed = Signal(str, str)  # task_id, new_priority

    def __init__(self, task: dict, parent=None) -> None:
        super().__init__(parent)
        self._id = task["id"]
        self._text = task["text"]
        self._editing = False
        self._completing = False
        self.setMouseTracking(True)
        self.setMinimumHeight(30)

        # 紧急度色块 + hover 完成勾（合一）
        self.dot = ColorDot(task.get("priority", "mid"), self)
        self.dot.priority_changed.connect(
            lambda pri: self.priority_changed.emit(self._id, pri)
        )
        self.dot.completed.connect(self._on_complete)

        # 任务文字（忽略鼠标事件，让 TaskRow 处理）
        self.label = TaskLabel(self._text, self)

        # 内联编辑器（隐藏）
        self.editor = QLineEdit(self)
        self.editor.setText(self._text)
        self.editor.hide()
        self.editor.setStyleSheet(
            "QLineEdit { color:#fff; background: rgba(255,255,255,0.12);"
            " border:1px solid rgba(255,255,255,0.3); border-radius:4px; padding:2px 4px; }"
        )
        self.editor.returnPressed.connect(self._commit_edit)
        self.editor.editingFinished.connect(self._commit_edit)

        # 删除按钮（hover 时显示）
        self.del_btn = QPushButton("×", self)
        self.del_btn.setFixedSize(18, 18)
        self.del_btn.setCursor(Qt.PointingHandCursor)
        self.del_btn.setToolTip("删除到回收站")
        self.del_btn.setStyleSheet(
            "QPushButton { color:#bbb; background: transparent; border:none; font-size:14px; }"
            "QPushButton:hover { color:#ff6b6b; }"
        )
        self.del_btn.hide()
        self.del_btn.clicked.connect(lambda: self.trashed.emit(self._id))

        lay = QHBoxLayout(self)
        lay.setContentsMargins(6, 3, 6, 3)
        lay.setSpacing(6)
        lay.addWidget(self.dot, 0, Qt.AlignVCenter)
        lay.addWidget(self.label, 1)
        lay.addWidget(self.editor, 1)
        lay.addWidget(self.del_btn, 0, Qt.AlignVCenter)

    def _on_complete(self) -> None:
        if self._completing or self._editing:
            return
        self._play_complete()

    # ---------- 编辑 ----------
    def _begin_edit(self) -> None:
        if self._completing:
            return
        self._editing = True
        self.dot.set_hover(False)  # 编辑时圆圈回到紧急度状态
        self.editor.setText(self._text)
        self.label.hide()
        self.editor.show()
        self.editor.setFocus()
        self.editor.selectAll()

    def _commit_edit(self) -> None:
        if not self._editing:
            return
        self._editing = False
        new_text = self.editor.text().strip()
        self.editor.hide()
        self.label.show()
        if new_text and new_text != self._text:
            self._text = new_text
            self.label.setText(new_text)
            self.edited.emit(self._id, new_text)

    def keyPressEvent(self, event) -> None:
        if self._editing and event.key() == Qt.Key_Escape:
            self._editing = False
            self.editor.hide()
            self.label.show()
            return
        super().keyPressEvent(event)

    def enterEvent(self, event) -> None:
        """鼠标进入任务行时，更新 ColorDot 状态"""
        if not self._completing:
            self.dot.set_hover(True)
        self.del_btn.show()

    def leaveEvent(self, _event) -> None:
        """鼠标离开任务行时，更新 ColorDot 状态"""
        self.dot.set_hover(False)
        self.del_btn.hide()

    # ---------- 点击处理 ----------
    def mousePressEvent(self, event) -> None:
        if event.button() == Qt.LeftButton and not self._editing and not self._completing:
            # 点击文字区域 = 编辑
            child = self.childAt(event.position().toPoint())
            if child == self.label:
                self._begin_edit()
                event.accept()
                return
        super().mousePressEvent(event)

    # ---------- 完成动画 ----------
    def _play_complete(self) -> None:
        self._completing = True
        self.del_btn.hide()
        self.setCursor(Qt.ArrowCursor)

        # 1) 删除线从左划到右
        strike = QPropertyAnimation(self.label, b"strike", self)
        strike.setStartValue(0.0)
        strike.setEndValue(1.0)
        strike.setDuration(260)
        strike.setEasingCurve(QEasingCurve.OutCubic)

        # 2) 整行淡出
        effect = QGraphicsOpacityEffect(self)
        self.setGraphicsEffect(effect)
        fade = QPropertyAnimation(effect, b"opacity", self)
        fade.setStartValue(1.0)
        fade.setEndValue(0.0)
        fade.setDuration(220)

        group = QSequentialAnimationGroup(self)
        group.addAnimation(strike)
        group.addAnimation(fade)
        group.finished.connect(lambda: self.completed.emit(self._id))
        self._anim_group = group  # 保持引用，防被回收
        group.start()
