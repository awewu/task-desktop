"""数据层：任务模型 + JSON 存储 + 打分排序。

数据存在软件目录下的 data/tasks.json，结构：
{
  "active":  [task, ...],   # 进行中
  "done":    [task, ...],   # 已完成
  "trash":   [task, ...]    # 回收站
}

task = {
  "id":         str,            # 唯一 id
  "text":       str,            # 任务内容（一句话）
  "priority":   "high"|"mid"|"low",
  "created_at": ISO 字符串,     # 创建时间
  "done_at":    ISO 字符串|None, # 完成时间
  "trashed_at": ISO 字符串|None  # 删除时间
}
"""

from __future__ import annotations

import json
import os
import uuid
from datetime import datetime, date
from typing import Optional

PRIORITY_SCORE = {"high": 5, "mid": 3, "low": 1}

# 软件目录下的 data/tasks.json
_BASE_DIR = os.path.dirname(os.path.abspath(__file__))
_DATA_DIR = os.path.join(_BASE_DIR, "data")
_DATA_FILE = os.path.join(_DATA_DIR, "tasks.json")


def _now_iso() -> str:
    return datetime.now().isoformat(timespec="seconds")


def new_task(text: str, priority: str) -> dict:
    return {
        "id": uuid.uuid4().hex,
        "text": text,
        "priority": priority if priority in PRIORITY_SCORE else "mid",
        "created_at": _now_iso(),
        "done_at": None,
        "trashed_at": None,
    }


def task_score(task: dict, today: Optional[date] = None) -> int:
    """分数 = 紧急度基础分 + 超期天数（按创建日，每天 +1）。"""
    base = PRIORITY_SCORE.get(task.get("priority", "mid"), 3)
    today = today or date.today()
    try:
        created = datetime.fromisoformat(task["created_at"]).date()
        overdue = max(0, (today - created).days)
    except Exception:
        overdue = 0
    return base + overdue


class Store:
    """加载/保存/操作任务数据。所有写操作后立即落盘。"""

    def __init__(self) -> None:
        self.active: list[dict] = []
        self.done: list[dict] = []
        self.trash: list[dict] = []
        self.load()

    # ---------- 持久化 ----------
    def load(self) -> None:
        if not os.path.exists(_DATA_FILE):
            self.active, self.done, self.trash = [], [], []
            return
        try:
            with open(_DATA_FILE, "r", encoding="utf-8") as f:
                data = json.load(f)
            self.active = data.get("active", [])
            self.done = data.get("done", [])
            self.trash = data.get("trash", [])
        except (json.JSONDecodeError, OSError):
            # 文件损坏时不清空：备份后从空开始，避免直接丢数据
            self._backup_corrupt()
            self.active, self.done, self.trash = [], [], []

    def _backup_corrupt(self) -> None:
        try:
            bak = _DATA_FILE + ".corrupt"
            if os.path.exists(_DATA_FILE):
                os.replace(_DATA_FILE, bak)
        except OSError:
            pass

    def save(self) -> None:
        os.makedirs(_DATA_DIR, exist_ok=True)
        data = {"active": self.active, "done": self.done, "trash": self.trash}
        tmp = _DATA_FILE + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
        os.replace(tmp, _DATA_FILE)  # 原子替换，防写一半损坏

    # ---------- 进行中任务的读取 ----------
    def active_sorted(self) -> list[dict]:
        """按分数降序；同分按创建时间升序（老的在上）。"""
        return sorted(
            self.active,
            key=lambda t: (-task_score(t), t.get("created_at", "")),
        )

    def _find(self, lst: list[dict], task_id: str) -> Optional[dict]:
        return next((t for t in lst if t["id"] == task_id), None)

    # ---------- 操作 ----------
    def add(self, text: str, priority: str) -> dict:
        t = new_task(text, priority)
        self.active.append(t)
        self.save()
        return t

    def edit(self, task_id: str, text: str) -> None:
        t = self._find(self.active, task_id)
        if t:
            t["text"] = text
            self.save()

    def set_priority(self, task_id: str, priority: str) -> None:
        t = self._find(self.active, task_id)
        if t and priority in PRIORITY_SCORE:
            t["priority"] = priority
            self.save()

    def complete(self, task_id: str) -> None:
        t = self._find(self.active, task_id)
        if t:
            self.active.remove(t)
            t["done_at"] = _now_iso()
            self.done.append(t)
            self.save()

    def to_trash(self, task_id: str) -> None:
        t = self._find(self.active, task_id)
        if t:
            self.active.remove(t)
            t["trashed_at"] = _now_iso()
            self.trash.append(t)
            self.save()

    # ---------- 已完成 ----------
    def done_sorted(self) -> list[dict]:
        """按完成时间倒序。"""
        return sorted(self.done, key=lambda t: t.get("done_at") or "", reverse=True)

    # ---------- 回收站 ----------
    def trash_sorted(self) -> list[dict]:
        return sorted(self.trash, key=lambda t: t.get("trashed_at") or "", reverse=True)

    def restore(self, task_id: str) -> None:
        t = self._find(self.trash, task_id)
        if t:
            self.trash.remove(t)
            t["trashed_at"] = None
            self.active.append(t)
            self.save()

    def delete_forever(self, task_id: str) -> None:
        t = self._find(self.trash, task_id)
        if t:
            self.trash.remove(t)
            self.save()

    def empty_trash(self) -> None:
        self.trash.clear()
        self.save()
