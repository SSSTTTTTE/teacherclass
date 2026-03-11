"""
LLM 服务（教师版）
==================
调用 OpenAI Compatible API 进行学生提问检测、兜底答案生成和课堂总结
"""

import os
import logging
import json
from typing import Optional
from openai import AsyncOpenAI
from dotenv import load_dotenv

load_dotenv()

logger = logging.getLogger(__name__)


class LLMService:
    """大语言模型调用服务 - 兼容 OpenAI API"""

    def __init__(self):
        self.base_url = os.getenv("LLM_BASE_URL", "https://api.openai.com/v1")
        self.api_key = os.getenv("LLM_API_KEY", "")
        self.model = os.getenv("LLM_MODEL", "gpt-4o-mini")

        self.client = AsyncOpenAI(
            base_url=self.base_url,
            api_key=self.api_key,
        )

    async def generate_fallback_answer(self, transcript: str, material: str, detected_question: str | None = None) -> dict:
        """
        学生提问 → 教师兜底答案

        根据最近课堂转录提取学生提问，生成一句话兜底答案 + 可展开的详细说明。
        如果提供 detected_question，优先将其作为学生问题提示 LLM。

        Returns:
            dict with keys: student_question, one_sentence_answer, detail, confidence
        """
        system_prompt = """你是一位经验丰富的老师的课堂实时助手。学生刚刚向老师提出了一个问题。

你的任务：
1. 从课堂转录中精确提取学生刚才提出的问题
2. 给出一句话简洁答案（15字以内，老师可以直接说出口）
3. 给出完整解释（供老师在卡片展开后参考，100字以内）
4. 评估答案置信度（high/low）

要求：
- 答案站在老师的视角，帮助老师解答学生的问题
- 一句话答案必须简洁、专业、口语化，老师可以立即说出
- 如果转录内容不足以确定问题，将 confidence 设为 low
- 输出 JSON 格式（不加 markdown 代码块标记）

JSON 格式：
{
    "student_question": "学生提出的问题",
    "one_sentence_answer": "一句话兜底答案",
    "detail": "完整解释（供展开查看）",
    "confidence": "high 或 low"
}"""

        hint = f"\n\n【已检测到的学生提问】\n{detected_question}" if detected_question else ""
        user_prompt = f"""【课堂转录（最近2分钟）】
{transcript}

【参考资料】
{material if material else "暂无参考资料"}{hint}

请提取学生的问题并生成兜底答案。"""

        try:
            response = await self.client.chat.completions.create(
                model=self.model,
                messages=[
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_prompt}
                ],
                temperature=0.3,
                max_tokens=600,
            )

            content = response.choices[0].message.content.strip()
            try:
                result = json.loads(content)
                return {
                    "student_question": result.get("student_question", "无法识别问题"),
                    "one_sentence_answer": result.get("one_sentence_answer", "暂无答案"),
                    "detail": result.get("detail", ""),
                    "confidence": result.get("confidence", "low"),
                }
            except json.JSONDecodeError:
                return {
                    "student_question": "请查看转录内容",
                    "one_sentence_answer": content[:50] if content else "暂无答案",
                    "detail": content,
                    "confidence": "low",
                }

        except Exception as e:
            return {
                "student_question": "LLM 调用失败",
                "one_sentence_answer": "请检查 API 配置",
                "detail": str(e),
                "confidence": "low",
            }

    async def answer_followup_question(
        self,
        student_question: str,
        fallback_answer: str,
        transcript: str,
        material: str,
        followup: str,
        history: Optional[list] = None,
    ) -> dict:
        """围绕兜底答案继续追问（教师视角）。"""
        safe_history = history or []
        history_text = "\n".join(
            f"{item.get('role', 'user')}: {item.get('content', '')}"
            for item in safe_history[-8:]
            if item.get('content')
        ) or "暂无历史追问"

        system_prompt = """你是一位老师的课堂答疑助手。你需要帮助老师回答学生的追问。

要求：
1. 基于已有的兜底答案和课堂上下文展开回答
2. 回答直接、清晰，适合老师当场讲解
3. 如果上下文不足，明确说明并给出合理推断
4. 不要编造课堂中未提到的内容"""

        user_prompt = f"""【学生原始问题】
{student_question}

【已给出的兜底答案】
{fallback_answer}

【最近课堂转录】
{transcript}

【参考资料】
{material if material else '暂无参考资料'}

【追问历史】
{history_text}

【学生的新追问】
{followup}

请帮助老师回答。"""

        try:
            response = await self.client.chat.completions.create(
                model=self.model,
                messages=[
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_prompt},
                ],
                temperature=0.4,
                max_tokens=800,
            )
            content = (response.choices[0].message.content or "").strip()
            return {"answer": content or "当前没有可用回答。"}
        except Exception as exc:
            return {"answer": f"LLM 调用失败: {exc}，请检查 API 配置"}

    async def summarize_class_status(self, transcript: str, material: str) -> dict:
        """
        课堂状态摘要 - 帮助老师掌握当前教学进展

        Returns:
            dict with key: summary
        """
        system_prompt = """你是一位老师的课堂助手。请根据课堂转录和参考资料，帮助老师了解当前教学状态。

请简洁总结：
1. 当前已讲到的内容进度
2. 学生理解情况（从提问和互动判断）
3. 需要重点关注的知识点或未解答的问题
4. 课堂节奏评估（是否按计划推进）

控制在200字以内，用简洁条目式中文。"""

        user_prompt = f"""【课堂转录】
{transcript}

【参考资料】
{material if material else "暂无参考资料"}

请总结当前课堂状态。"""

        try:
            response = await self.client.chat.completions.create(
                model=self.model,
                messages=[
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_prompt}
                ],
                temperature=0.3,
                max_tokens=500,
            )
            content = response.choices[0].message.content.strip()
            return {"summary": content}
        except Exception as e:
            return {"summary": f"LLM 调用失败: {str(e)}，请检查 API 配置"}

    async def answer_status_question(
        self,
        summary: str,
        transcript: str,
        material: str,
        question: str,
        history: Optional[list] = None,
    ) -> dict:
        """围绕课堂状态继续追问。"""
        safe_history = history or []
        history_text = "\n".join(
            f"{item.get('role', 'user')}: {item.get('content', '')}"
            for item in safe_history[-8:]
            if item.get('content')
        ) or "暂无历史追问"

        system_prompt = """你是一位老师的课堂助手。基于课堂进度摘要和转录内容，回答老师的问题。

要求：
1. 优先依据课堂上下文回答
2. 回答直接有用，帮助老师做决策
3. 如果信息不足，明确指出并给出建议"""

        user_prompt = f"""【当前课堂状态摘要】
{summary}

【最近课堂转录】
{transcript}

【参考资料】
{material if material else '暂无参考资料'}

【已有追问历史】
{history_text}

【老师的问题】
{question}

请直接回答。"""

        try:
            response = await self.client.chat.completions.create(
                model=self.model,
                messages=[
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_prompt},
                ],
                temperature=0.4,
                max_tokens=800,
            )
            content = (response.choices[0].message.content or "").strip()
            return {"answer": content or "当前没有可用回答。"}
        except Exception as exc:
            return {"answer": f"LLM 调用失败: {exc}，请检查 API 配置"}

    async def generate_class_summary(self, transcript: str, material: str) -> str:
        """
        生成课后总结 Markdown 笔记（教师版）

        Returns:
            Markdown 格式的课堂总结
        """
        system_prompt = """你是一位老师的课后复盘助手。请根据课堂录音转录和参考资料，生成一份结构化的 Markdown 课堂总结，供老师课后参考。

笔记应包含以下章节：
# 📚 课堂总结

## 📝 课程概要
（本节课的主题和内容简述）

## ✅ 已完成讲解的知识点
（本节课成功讲解的内容）

## ❓ 学生提问记录
（课堂中出现的学生问题及解答情况）

## ⚠️ 需要跟进的内容
（未解答清楚的问题、需要下节课补充的内容）

## 📌 课堂节奏备注
（时间安排、教学节奏等备注）

请确保内容准确、条理清晰，站在老师视角。"""

        user_prompt = f"""【完整课堂转录】
{transcript}

【参考资料】
{material if material else "暂无参考资料"}

请生成课堂总结。"""

        try:
            response = await self.client.chat.completions.create(
                model=self.model,
                messages=[
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_prompt}
                ],
                temperature=0.5,
                max_tokens=4000,
            )
            return response.choices[0].message.content.strip()

        except Exception as e:
            return f"# ⚠️ 总结生成失败\n\n错误信息: {str(e)}\n\n请检查 LLM API 配置。"

    async def compress_monitoring_progress(self, previous_summary: str, recent_lines: list[str]) -> str:
        """
        将历史摘要和新近课堂记录压缩为新的滚动摘要。

        Args:
            previous_summary: 上一次滚动摘要，首次为空字符串
            recent_lines: 本轮待压缩的课堂记录（建议 50 行）

        Returns:
            新的精简摘要文本
        """
        if not recent_lines:
            return previous_summary.strip()

        system_prompt = """你是一个课堂记录压缩助手。把"历史摘要"和"最新课堂记录"合并成一份更短但信息完整的滚动摘要。

要求：
1. 保留课程主题、关键知识点、学生提问、老师解答、课堂节奏信息
2. 删除口头重复、语气词、无信息量的重复表述
3. 输出精简中文，不要编造内容
4. 控制在300到500字以内
5. 直接输出摘要正文，不要加 markdown 标题、代码块或额外说明"""

        previous_summary = previous_summary.strip() or "暂无历史摘要"
        new_content = "\n".join(recent_lines)
        user_prompt = f"""【历史摘要】
{previous_summary}

【最新课堂记录】
{new_content}

请输出新的滚动摘要。"""

        try:
            response = await self.client.chat.completions.create(
                model=self.model,
                messages=[
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_prompt},
                ],
                temperature=0.3,
                max_tokens=900,
            )
            content = (response.choices[0].message.content or "").strip()
            if not content:
                raise ValueError("LLM 未返回滚动摘要内容")
            return content
        except Exception:
            logger.exception("滚动摘要生成失败")
            raise
