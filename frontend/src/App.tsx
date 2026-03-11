/**
 * ClassFox 课堂助教 - 主应用组件
 * =================================
 * 整合所有子组件，管理全局状态
 */

import { useCallback, useEffect, useState } from "react";
import TitleBar from "./components/TitleBar";
import ToolBar from "./components/ToolBar";
import QuestionCard from "./components/QuestionCard";
import FallbackPanel from "./components/FallbackPanel";
import ClassStatusPanel from "./components/ClassStatusPanel";
import StartMonitorPanel from "./components/StartMonitorPanel";
import SettingsPanel from "./components/SettingsPanel";
import TimelinePanel from "./components/TimelinePanel";
import ToastContainer, { type ToastMessage } from "./components/Toast";
import { useWebSocket } from "./hooks/useWebSocket";
import classFoxIcon from "../src-tauri/icons/icon.png";
import {
  startMonitor,
  stopMonitor,
  pauseMonitor,
  resumeMonitor,
  addTimelineNode,
  markTimelineExpanded,
  clearTimeline,
} from "./services/api";
import { applyUiStyleSettings, readUiStyleSettings } from "./services/preferences";

// Toast ID 计数器
let toastId = 0;

function SplashScreen() {
  return (
    <div className="splash-scene flex h-full w-full items-center justify-center bg-transparent">
      <div className="startup-card flex flex-col items-center bg-transparent px-6 py-5 text-center">
        <div className="startup-ring mb-4 flex h-24 w-24 items-center justify-center rounded-full border border-cyan-300/20 bg-white/6">
          <img src={classFoxIcon} alt="课狐 ClassFox" className="startup-logo h-14 w-14 object-contain" />
        </div>
        <p className="text-base font-semibold tracking-[0.18em] text-white/92">课狐启动中</p>
        <p className="mt-2 text-[11px] leading-6 text-cyan-50/70">ClassFox — 课堂助教</p>
      </div>
    </div>
  );
}

