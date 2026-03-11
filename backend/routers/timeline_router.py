"""
问题时间轴路由（教师版）
========================
管理课堂问题时间轴节点：记录、查询、书签
"""

import os
import json
from datetime import datetime
from fastapi import APIRouter
from pydantic import BaseModel
from typing import Optional
from config import DATA_DIR

router = APIRouter()

TIMELINE_DIR = os.path.join(DATA_DIR, "timeline")
TIMELINE_FILE = os.path.join(TIMELINE_DIR, "current_session.json")


class TimelineNode(BaseModel):
    """问题时间轴节点"""
    timestamp: str
    text: str                       # 学生原始问题文本
    student_question: str           # LLM 提取的问题
    one_sentence_answer: str        # 兜底答案
    bookmarked: bool = False        # 是否已书签
    expanded: bool = False          # 老师是否展开过卡片
    repeat_count: int = 1           # 相似问题被追问次数


class AddNodeRequest(BaseModel):
    timestamp: str
    text: str
    student_question: str
    one_sentence_answer: str


class BookmarkRequest(BaseModel):
    node_id: str
    bookmarked: bool


class MarkExpandedRequest(BaseModel):
    node_id: str


def _load_timeline() -> list[dict]:
    os.makedirs(TIMELINE_DIR, exist_ok=True)
    if not os.path.exists(TIMELINE_FILE):
        return []
    try:
        with open(TIMELINE_FILE, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return []


def _save_timeline(nodes: list[dict]):
    os.makedirs(TIMELINE_DIR, exist_ok=True)
    with open(TIMELINE_FILE, "w", encoding="utf-8") as f:
        json.dump(nodes, f, ensure_ascii=False, indent=2)


def _generate_node_id(timestamp: str) -> str:
    return f"q_{timestamp.replace(':', '').replace(' ', '_')}_{datetime.now().strftime('%f')[:4]}"


@router.post("/timeline/add")
async def add_timeline_node(request: AddNodeRequest):
    """添加问题节点到时间轴（当 FallbackPanel 被调用时自动触发）"""
    nodes = _load_timeline()

    # 检查是否与最近节点的问题相似（重复追问检测）
    if nodes:
        last = nodes[-1]
        last_q = last.get("student_question", "")
        new_q = request.student_question
        # 简单文本包含检测
        if last_q and new_q and (last_q in new_q or new_q in last_q or
                                   _text_overlap(last_q, new_q) > 0.7):
            last["repeat_count"] = last.get("repeat_count", 1) + 1
            last["bookmarked"] = True  # 重复追问自动书签
            _save_timeline(nodes)
            return {"status": "merged", "node_id": last["node_id"], "repeat_count": last["repeat_count"]}

    node_id = _generate_node_id(request.timestamp)
    node = {
        "node_id": node_id,
        "timestamp": request.timestamp,
        "text": request.text,
        "student_question": request.student_question,
        "one_sentence_answer": request.one_sentence_answer,
        "bookmarked": False,
        "expanded": False,
        "repeat_count": 1,
        "created_at": datetime.now().isoformat(),
    }
    nodes.append(node)
    _save_timeline(nodes)
    return {"status": "added", "node_id": node_id}


@router.post("/timeline/bookmark")
async def set_bookmark(request: BookmarkRequest):
    """设置或取消书签"""
    nodes = _load_timeline()
    for node in nodes:
        if node.get("node_id") == request.node_id:
            node["bookmarked"] = request.bookmarked
            _save_timeline(nodes)
            return {"status": "success", "node_id": request.node_id, "bookmarked": request.bookmarked}
    return {"status": "not_found", "node_id": request.node_id}


@router.post("/timeline/expanded")
async def mark_expanded(request: MarkExpandedRequest):
    """标记老师展开过某个问题卡片（自动书签）"""
    nodes = _load_timeline()
    for node in nodes:
        if node.get("node_id") == request.node_id:
            node["expanded"] = True
            node["bookmarked"] = True  # 展开过的自动加书签
            _save_timeline(nodes)
            return {"status": "success", "node_id": request.node_id}
    return {"status": "not_found", "node_id": request.node_id}


@router.get("/timeline")
async def get_timeline(bookmarked_only: bool = False):
    """获取当前会话的问题时间轴"""
    nodes = _load_timeline()
    if bookmarked_only:
        nodes = [n for n in nodes if n.get("bookmarked")]
    return {
        "status": "success",
        "total": len(nodes),
        "nodes": nodes,
    }


@router.post("/timeline/clear")
async def clear_timeline():
    """清空当前会话时间轴（课程开始时调用）"""
    _save_timeline([])
    return {"status": "success", "message": "时间轴已清空"}


@router.get("/timeline/summary")
async def timeline_summary():
    """生成关键问题轨迹摘要（课后复盘用）"""
    nodes = _load_timeline()
    bookmarked = [n for n in nodes if n.get("bookmarked")]
    repeated = [n for n in nodes if n.get("repeat_count", 1) > 1]

    lines = []
    for n in bookmarked:
        repeat_hint = f"（追问{n['repeat_count']}次）" if n.get("repeat_count", 1) > 1 else ""
        lines.append(
            f"[{n.get('timestamp', '')}] {n.get('student_question', n.get('text', ''))}"
            f" → {n.get('one_sentence_answer', '')}{repeat_hint}"
        )

    return {
        "status": "success",
        "total_questions": len(nodes),
        "bookmarked_count": len(bookmarked),
        "repeated_questions": len(repeated),
        "trajectory": "\n".join(lines),
        "nodes": bookmarked,
    }


def _text_overlap(a: str, b: str) -> float:
    """计算两段文本的字符级重叠比例（简单实现）"""
    if not a or not b:
        return 0.0
    set_a = set(a)
    set_b = set(b)
    intersection = set_a & set_b
    union = set_a | set_b
    return len(intersection) / len(union) if union else 0.0
