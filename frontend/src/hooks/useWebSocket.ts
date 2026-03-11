/**
 * WebSocket 连接 Hook（教师版）
 * ==============================
 * 管理与后端的 WebSocket 连接，接收实时学生提问检测事件
 */

import { useState, useEffect, useRef, useCallback } from "react";

/** 学生提问检测事件 */
export interface QuestionEvent {
  type: "question_detected";
  text: string;
  timestamp: string;
  confidence: "high" | "low";
}

/** 实时转录更新事件 */
export interface TranscriptUpdateEvent {
  type: "transcript_update";
  text: string;
  timestamp: string;
  is_final?: boolean;
}

const WS_URL = "ws://127.0.0.1:8765/api/ws/alerts";

export function useWebSocket() {
  const [isConnected, setIsConnected] = useState(false);
  const [lastQuestion, setLastQuestion] = useState<QuestionEvent | null>(null);
  const [questionActive, setQuestionActive] = useState(false);
  const [lastTranscript, setLastTranscript] = useState<string>("");
  const [partialTranscript, setPartialTranscript] = useState<string>("");
  const wsRef = useRef<WebSocket | null>(null);
  const heartbeatRef = useRef<ReturnType<typeof setInterval> | null>(null);
  const shouldReconnectRef = useRef(false);

  /** 建立 WebSocket 连接 */
  const connect = useCallback(() => {
    if (wsRef.current?.readyState === WebSocket.OPEN) return;
    shouldReconnectRef.current = true;

    const ws = new WebSocket(WS_URL);

    ws.onopen = () => {
      setIsConnected(true);
      console.log("[WS] 已连接到课堂监听服务");

      // 心跳保活，每 30 秒发一次 ping
      heartbeatRef.current = setInterval(() => {
        if (ws.readyState === WebSocket.OPEN) {
          ws.send("ping");
        }
      }, 30000);
    };

    ws.onmessage = (event) => {
      try {
        const data = JSON.parse(event.data) as QuestionEvent | TranscriptUpdateEvent;
        if (data.type === "question_detected") {
          console.log("[WS] 检测到学生提问:", data);
          setLastQuestion(data);
          setQuestionActive(true);
        } else if (data.type === "transcript_update") {
          if (data.is_final) {
            setLastTranscript(data.text);
            setPartialTranscript("");
          } else {
            setPartialTranscript(data.text);
          }
        }
      } catch {
        // pong 或其他非 JSON 消息忽略
      }
    };

    ws.onclose = () => {
      setIsConnected(false);
      if (heartbeatRef.current) clearInterval(heartbeatRef.current);
      if (shouldReconnectRef.current) {
        console.log("[WS] 连接断开，5 秒后重连...");
        setTimeout(connect, 5000);
      }
    };

    ws.onerror = (err) => {
      console.error("[WS] 连接错误:", err);
      ws.close();
    };

    wsRef.current = ws;
  }, []);

  /** 断开连接 */
  const disconnect = useCallback(() => {
    shouldReconnectRef.current = false;
    if (heartbeatRef.current) clearInterval(heartbeatRef.current);
    wsRef.current?.close();
    wsRef.current = null;
    setIsConnected(false);
    setLastTranscript("");
    setPartialTranscript("");
  }, []);

  /** 关闭提问卡片 */
  const dismissQuestion = useCallback(() => {
    setQuestionActive(false);
  }, []);

  useEffect(() => {
    return () => {
      disconnect();
    };
  }, [disconnect]);

  return {
    isConnected,
    lastQuestion,
    questionActive,
    lastTranscript,
    partialTranscript,
    connect,
    disconnect,
    dismissQuestion,
  };
}