function MainApp() {
  // ---- 状态管理 ----
  const [isMonitoring, setIsMonitoring] = useState(false);
  const [isPaused, setIsPaused] = useState(false);
  const [isLoading, setIsLoading] = useState(false);
  const [showFallbackPanel, setShowFallbackPanel] = useState(false);
  const [showClassStatusPanel, setShowClassStatusPanel] = useState(false);
  const [showStartMonitorPanel, setShowStartMonitorPanel] = useState(false);
  const [showSettingsPanel, setShowSettingsPanel] = useState(false);
  const [showTimelinePanel, setShowTimelinePanel] = useState(false);
  const [materialRefreshToken, setMaterialRefreshToken] = useState(0);
  const [toasts, setToasts] = useState<ToastMessage[]>([]);
  const [activeCourseName, setActiveCourseName] = useState("");

  // WebSocket 连接
  const { lastQuestion, questionActive, lastTranscript, partialTranscript, connect, disconnect, dismissQuestion } =
    useWebSocket();

  useEffect(() => {
    applyUiStyleSettings(readUiStyleSettings());
  }, []);

  // ---- Toast 管理 ----
  const addToast = useCallback(
    (text: string, type: ToastMessage["type"] = "info") => {
      const id = ++toastId;
      setToasts((prev) => [...prev, { id, text, type }]);
    },
    []
  );

  const removeToast = useCallback((id: number) => {
    setToasts((prev) => prev.filter((t) => t.id !== id));
  }, []);

  // ---- 停止监听 ----
  const handleStopMonitor = useCallback(async () => {
    setIsLoading(true);
    addToast("正在生成课堂报告，请稍候...", "info");
    try {
      const res = await stopMonitor();
      disconnect();
      setIsMonitoring(false);
      setIsPaused(false);
      setActiveCourseName("");
      addToast(res.message, "info");
      if (res.summary?.filename) {
        addToast(`已自动生成总结: ${res.summary.filename}`, "success");
      } else if (res.summary_error) {
        addToast(res.summary_error, "error");
      }
      try {
        const { getCurrentWindow } = await import("@tauri-apps/api/window");
        const { LogicalSize } = await import("@tauri-apps/api/dpi");
        await getCurrentWindow().setSize(new LogicalSize(320, 80));
      } catch {
        /* 忽略窗口操作错误 */
      }
    } catch (err) {
      addToast(
        `操作失败: ${err instanceof Error ? err.message : "未知错误"}`,
        "error"
      );
    } finally {
      setIsLoading(false);
    }
  }, [disconnect, addToast]);

  const handleOpenStartMonitor = useCallback(() => {
    setShowStartMonitorPanel(true);
  }, []);

  const handlePauseResume = useCallback(async () => {
    setIsLoading(true);
    try {
      if (isPaused) {
        const res = await resumeMonitor();
        connect();
        setIsPaused(false);
        addToast(res.message, "success");
      } else {
        const res = await pauseMonitor();
        disconnect();
        setIsPaused(true);
        addToast(res.message, "info");
      }
    } catch (err) {
      addToast(
        `操作失败: ${err instanceof Error ? err.message : "未知错误"}`,
        "error"
      );
    } finally {
      setIsLoading(false);
    }
  }, [isPaused, connect, disconnect, addToast]);

  const handleStartMonitorConfirm = useCallback(
    async ({ courseName, materialFilename }: { courseName: string; materialFilename: string | null }) => {
      try {
        await startMonitor({
          course_name: courseName,
          material_filename: materialFilename,
        });
      } catch (err) {
        addToast(`启动失败: ${err instanceof Error ? err.message : "未知错误"}`, "error");
        return;
      }
      // 开始监听时清空上次时间轴
      clearTimeline().catch(() => {/* 静默失败 */});
      connect();
      setIsMonitoring(true);
      setIsPaused(false);
      setActiveCourseName(courseName);
      setShowStartMonitorPanel(false);
      addToast(courseName ? `开始监听 🎓 ${courseName}` : "开始监听 🎓", "success");
    },
    [connect, addToast]
  );

  // ---- 查看兜底答案 ----
  const handleViewAnswer = useCallback(() => {
    dismissQuestion();
    setShowFallbackPanel(true);
  }, [dismissQuestion]);

  // ---- 关闭兜底答案面板 ----
  const handleCloseFallback = useCallback(() => {
    setShowFallbackPanel(false);
  }, []);

  // ---- 查看课堂状态 ----
  const handleClassStatus = useCallback(() => {
    dismissQuestion();
    setShowClassStatusPanel(true);
  }, [dismissQuestion]);

  // ---- 关闭课堂状态面板 ----
  const handleCloseClassStatus = useCallback(() => {
    setShowClassStatusPanel(false);
  }, []);

  const handleOpenSettings = useCallback(() => {
    setShowSettingsPanel(true);
  }, []);

  const handleCloseSettings = useCallback(() => {
    setShowSettingsPanel(false);
  }, []);

  const handleTimeline = useCallback(() => {
    setShowTimelinePanel(true);
  }, []);

  const handleCloseTimeline = useCallback(() => {
    setShowTimelinePanel(false);
  }, []);

  return (
    <div className="app-shell relative h-full w-full overflow-hidden rounded-[var(--window-radius)] border border-[var(--theme-shell-border)] shadow-2xl backdrop-blur-xl">
      {/* 标题栏 */}
      <TitleBar isMonitoring={isMonitoring} isPaused={isPaused} courseName={activeCourseName} />

      {/* 工具栏（非面板模式时显示） */}
      {!showFallbackPanel && !showClassStatusPanel && !showStartMonitorPanel && !showSettingsPanel && !showTimelinePanel && (
        <ToolBar
          isMonitoring={isMonitoring}
          isPaused={isPaused}
          isLoading={isLoading}
          courseName={activeCourseName}
          lastTranscript={lastTranscript}
          partialTranscript={partialTranscript}
          onStartMonitor={handleOpenStartMonitor}
          onStopMonitor={handleStopMonitor}
          onPauseResume={handlePauseResume}
          onClassStatus={handleClassStatus}
          onTimeline={handleTimeline}
          onSettings={handleOpenSettings}
          onMaterialUploaded={() => setMaterialRefreshToken((prev) => prev + 1)}
        />
      )}

      <StartMonitorPanel
        visible={showStartMonitorPanel}
        onClose={() => setShowStartMonitorPanel(false)}
        onConfirm={handleStartMonitorConfirm}
        refreshToken={materialRefreshToken}
      />

      <SettingsPanel
        visible={showSettingsPanel}
        onClose={handleCloseSettings}
        onSaved={(message) => addToast(message, "success")}
      />

      {/* 兜底答案面板 */}
      <FallbackPanel
        visible={showFallbackPanel}
        onClose={handleCloseFallback}
        detectedQuestion={lastQuestion?.text}
        onAnswerLoaded={({ student_question, one_sentence_answer }) => {
          const timestamp = new Date().toLocaleTimeString("zh-CN", { hour: "2-digit", minute: "2-digit" });
          addTimelineNode({
            timestamp,
            text: student_question,
            student_question,
            one_sentence_answer,
          }).catch(() => {/* 静默失败 */});
        }}
        onDetailExpanded={() => {
          // markTimelineExpanded requires node_id; we don't have it here without tracking state.
          // The auto-bookmark via addTimelineNode repeat detection handles most cases.
        }}
      />

      {/* 课堂状态面板 */}
      <ClassStatusPanel visible={showClassStatusPanel} onClose={handleCloseClassStatus} />

      {/* 问题时间轴面板 */}
      <TimelinePanel visible={showTimelinePanel} onClose={handleCloseTimeline} />

      {/* 学生提问检测卡片 */}
      <QuestionCard
        active={questionActive && !showFallbackPanel}
        text={lastQuestion?.text ?? ""}
        onViewAnswer={handleViewAnswer}
        onDismiss={dismissQuestion}
      />

      {/* Toast 提示 */}
      <ToastContainer messages={toasts} onRemove={removeToast} />
    </div>
  );
}

export default function App() {
  const [windowLabel, setWindowLabel] = useState<string | null>(null);

  useEffect(() => {
    let disposed = false;

    (async () => {
      try {
        const { getCurrentWindow } = await import("@tauri-apps/api/window");
        if (!disposed) {
          setWindowLabel(getCurrentWindow().label);
        }
      } catch {
        if (!disposed) {
          setWindowLabel("main");
        }
      }
    })();

    return () => {
      disposed = true;
    };
  }, []);

  if (windowLabel === null) {
    return null;
  }

  if (windowLabel === "splash") {
    return <SplashScreen />;
  }
  return <MainApp />;
}
