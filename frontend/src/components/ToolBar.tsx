/**
 * 工具栏组件（教师版）
 * ====================
 * 包含「开始监听」「课堂状态」「上传资料」等核心操作
 */

import { useLayoutEffect, useRef, useState } from "react";

interface ToolBarProps {
  /** 是否正在监控 */
  isMonitoring: boolean;
  /** 是否暂停中 */
  isPaused: boolean;
  /** 是否正在加载中 */
  isLoading: boolean;
  /** 当前课程名 */
  courseName: string;
  /** 最新实时转录文本 */
  lastTranscript: string;
  /** 当前正在识别中的 partial 文本 */
  partialTranscript?: string;
  /** 点击开始监听 */
  onStartMonitor: () => void;
  /** 点击停止监听 */
  onStopMonitor: () => void;
  /** 点击暂停/继续 */
  onPauseResume: () => void;
  /** 点击「课堂状态」 */
  onClassStatus: () => void;
  /** 点击「问题时间轴」 */
  onTimeline: () => void;
  /** 点击设置 */
  onSettings: () => void;
  /** 上传参考资料后回调 */
  onMaterialUploaded: () => void;
}

export default function ToolBar({
  isMonitoring,
  isPaused,
  isLoading,
  lastTranscript,
  partialTranscript = "",
  onStartMonitor,
  onStopMonitor,
  onPauseResume,
  onClassStatus,
  onTimeline,
  onSettings,
  onMaterialUploaded,
}: ToolBarProps) {
  const fileInputRef = useRef<HTMLInputElement>(null);
  const [showMore, setShowMore] = useState(false);
  const [uploading, setUploading] = useState(false);

  useLayoutEffect(() => {
    (async () => {
      try {
        const { getCurrentWindow } = await import("@tauri-apps/api/window");
        const { LogicalSize } = await import("@tauri-apps/api/dpi");
        const win = getCurrentWindow();

        const width = 320;
        let height: number;
        if (showMore) {
          height = isMonitoring ? 320 : 290;
        } else {
          height = isMonitoring ? 160 : 80;
        }

        await win.setSize(new LogicalSize(width, height));
      } catch {
        /* 忽略窗口操作错误 */
      }
    })();
  }, [isMonitoring, showMore]);

  const handleUploadClick = () => {
    fileInputRef.current?.click();
  };

  const handleFileChange = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file) return;
    e.target.value = "";

    setUploading(true);
    try {
      const formData = new FormData();
      formData.append("file", file);
      const res = await fetch("http://127.0.0.1:8765/api/materials/upload", {
        method: "POST",
        body: formData,
      });
      if (!res.ok) throw new Error("上传失败");
      onMaterialUploaded();
    } catch {
      // 上传失败静默处理
    } finally {
      setUploading(false);
    }
  };

  return (
    <div className="relative flex flex-col gap-1 px-2 pb-2">
      <input
        ref={fileInputRef}
        type="file"
        accept=".pptx,.ppt,.pdf,.docx,.doc,.txt,.md"
        className="hidden"
        onChange={handleFileChange}
        aria-label="上传参考资料文件"
      />

      {!isMonitoring ? (
        <>
          <div className="grid grid-cols-5 gap-1.5 pt-0.5">
            <button
              onClick={onStartMonitor}
              disabled={isLoading}
              className="theme-primary-button col-span-4 flex h-8 items-center justify-center rounded-[calc(var(--window-radius)+4px)] text-[13px] font-bold tracking-wide transition hover:brightness-110 disabled:opacity-50"
              title="开始录音与监控"
            >
              🎓 开始监听
            </button>

            <button
              onClick={() => setShowMore((prev) => !prev)}
              className="theme-secondary-button col-span-1 flex h-8 items-center justify-center rounded-[calc(var(--window-radius)+2px)] text-[12px] font-medium transition hover:brightness-110"
            >
              {showMore ? "收起" : "更多"}
            </button>
          </div>

          {!showMore && <div className="theme-muted-text mt-0.5 text-center text-[10px] opacity-60">点击开始监听课堂，实时检测学生提问</div>}
        </>
      ) : (
        <>
          <div className="grid grid-cols-5 gap-1.5 pt-0.5">
            <button
              onClick={onPauseResume}
              disabled={isLoading}
              className={`col-span-2 flex h-7 items-center justify-center rounded-[calc(var(--window-radius)+3px)] text-[11px] font-medium transition disabled:opacity-50 ${
                isPaused ? "theme-primary-button" : "theme-secondary-button"
              }`}
            >
              {isPaused ? "▶ 继续" : "⏸ 暂停"}
            </button>

            <button
              onClick={onStopMonitor}
              disabled={isLoading}
              className="col-span-2 flex h-7 items-center justify-center rounded-[calc(var(--window-radius)+3px)] border border-red-400/25 bg-red-500/16 text-[11px] font-medium text-red-100 transition hover:bg-red-500/26 disabled:opacity-60"
            >
              {isLoading ? "正在生成报告..." : "⏹ 结束"}
            </button>

            <button
              onClick={() => setShowMore((prev) => !prev)}
              className="col-span-1 theme-secondary-button flex h-7 items-center justify-center rounded-[calc(var(--window-radius)+2px)] text-[11px] transition hover:brightness-110"
            >
              {showMore ? "收起" : "⚙️"}
            </button>
          </div>

          {/* 实时语音转录区域 */}
          <div className="mt-1 rounded-[calc(var(--window-radius)+2px)] border border-white/8 bg-black/20 px-2.5 py-2 min-h-[68px]">
            <div className="mb-1 flex items-center gap-1">
              <span className={`h-1.5 w-1.5 rounded-full ${isPaused ? "bg-white/30" : "bg-green-400 animate-pulse"}`} />
              <span className="text-[9px] text-white/40 tracking-wide">实时转录</span>
            </div>
            {(lastTranscript || partialTranscript) ? (
              <p className="text-[11px] leading-relaxed text-white/80 line-clamp-3">
                {lastTranscript}
                {partialTranscript && (
                  <span className="text-white/45">{lastTranscript ? " " : ""}{partialTranscript}</span>
                )}
              </p>
            ) : (
              <p className="text-[10px] text-white/25 italic">
                {isPaused ? "已暂停" : "等待语音输入..."}
              </p>
            )}
          </div>
        </>
      )}

      {showMore && (
        <div className="theme-panel grid gap-2 rounded-[calc(var(--window-radius)+8px)] p-2 backdrop-blur-md">
          <button
            onClick={handleUploadClick}
            disabled={isLoading || uploading}
            className="theme-feature-button rounded-[calc(var(--window-radius)+4px)] px-3 py-3 text-left text-sm font-medium transition hover:brightness-110 disabled:opacity-50"
            title="上传课程参考资料"
          >
            📄 {uploading ? "上传中..." : "上传参考资料"}
          </button>

          {isMonitoring && (
            <button
              onClick={onClassStatus}
              disabled={isLoading}
              className="theme-feature-button rounded-[calc(var(--window-radius)+4px)] px-3 py-3 text-left text-sm font-medium transition hover:brightness-110 disabled:opacity-50"
            >
              📊 当前课堂状态
            </button>
          )}

          <button
            onClick={onTimeline}
            disabled={isLoading}
            className="theme-feature-button rounded-[calc(var(--window-radius)+4px)] px-3 py-3 text-left text-sm font-medium transition hover:brightness-110 disabled:opacity-50"
          >
            🕐 问题时间轴
          </button>

          <button
            onClick={onSettings}
            disabled={isLoading}
            className="theme-secondary-button rounded-[calc(var(--window-radius)+4px)] px-3 py-3 text-left text-sm font-medium transition hover:brightness-110 disabled:opacity-50"
          >
            ⚙️ 设置
          </button>
        </div>
      )}
    </div>
  );
}
