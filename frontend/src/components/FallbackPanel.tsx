/**
 * 兜底答案面板组件（教师版）
 * ============================
 * 展示 LLM 生成的学生问题和一句话兜底答案，支持展开详情和追问
 */

import { useEffect, useMemo, useRef, useState } from "react";
import { getFallbackAnswer, questionFollowup } from "../services/api";

interface FallbackPanelProps {
  visible: boolean;
  onClose: () => void;
  detectedQuestion?: string;
  onAnswerLoaded?: (data: { student_question: string; one_sentence_answer: string }) => void;
  onDetailExpanded?: () => void;
}

interface FallbackData {
  student_question: string;
  one_sentence_answer: string;
  detail: string;
  confidence: string;
}

export default function FallbackPanel({ visible, onClose, detectedQuestion, onAnswerLoaded, onDetailExpanded }: FallbackPanelProps) {
  const [data, setData] = useState<FallbackData | null>(null);
  const [expanded, setExpanded] = useState(false);
  const [question, setQuestion] = useState("");
  const [messages, setMessages] = useState<Array<{ role: "user" | "assistant"; content: string }>>([]);
  const [loading, setLoading] = useState(false);
  const [asking, setAsking] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const expandedNotified = useRef(false);

  const canAsk = useMemo(() => Boolean(data && question.trim() && !asking), [data, question, asking]);

  // 面板打开时请求兜底答案
  useEffect(() => {
    if (!visible) return;

    setLoading(true);
    setError(null);
    setQuestion("");
    setMessages([]);
    setExpanded(false);
    expandedNotified.current = false;

    getFallbackAnswer(detectedQuestion)
      .then((res) => {
        const answerData = {
          student_question: res.student_question,
          one_sentence_answer: res.one_sentence_answer,
          detail: res.detail,
          confidence: res.confidence,
        };
        setData(answerData);
        onAnswerLoaded?.({ student_question: res.student_question, one_sentence_answer: res.one_sentence_answer });
      })
      .catch((err) => {
        setError(err.message || "请求失败");
      })
      .finally(() => {
        setLoading(false);
      });
  }, [visible]);

  // 面板打开时调整窗口尺寸
  useEffect(() => {
    if (!visible) return;

    (async () => {
      try {
        const { getCurrentWindow } = await import("@tauri-apps/api/window");
        const { LogicalSize } = await import("@tauri-apps/api/dpi");
        await getCurrentWindow().setSize(new LogicalSize(520, 480));
      } catch (e) {
        console.error("窗口尺寸调整失败:", e);
      }
    })();
  }, [visible]);

  if (!visible) return null;

  const handleAsk = async () => {
    if (!data || !question.trim() || asking) return;

    const followup = question.trim();
    const nextHistory = [...messages, { role: "user" as const, content: followup }];
    setMessages(nextHistory);
    setQuestion("");
    setAsking(true);
    setError(null);

    try {
      const res = await questionFollowup({
        student_question: data.student_question,
        one_sentence_answer: data.one_sentence_answer,
        followup,
        history: messages,
      });
      setMessages((prev) => [...prev, { role: "assistant", content: res.answer }]);
    } catch (err) {
      setError(err instanceof Error ? err.message : "追问失败");
    } finally {
      setAsking(false);
    }
  };

  return (
    <div className="relative flex h-full min-h-0 flex-col overflow-hidden p-3 animate-in fade-in duration-300">
      <div className="min-h-0 flex-1 overflow-y-auto pb-24 pr-1">
        {/* 加载中 */}
        {loading && (
          <div className="flex items-center justify-center py-8 text-white/60">
            <div className="w-5 h-5 border-2 border-white/30 border-t-white rounded-full animate-spin mr-2" />
            <span className="text-sm">正在生成兜底答案...</span>
          </div>
        )}

        {/* 错误提示 */}
        {error && (
          <div className="mb-2 p-3 rounded-xl bg-red-500/20 border border-red-500/30 text-red-300 text-xs">
            ⚠️ {error}
          </div>
        )}

        {/* 兜底答案 */}
        {data && !loading && (
          <div className="flex flex-col gap-2">
            {/* 学生问题 */}
            <div className="shrink-0 p-3 rounded-xl bg-indigo-500/10 border border-indigo-500/20">
              <div className="flex items-center gap-1.5 mb-1.5">
                <span className="text-sm">💬</span>
                <span className="text-xs font-semibold text-indigo-300">学生问题</span>
              </div>
              <p className="text-xs text-white/90 leading-relaxed">{data.student_question}</p>
            </div>

            {/* 一句话兜底答案 */}
            <div className="shrink-0 p-3 rounded-xl bg-green-500/10 border border-green-500/20">
              <div className="flex items-center gap-1.5 mb-1.5">
                <span className="text-sm">💡</span>
                <span className="text-xs font-semibold text-green-300">一句话兜底</span>
                {data.confidence === "low" && (
                  <span className="ml-auto text-[10px] text-amber-400/70 border border-amber-400/30 px-1.5 py-0.5 rounded-full">
                    低置信
                  </span>
                )}
              </div>
              <p className="text-sm text-white font-medium leading-relaxed">
                {data.one_sentence_answer}
              </p>
            </div>

            {/* 可展开的详细说明 */}
            {data.detail && (
              <div className="shrink-0 rounded-xl bg-white/5 border border-white/10">
                <button
                  onClick={() => {
                    const next = !expanded;
                    setExpanded(next);
                    if (next && !expandedNotified.current) {
                      expandedNotified.current = true;
                      onDetailExpanded?.();
                    }
                  }}
                  className="w-full flex items-center gap-1.5 px-3 py-2 text-xs text-white/60 hover:text-white/80 transition-colors"
                >
                  <span>{expanded ? "▼" : "▶"}</span>
                  <span>详细说明</span>
                </button>
                {expanded && (
                  <div className="px-3 pb-3">
                    <p className="text-xs text-white/75 leading-relaxed">{data.detail}</p>
                  </div>
                )}
              </div>
            )}

            {/* 追问区 */}
            <div className="rounded-2xl border border-white/10 bg-white/5 p-3 flex flex-col">
              <div className="mb-2 flex items-center justify-between">
                <span className="text-xs font-semibold text-white/80">继续追问 AI</span>
                <span className="text-[11px] text-white/40">会结合当前问题上下文回答</span>
              </div>

              <div className="max-h-40 flex flex-col gap-2 overflow-y-auto pr-1">
                {messages.length === 0 ? (
                  <div className="rounded-xl border border-dashed border-white/10 bg-black/10 px-3 py-3 text-xs leading-6 text-white/45">
                    可以追问更详细的解释、相关概念、或者如何用更简单的语言说明。
                  </div>
                ) : (
                  messages.map((message, index) => (
                    <div
                      key={`${message.role}-${index}`}
                      className={`rounded-2xl px-3 py-2 text-xs leading-6 ${
                        message.role === "user"
                          ? "self-end bg-cyan-500/16 text-cyan-50"
                          : "self-start border border-white/10 bg-white/7 text-white/88"
                      }`}
                    >
                      {message.content}
                    </div>
                  ))
                )}
                {asking && (
                  <div className="self-start rounded-2xl border border-white/10 bg-white/7 px-3 py-2 text-xs text-white/55">
                    正在思考中...
                  </div>
                )}
              </div>

              <div className="mt-2 flex items-stretch gap-2">
                <textarea
                  value={question}
                  onChange={(e) => setQuestion(e.target.value)}
                  placeholder="比如：能用更简单的方式解释吗？"
                  className="h-12 flex-1 resize-none rounded-2xl border border-white/10 bg-black/15 px-3 py-2 text-xs text-white outline-none transition focus:border-cyan-400/50"
                />
                <button
                  onClick={handleAsk}
                  disabled={!canAsk}
                  className="h-12 rounded-2xl border border-cyan-400/20 bg-cyan-500/16 px-4 text-xs font-medium text-cyan-100 transition hover:bg-cyan-500/24 disabled:opacity-50"
                >
                  追问
                </button>
              </div>
            </div>
          </div>
        )}
      </div>

      <div className="absolute bottom-12 left-3 right-3 flex justify-center border-t border-white/10 bg-[rgba(3,10,20,0.92)] pt-3">
        <button
          onClick={onClose}
          className="px-4 py-1.5 text-xs rounded-lg
                     bg-white/10 text-white/60
                     hover:bg-white/20 hover:text-white
                     transition-all duration-150"
        >
          收起面板
        </button>
      </div>
    </div>
  );
}
