"""
监控服务路由（教师版）
======================
处理录音启停、学生提问检测、WebSocket 事件推送
"""

import os
import shutil
from fastapi import APIRouter, File, UploadFile, WebSocket, WebSocketDisconnect
from pydantic import BaseModel
from typing import Optional
from services.monitor_service import MonitorService
from services.summary_service import SummaryService
from services.transcript_service import TranscriptService
from services.ppt_service import parse_material
from config import MATERIALS_DIR

router = APIRouter()

monitor_service = MonitorService()
transcript_service = TranscriptService()
summary_service = SummaryService()


class StartMonitorRequest(BaseModel):
    course_name: str = ""
    material_filename: Optional[str] = None


@router.post("/start_monitor")
async def start_monitor(request: StartMonitorRequest):
    """
    开始课堂监听
    - 启动麦克风录音
    - 启动 ASR 语音转文字
    - 启动学生提问检测
    """
    material_name = request.material_filename or ""
    transcript_service.activate_cite_file(material_name or None)
    result = await monitor_service.start(
        course_name=request.course_name,
        material_name=material_name,
    )
    return result


@router.get("/materials")
async def get_materials():
    """获取可用参考资料列表"""
    return {
        "status": "success",
        "items": transcript_service.list_cite_files(),
    }


@router.post("/materials/upload")
async def upload_material(file: UploadFile = File(...)):
    """上传参考资料文件，自动解析为文本"""
    os.makedirs(MATERIALS_DIR, exist_ok=True)
    original_name = file.filename
    dest = os.path.join(MATERIALS_DIR, original_name)
    with open(dest, "wb") as f:
        shutil.copyfileobj(file.file, f)

    ext = os.path.splitext(original_name)[1].lower()
    if ext in (".pptx", ".ppt", ".pdf", ".docx", ".doc"):
        try:
            text_content = parse_material(dest, original_name)
            txt_name = os.path.splitext(original_name)[0] + ".txt"
            txt_dest = os.path.join(MATERIALS_DIR, txt_name)
            with open(txt_dest, "w", encoding="utf-8") as f:
                f.write(text_content)
            return {"status": "success", "filename": txt_name, "original": original_name}
        except Exception as exc:
            return {"status": "success", "filename": original_name, "warning": f"解析失败，保留原文件: {exc}"}

    return {"status": "success", "filename": original_name}


@router.post("/stop_monitor")
async def stop_monitor():
    """停止监听并自动生成课堂总结"""
    result = await monitor_service.stop()
    if result.get("status") != "stopped":
        return result

    try:
        summary_result = await summary_service.generate_summary(
            course_name=result.get("course_name") or "",
        )
        result["summary"] = {
            "filename": summary_result["filename"],
            "course_name": summary_result["course_name"],
        }
    except ValueError as exc:
        result["summary_error"] = str(exc)
    except Exception as exc:
        result["summary_error"] = f"自动总结失败: {exc}"

    return result


@router.post("/pause_monitor")
async def pause_monitor():
    return await monitor_service.pause()


@router.post("/resume_monitor")
async def resume_monitor():
    return await monitor_service.resume()


@router.get("/monitor_status")
async def monitor_status():
    return {
        "status": "success",
        "is_monitoring": monitor_service.is_monitoring,
        "is_paused": monitor_service.is_paused,
    }


@router.get("/check_mic")
async def check_mic():
    """检查麦克风是否可用"""
    try:
        import pyaudio
        p = pyaudio.PyAudio()
        info = p.get_default_input_device_info()
        device_name = info.get("name", "Unknown")
        sample_rate = int(info.get("defaultSampleRate", 0))
        channels = int(info.get("maxInputChannels", 0))
        p.terminate()
        return {
            "status": "ok",
            "device": device_name,
            "sample_rate": sample_rate,
            "channels": channels,
            "message": f"麦克风可用: {device_name}"
        }
    except Exception as e:
        return {
            "status": "error",
            "message": f"麦克风不可用: {str(e)}"
        }


@router.websocket("/ws/alerts")
async def websocket_alerts(websocket: WebSocket):
    """
    WebSocket 端点 - 实时推送学生提问检测事件
    前端连接此 WebSocket 后，当检测到学生提问时会收到 question_detected 消息
    """
    await websocket.accept()
    monitor_service.register_websocket(websocket)
    try:
        while True:
            data = await websocket.receive_text()
            if data == "ping":
                await websocket.send_text("pong")
    except WebSocketDisconnect:
        monitor_service.unregister_websocket(websocket)
