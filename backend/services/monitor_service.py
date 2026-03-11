"""
监控服务（教师版）
==================
负责麦克风录音、ASR 转文字、学生提问检测与 WebSocket 事件推送
"""

import asyncio
from difflib import SequenceMatcher
import json
import logging
import os
import re
import threading
from datetime import datetime
from typing import List, Set, Optional, Tuple

from fastapi import WebSocket

from config import DATA_DIR
from services.asr_service import create_asr, BaseASR, LocalASR
from services.llm_service import LLMService
from services.transcript_service import TranscriptService

logger = logging.getLogger(__name__)


class MonitorService:
    """课堂监控服务 - 核心后台服务（教师版）"""

    SUMMARY_TRIGGER_LINES = 50

    # 学生提问句型特征（用于快速预检）
    QUESTION_PATTERNS = [
        r"[？?]$",                     # 以问号结尾
        r"^(老师|请问|我想问|我有个问题)",  # 常见提问开头
        r"(什么|为什么|怎么|如何|是不是|对不对|能不能|可以吗|吗$|呢$)",  # 疑问词
        r"(不懂|不明白|不理解|没听懂|能解释|能说明)",  # 请求解释
    ]

    def __init__(self):
        # 学生提问检测状态
        self._last_question_time: float = 0
        self._question_cooldown: float = 10.0  # 10秒内不重复触发同一问题

        # 录音状态
        self.is_monitoring: bool = False
        self.is_paused: bool = False

        # ASR 实例
        self._asr: Optional[BaseASR] = None

        # 用于从 ASR 回调线程安全地广播到 WebSocket 的事件循环
        self._loop: Optional[asyncio.AbstractEventLoop] = None

        # WebSocket 连接池
        self._websockets: Set[WebSocket] = set()

        # 转录文件路径
        self.transcript_path = os.path.join(DATA_DIR, "class_transcript.txt")
        self._llm_service = LLMService()
        self._state_lock = threading.RLock()

        # 会话状态
        self._session_start_marker: str = ""
        self._session_end_marker: str = ""
        self._course_name: str = ""
        self._active_material_name: str = ""
        self._partial_line: Optional[Tuple[str, str]] = None
        self._recent_entries: List[Tuple[str, str]] = []
        self._recent_normalized_entries: List[str] = []
        self._rolling_summary: str = ""
        self._summary_source_entries: List[Tuple[str, str]] = []
        self._summary_task_running: bool = False

        # ASR 增量文本追踪
        self._last_asr_text: str = ""

    def _is_sentence_closed(self, text: str) -> bool:
        return bool(re.search(r"[。！？!?；;……]$", text.strip()))

    def _seconds_between_timestamps(self, earlier: str, later: str) -> Optional[float]:
        try:
            start = datetime.strptime(earlier, "%H:%M:%S")
            end = datetime.strptime(later, "%H:%M:%S")
        except ValueError:
            return None

        delta = (end - start).total_seconds()
        if delta < 0:
            delta += 24 * 60 * 60
        return delta

    def _replace_last_entry_locked(self, timestamp: str, text: str):
        if self._recent_entries:
            self._recent_entries[-1] = (timestamp, text)
        if self._summary_source_entries:
            self._summary_source_entries[-1] = (timestamp, text)

        dedupe_text = self._normalize_for_dedupe(text)
        if dedupe_text:
            if self._recent_normalized_entries:
                self._recent_normalized_entries[-1] = dedupe_text
            else:
                self._recent_normalized_entries.append(dedupe_text)

    def _append_or_merge_local_entry_locked(self, timestamp: str, text: str) -> tuple[bool, str]:
        cleaned = self._normalize_text(text)
        if not cleaned or not self._is_meaningful_text(cleaned):
            return False, ""

        if not self._summary_source_entries:
            return self._append_entry_locked(timestamp, cleaned), cleaned

        last_timestamp, last_text = self._summary_source_entries[-1]
        previous = self._normalize_text(last_text)
        if not previous:
            return self._append_entry_locked(timestamp, cleaned), cleaned

        gap_seconds = self._seconds_between_timestamps(last_timestamp, timestamp)
        can_try_merge = gap_seconds is not None and gap_seconds <= 3
        merged_text = ""

        if can_try_merge:
            if cleaned.startswith(previous) and len(cleaned) > len(previous):
                merged_text = cleaned
            elif (
                len(previous) <= 4
                or not self._is_sentence_closed(previous)
            ) and not self._is_near_duplicate_locked(cleaned):
                merged_text = f"{previous}{cleaned}".strip()

        if merged_text and self._is_meaningful_text(merged_text):
            self._replace_last_entry_locked(timestamp, merged_text)
            return True, merged_text

        appended = self._append_entry_locked(timestamp, cleaned)
        return appended, cleaned if appended else ""

    def get_all_keywords(self) -> List[str]:
        """保留兼容接口，返回空列表（教师版不使用关键词模式）"""
        return []

    def get_warning_keywords(self) -> List[str]:
        """保留兼容接口，返回空列表"""
        return []

    def update_custom_keywords(self, keywords: List[str]):
        """保留兼容接口（教师版不使用关键词）"""
        pass

    def _is_question_sentence(self, text: str) -> bool:
        """快速判断文本是否包含学生提问特征。"""
        for pattern in self.QUESTION_PATTERNS:
            if re.search(pattern, text):
                return True
        return False

    def reload_keywords(self):
        """保留兼容接口"""
        return {"danger": [], "warning": []}

    def register_websocket(self, ws: WebSocket):
        """注册 WebSocket 连接"""
        self._websockets.add(ws)

    def unregister_websocket(self, ws: WebSocket):
        """注销 WebSocket 连接"""
        self._websockets.discard(ws)

    async def _broadcast_alert(self, message: dict):
        """向所有已连接的 WebSocket 客户端广播警报"""
        dead_connections = set()
        for ws in self._websockets:
            try:
                await ws.send_text(json.dumps(message, ensure_ascii=False))
            except Exception:
                dead_connections.add(ws)
        # 清理断开的连接
        self._websockets -= dead_connections

    def _check_keywords(self, text: str, keywords: List[str]) -> List[str]:
        """保留兼容接口，教师版不使用。"""
        return []

    def _check_alerts(self, text: str) -> dict:
        """保留兼容接口，教师版不使用关键词警报。"""
        return {"danger": [], "warning": []}

    def _create_and_start_asr(self):
        self._asr = create_asr(on_text=self._on_asr_text)
        if isinstance(self._asr, LocalASR):
            self._asr.on_text = self._on_local_asr_text
        self._asr.start()

    async def start(self, course_name: str = "", material_name: str = "") -> dict:
        """启动监控服务"""
        if self.is_monitoring:
            return {"status": "already_running", "message": "监控服务已在运行中"}

        self.is_monitoring = True
        self.is_paused = False

        # 保存当前事件循环引用，供 ASR 回调使用
        self._loop = asyncio.get_running_loop()

        self._course_name = course_name.strip()
        self._active_material_name = material_name.strip()
        self._reset_session_state()
        self._flush_transcript_file()

        # 创建 ASR 实例并启动
        # 本地 ASR 使用独立的回调（每句新建一行），线上 ASR 使用流式回调
        self._create_and_start_asr()

        return {"status": "started", "message": "课堂监听已启动 🎓 实时转录和学生提问检测已开始"}

    async def pause(self) -> dict:
        """暂停监控并释放当前 ASR。"""
        if not self.is_monitoring:
            return {"status": "not_running", "message": "监控服务未在运行"}

        if self.is_paused:
            return {"status": "already_paused", "message": "监控服务已暂停"}

        self.is_paused = True

        if self._asr:
            self._asr.stop()
            self._asr = None

        with self._state_lock:
            if self._partial_line and self._partial_line[1].strip():
                timestamp, text = self._partial_line
                appended = self._append_entry_locked(timestamp, text)
                self._partial_line = None
                if appended:
                    self._flush_transcript_file()

        return {"status": "paused", "message": "监控已暂停"}

    async def resume(self) -> dict:
        """继续监控。"""
        if not self.is_monitoring:
            return {"status": "not_running", "message": "监控服务未在运行"}

        if not self.is_paused:
            return {"status": "not_paused", "message": "监控当前未暂停"}

        self.is_paused = False
        self._loop = asyncio.get_running_loop()
        self._create_and_start_asr()
        return {"status": "resumed", "message": "监控已继续"}

    async def stop(self) -> dict:
        """停止监控服务"""
        if not self.is_monitoring:
            return {"status": "not_running", "message": "监控服务未在运行"}

        self.is_monitoring = False
        self.is_paused = False

        # 停止 ASR
        if self._asr:
            self._asr.stop()
            self._asr = None

        with self._state_lock:
            if self._partial_line and self._partial_line[1].strip():
                timestamp, text = self._partial_line
                self._append_entry_locked(timestamp, text)
                self._partial_line = None

            self._session_end_marker = (
                f"=== 课堂记录 结束于 {datetime.now().strftime('%Y-%m-%d %H:%M:%S')} ==="
            )
            self._flush_transcript_file()

        return {"status": "stopped", "message": "监控已停止", "course_name": self._course_name}

    def _reset_session_state(self):
        now = datetime.now().strftime('%Y-%m-%d %H:%M:%S')
        with self._state_lock:
            self._session_start_marker = f"=== 课堂记录 开始于 {now} ==="
            self._session_end_marker = ""
            self._partial_line = None
            self._recent_entries = []
            self._recent_normalized_entries = []
            self._rolling_summary = ""
            self._summary_source_entries = []
            self._summary_task_running = False
            self._last_asr_text = ""

    def _normalize_text(self, text: str) -> str:
        text = re.sub(r"\s+", " ", text or "")
        return text.strip()

    def _normalize_for_dedupe(self, text: str) -> str:
        normalized = self._normalize_text(text)
        return normalized.rstrip("。？！；!?;，,、 ")

    def _is_meaningful_text(self, text: str) -> bool:
        normalized = self._normalize_for_dedupe(text)
        if len(normalized) < 2:
            return False

        compact = re.sub(r"[\s\W_]+", "", normalized, flags=re.UNICODE)
        if len(compact) < 2:
            return False

        return bool(re.search(r"[A-Za-z0-9\u4e00-\u9fff]", compact))

    def _is_near_duplicate_locked(self, text: str) -> bool:
        dedupe_text = self._normalize_for_dedupe(text)
        if not dedupe_text:
            return True

        for recent in self._recent_normalized_entries[-8:]:
            if dedupe_text == recent:
                return True

            shorter_len = min(len(dedupe_text), len(recent))
            longer_len = max(len(dedupe_text), len(recent))

            if shorter_len >= 4 and (dedupe_text in recent or recent in dedupe_text):
                if shorter_len / longer_len >= 0.8:
                    return True

            if shorter_len >= 6:
                similarity = SequenceMatcher(None, dedupe_text, recent).ratio()
                if similarity >= 0.88:
                    return True

        return False

    def _append_entry_locked(self, timestamp: str, text: str) -> bool:
        cleaned = self._normalize_text(text)
        if not cleaned or not self._is_meaningful_text(cleaned):
            return False

        dedupe_text = self._normalize_for_dedupe(cleaned)
        if self._is_near_duplicate_locked(cleaned):
            return False

        self._recent_entries.append((timestamp, cleaned))
        self._summary_source_entries.append((timestamp, cleaned))
        if dedupe_text:
            self._recent_normalized_entries.append(dedupe_text)
            self._recent_normalized_entries = self._recent_normalized_entries[-12:]
        return True

    def _flush_transcript_file(self):
        lines: List[str] = [self._session_start_marker, ""]

        if self._course_name:
            lines.append(f"课程：{self._course_name}")
        if self._active_material_name:
            lines.append(f"参考资料：{self._active_material_name}")
        if self._course_name or self._active_material_name:
            lines.append("")

        if self._rolling_summary:
            lines.extend([
                TranscriptService.SUMMARY_START_MARKER,
                self._rolling_summary.strip(),
                TranscriptService.SUMMARY_END_MARKER,
                "",
            ])

        for timestamp, text in self._summary_source_entries:
            lines.append(f"[{timestamp}] {text}")

        if self._session_end_marker:
            lines.extend(["", self._session_end_marker])

        try:
            with open(self.transcript_path, "w", encoding="utf-8") as f:
                f.write("\n".join(lines).rstrip() + "\n")
        except Exception:
            logger.exception("写入转录文件失败")

    def _schedule_summary_locked(self):
        if self._summary_task_running or not self._loop:
            return
        if len(self._summary_source_entries) < self.SUMMARY_TRIGGER_LINES:
            return

        chunk = list(self._summary_source_entries[:self.SUMMARY_TRIGGER_LINES])
        previous_summary = self._rolling_summary
        self._summary_task_running = True
        asyncio.run_coroutine_threadsafe(
            self._run_summary_task(previous_summary, chunk),
            self._loop,
        )

    async def _run_summary_task(
        self,
        previous_summary: str,
        chunk: List[Tuple[str, str]],
    ):
        chunk_lines = [f"[{timestamp}] {text}" for timestamp, text in chunk]
        try:
            new_summary = await self._llm_service.compress_monitoring_progress(
                previous_summary=previous_summary,
                recent_lines=chunk_lines,
            )
        except Exception:
            with self._state_lock:
                self._summary_task_running = False
            return

        with self._state_lock:
            expected_chunk = self._summary_source_entries[:len(chunk)]
            if expected_chunk == chunk:
                self._rolling_summary = new_summary.strip()
                del self._summary_source_entries[:len(chunk)]
            self._summary_task_running = False
            self._flush_transcript_file()
            self._schedule_summary_locked()

    def _on_local_asr_text(self, text: str, is_final: bool):
        """
        本地 ASR 识别回调 - 每识别一句话就追加一行到转录文件。
        同时检测是否为学生提问句，若是则广播 question_detected 事件。
        """
        if not self.is_monitoring or self.is_paused or not text.strip():
            return

        timestamp = datetime.now().strftime("%H:%M:%S")

        with self._state_lock:
            appended, alert_text = self._append_or_merge_local_entry_locked(timestamp, text)
            if appended:
                self._flush_transcript_file()
                self._schedule_summary_locked()

        if not appended:
            return

        # 广播实时转录文本
        if self._loop:
            asyncio.run_coroutine_threadsafe(
                self._broadcast_alert({"type": "transcript_update", "text": alert_text, "timestamp": timestamp}),
                self._loop,
            )

        # 学生提问检测（快速预检，LLM 精确识别在 question_router 中）
        if self._is_question_sentence(alert_text) and self._loop:
            import time
            now = time.time()
            if now - self._last_question_time > self._question_cooldown:
                self._last_question_time = now
                event = {
                    "type": "question_detected",
                    "text": alert_text,
                    "timestamp": timestamp,
                    "confidence": "low",  # 预检置信度低，需 LLM 确认
                }
                asyncio.run_coroutine_threadsafe(
                    self._broadcast_alert(event), self._loop
                )

    def _on_asr_text(self, text: str, is_final: bool):
        """
        ASR 识别回调 (可能从非主线程调用) —— 用于线上流式 ASR。

        仅把最终稳定的句子写入转录文件。
        流式修正中的 partial 文本只暂存在内存中，停止监控时再兜底写入一次。
        检测到学生提问时广播 question_detected 事件。
        """
        if not self.is_monitoring or self.is_paused or not text.strip():
            return

        timestamp = datetime.now().strftime("%H:%M:%S")
        logger.info("[ASR] on_text (len=%d): %s", len(text), text[:60])

        alert_text = ""
        do_question_check = False

        with self._state_lock:
            cleaned = self._normalize_text(text)
            self._last_asr_text = cleaned

            appended_any = False
            partial_text = None
            if is_final:
                self._partial_line = None
                appended_any = self._append_entry_locked(timestamp, cleaned)
            elif self._is_meaningful_text(cleaned) and not self._is_near_duplicate_locked(cleaned):
                self._partial_line = (timestamp, cleaned)
                partial_text = cleaned

            if appended_any:
                self._flush_transcript_file()
                alert_text = cleaned
                do_question_check = True
                self._schedule_summary_locked()

        if do_question_check and self._loop:
            asyncio.run_coroutine_threadsafe(
                self._broadcast_alert({"type": "transcript_update", "text": alert_text, "is_final": True, "timestamp": timestamp}),
                self._loop,
            )
        elif partial_text and self._loop:
            asyncio.run_coroutine_threadsafe(
                self._broadcast_alert({"type": "transcript_update", "text": partial_text, "is_final": False, "timestamp": timestamp}),
                self._loop,
            )

        if do_question_check and self._is_question_sentence(alert_text) and self._loop:
            import time
            now = time.time()
            if now - self._last_question_time > self._question_cooldown:
                self._last_question_time = now
                event = {
                    "type": "question_detected",
                    "text": alert_text,
                    "timestamp": timestamp,
                    "confidence": "low",
                }
                asyncio.run_coroutine_threadsafe(
                    self._broadcast_alert(event), self._loop
                )
