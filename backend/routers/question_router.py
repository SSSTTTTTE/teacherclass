"""
学生提问路由（教师版）
======================
检测到学生提问后，调用 LLM 生成兜底答案和课堂状态摘要
"""

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel
from services.llm_service import LLMService
from services.transcript_service import TranscriptService

router = APIRouter()

llm_service = LLMService()
transcript_service = TranscriptService()


class HistoryItem(BaseModel):
    role: str
    content: str


class AnswerRequest(BaseModel):
    detected_question: str | None = None


class FollowupRequest(BaseModel):
    student_question: str
    one_sentence_answer: str
    followup: str
    history: list[HistoryItem] = []


class StatusChatRequest(BaseModel):
    summary: str
    question: str
    history: list[HistoryItem] = []


@router.post("/question/answer")
async def get_fallback_answer(request: AnswerRequest | None = None):
    """
    学生提问兜底答案接口
    - 如果前端传入 detected_question，直接以该文本为上下文提示 LLM
    - 否则读取最近 2 分钟的课堂转录
    - 调用 LLM 提取学生问题并生成一句话兜底答案
    - 返回：student_question, one_sentence_answer, detail, confidence
    """
    try:
        detected_q = (request.detected_question or "").strip() if request else ""
        recent_transcript = transcript_service.get_recent_transcript(minutes=2)
        class_material = transcript_service.get_class_material()

        if not recent_transcript and not detected_q:
            return {
                "status": "warning",
                "student_question": "暂无课堂记录",
                "one_sentence_answer": "请先开启课堂监听",
                "detail": "",
                "confidence": "low",
            }

        result = await llm_service.generate_fallback_answer(
            transcript=recent_transcript,
            material=class_material,
            detected_question=detected_q or None,
        )

        return {"status": "success", **result}

    except Exception as e:
        raise HTTPException(status_code=500, detail=f"生成兜底答案失败: {str(e)}")


@router.post("/question/followup")
async def question_followup(request: FollowupRequest):
    """围绕兜底答案继续追问。"""
    try:
        recent_transcript = transcript_service.get_recent_transcript(minutes=10)
        class_material = transcript_service.get_class_material()
        result = await llm_service.answer_followup_question(
            student_question=request.student_question,
            fallback_answer=request.one_sentence_answer,
            transcript=recent_transcript,
            material=class_material,
            followup=request.followup,
            history=[item.model_dump() for item in request.history],
        )
        return {"status": "success", **result}
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"追问失败: {str(e)}")


@router.post("/status/summary")
async def class_status_summary():
    """
    课堂状态摘要接口
    - 帮助老师快速了解当前教学进展
    - 返回：summary
    """
    try:
        recent_transcript = transcript_service.get_recent_transcript(minutes=10)
        class_material = transcript_service.get_class_material()

        if not recent_transcript:
            return {
                "status": "warning",
                "summary": "暂无课堂记录，请先开始课堂监听。"
            }

        result = await llm_service.summarize_class_status(
            transcript=recent_transcript,
            material=class_material
        )

        return {"status": "success", **result}

    except Exception as e:
        raise HTTPException(status_code=500, detail=f"获取课堂状态失败: {str(e)}")


@router.post("/status/chat")
async def status_chat(request: StatusChatRequest):
    """围绕课堂状态继续追问。"""
    try:
        recent_transcript = transcript_service.get_recent_transcript(minutes=10)
        class_material = transcript_service.get_class_material()
        result = await llm_service.answer_status_question(
            summary=request.summary,
            transcript=recent_transcript,
            material=class_material,
            question=request.question,
            history=[item.model_dump() for item in request.history],
        )
        return {"status": "success", **result}
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"追问失败: {str(e)}")
