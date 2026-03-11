/**
 * API 服务模块（教师版）
 * ======================
 * 封装所有与 FastAPI 后端的 HTTP 通信
 */

const API_BASE = "http://127.0.0.1:8765/api";

export interface StartMonitorPayload {
  course_name: string;
  material_filename?: string | null;
}

export interface StopMonitorResponse {
  status: string;
  message: string;
  summary?: {
    filename: string;
    course_name: string;
  };
  summary_error?: string;
}

/**
 * 开始课堂监听
 */
export async function startMonitor(
  payload: StartMonitorPayload
): Promise<{ status: string; message: string }> {
  const res = await fetch(`${API_BASE}/start_monitor`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
  if (!res.ok) throw new Error("启动监听失败");
  return res.json();
}

/**
 * 停止监听
 */
export async function stopMonitor(): Promise<StopMonitorResponse> {
  const res = await fetch(`${API_BASE}/stop_monitor`, { method: "POST" });
  if (!res.ok) throw new Error("停止监听失败");
  return res.json();
}

export async function pauseMonitor(): Promise<{ status: string; message: string }> {
  const res = await fetch(`${API_BASE}/pause_monitor`, { method: "POST" });
  if (!res.ok) throw new Error("暂停监听失败");
  return res.json();
}

export async function resumeMonitor(): Promise<{ status: string; message: string }> {
  const res = await fetch(`${API_BASE}/resume_monitor`, { method: "POST" });
  if (!res.ok) throw new Error("继续监听失败");
  return res.json();
}

/**
 * 获取学生提问的兜底答案
 */
export async function getFallbackAnswer(detectedQuestion?: string): Promise<{
  status: string;
  student_question: string;
  one_sentence_answer: string;
  detail: string;
  confidence: string;
}> {
  const res = await fetch(`${API_BASE}/question/answer`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ detected_question: detectedQuestion ?? null }),
  });
  if (!res.ok) throw new Error("获取兜底答案失败");
  return res.json();
}

export async function questionFollowup(payload: {
  student_question: string;
  one_sentence_answer: string;
  followup: string;
  history: Array<{ role: string; content: string }>;
}): Promise<{
  status: string;
  answer: string;
}> {
  const res = await fetch(`${API_BASE}/question/followup`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
  if (!res.ok) throw new Error("追问失败");
  return res.json();
}

/**
 * 获取课堂状态摘要
 */
export async function getClassStatus(): Promise<{
  status: string;
  summary: string;
}> {
  const res = await fetch(`${API_BASE}/status/summary`, { method: "POST" });
  if (!res.ok) throw new Error("获取课堂状态失败");
  return res.json();
}

export async function statusChat(payload: {
  summary: string;
  question: string;
  history: Array<{ role: string; content: string }>;
}): Promise<{
  status: string;
  answer: string;
}> {
  const res = await fetch(`${API_BASE}/status/chat`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
  if (!res.ok) throw new Error("课堂状态追问失败");
  return res.json();
}

/**
 * 生成课后总结
 */
export async function generateSummary(): Promise<{
  status: string;
  filename: string;
  summary: string;
}> {
  const res = await fetch(`${API_BASE}/generate_summary`, { method: "POST" });
  if (!res.ok) throw new Error("生成总结失败");
  return res.json();
}

/**
 * 获取参考资料列表
 */
export async function getMaterials(): Promise<{
  status: string;
  items: Array<{ filename: string; updated_at: string; size: number }>;
}> {
  const res = await fetch(`${API_BASE}/materials`);
  if (!res.ok) throw new Error("获取资料列表失败");
  return res.json();
}

/**
 * 时间轴相关 API
 */
export async function addTimelineNode(payload: {
  timestamp: string;
  text: string;
  student_question: string;
  one_sentence_answer: string;
}): Promise<{ status: string; node_id?: string; repeat_count?: number }> {
  const res = await fetch(`${API_BASE}/timeline/add`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
  if (!res.ok) throw new Error("添加时间轴节点失败");
  return res.json();
}

export async function markTimelineExpanded(node_id: string): Promise<{ status: string }> {
  const res = await fetch(`${API_BASE}/timeline/expanded`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ node_id }),
  });
  if (!res.ok) throw new Error("标记展开失败");
  return res.json();
}

export async function getTimeline(bookmarkedOnly = false): Promise<{
  status: string;
  total: number;
  nodes: Array<{
    node_id: string;
    timestamp: string;
    student_question: string;
    one_sentence_answer: string;
    bookmarked: boolean;
    expanded: boolean;
    repeat_count: number;
  }>;
}> {
  const url = bookmarkedOnly ? `${API_BASE}/timeline?bookmarked_only=true` : `${API_BASE}/timeline`;
  const res = await fetch(url);
  if (!res.ok) throw new Error("获取时间轴失败");
  return res.json();
}

export async function getTimelineSummary(): Promise<{
  status: string;
  total_questions: number;
  bookmarked_count: number;
  repeated_questions: number;
  trajectory: string;
  nodes: Array<{ node_id: string; timestamp: string; student_question: string; one_sentence_answer: string; repeat_count: number }>;
}> {
  const res = await fetch(`${API_BASE}/timeline/summary`);
  if (!res.ok) throw new Error("获取时间轴摘要失败");
  return res.json();
}

export async function clearTimeline(): Promise<{ status: string }> {
  const res = await fetch(`${API_BASE}/timeline/clear`, { method: "POST" });
  if (!res.ok) throw new Error("清空时间轴失败");
  return res.json();
}

export async function getSettings(): Promise<{
  status: string;
  content: string;
  path: string;
}> {
  const res = await fetch(`${API_BASE}/settings`);
  if (!res.ok) throw new Error("读取设置失败");
  return res.json();
}

export async function saveSettings(content: string): Promise<{
  status: string;
  message: string;
}> {
  const res = await fetch(`${API_BASE}/settings`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ content }),
  });
  if (!res.ok) {
    const err = await res.json();
    throw new Error(err.detail || "保存设置失败");
  }
  return res.json();
}

export async function validateSeedAsr(payload: {
  app_key: string;
  access_key: string;
  resource_id: string;
  ws_url: string;
}): Promise<{ status: string; message: string }> {
  const res = await fetch(`${API_BASE}/settings/validate_seed_asr`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
  if (!res.ok) {
    const err = await res.json();
    throw new Error(err.detail || "验证失败");
  }
  return res.json();
}

export async function restartBackend(): Promise<{ status: string; message: string }> {
  const res = await fetch(`${API_BASE}/settings/restart_backend`, { method: "POST" });
  if (!res.ok) {
    const err = await res.json();
    throw new Error(err.detail || "重启失败");
  }
  return res.json();
}
