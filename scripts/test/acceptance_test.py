#!/usr/bin/env python3
"""
ClassFox 验收测试脚本 (macOS)
=================================
模拟课堂场景，验证主链路功能。
用法: python3 scripts/test/acceptance_test.py
前提: 后端已启动 (bash scripts/start_backend.sh)
"""

import json
import time
import requests

BASE = "http://127.0.0.1:8765/api"
PASS = "\033[32m✓\033[0m"
FAIL = "\033[31m✗\033[0m"

passed = 0
failed = 0


def ok(msg: str):
    global passed
    passed += 1
    print(f"  {PASS} {msg}")


def fail(msg: str, detail: str = ""):
    global failed
    failed += 1
    print(f"  {FAIL} {msg}" + (f": {detail}" if detail else ""))


def check(cond: bool, label: str, detail: str = ""):
    if cond:
        ok(label)
    else:
        fail(label, detail)


def section(title: str):
    print(f"\n【{title}】")


# ------------------------------------------------------------------
section("健康检查")
try:
    r = requests.get(f"{BASE}/health", timeout=5)
    check(r.status_code == 200, "后端在线")
except Exception as e:
    fail("后端在线", str(e))
    print("\n后端未启动，请先运行: bash scripts/start_backend.sh\n")
    exit(1)

# ------------------------------------------------------------------
section("时间轴清空")
r = requests.post(f"{BASE}/timeline/clear", timeout=5)
check(r.ok, "清空时间轴")

# ------------------------------------------------------------------
section("场景1: 模拟学生提问 → 时间轴记录")
node1 = {
    "timestamp": "09:00",
    "text": "老师，什么是递归？",
    "student_question": "什么是递归？",
    "one_sentence_answer": "函数调用自身来解决更小的同类问题。",
}
r = requests.post(f"{BASE}/timeline/add", json=node1, timeout=5)
data = r.json() if r.ok else {}
check(r.ok, "添加提问节点")
check(data.get("repeat_count", 0) == 1, "首次提问 repeat_count=1")
node_id_1 = data.get("node_id", "")
check(bool(node_id_1), "返回 node_id")

# ------------------------------------------------------------------
section("场景2: 模拟连续追问 → 自动书签")
node2 = {
    "timestamp": "09:05",
    "text": "老师，递归不就是无限循环吗？",
    "student_question": "递归是不是无限循环？",
    "one_sentence_answer": "不是，递归有终止条件（base case）防止无限调用。",
}
r = requests.post(f"{BASE}/timeline/add", json=node2, timeout=5)
data2 = r.json() if r.ok else {}
check(r.ok, "添加追问节点")

node3 = {
    "timestamp": "09:08",
    "text": "老师，还是不懂递归，能举例吗？",
    "student_question": "递归能举个例子吗？",
    "one_sentence_answer": "斐波那契数列：f(n)=f(n-1)+f(n-2)，f(0)=0, f(1)=1。",
}
r = requests.post(f"{BASE}/timeline/add", json=node3, timeout=5)
data3 = r.json() if r.ok else {}
check(r.ok, "添加第三次提问")

# 查看时间轴
r = requests.get(f"{BASE}/timeline", timeout=5)
tl = r.json() if r.ok else {"nodes": []}
check(r.ok, "获取时间轴")
check(tl.get("total", 0) >= 1, f"时间轴有节点 (total={tl.get('total', 0)})")

# ------------------------------------------------------------------
section("场景3: 展开标记")
if node_id_1:
    r = requests.post(f"{BASE}/timeline/expanded", json={"node_id": node_id_1}, timeout=5)
    check(r.ok, "标记节点已展开")

    # 验证书签状态
    r = requests.get(f"{BASE}/timeline", timeout=5)
    tl = r.json() if r.ok else {"nodes": []}
    node_found = next((n for n in tl.get("nodes", []) if n["node_id"] == node_id_1), None)
    check(node_found is not None, "展开后节点仍在时间轴")
    if node_found:
        check(node_found.get("expanded"), "节点 expanded=True")
        check(node_found.get("bookmarked"), "展开后自动书签")

# ------------------------------------------------------------------
section("场景4: 书签筛选")
r = requests.get(f"{BASE}/timeline?bookmarked_only=true", timeout=5)
bl = r.json() if r.ok else {"nodes": []}
check(r.ok, "书签筛选请求成功")
all_bookmarked = all(n.get("bookmarked") for n in bl.get("nodes", []))
check(all_bookmarked or len(bl.get("nodes", [])) == 0, "书签列表节点均已书签")

# ------------------------------------------------------------------
section("场景5: 时间轴摘要")
r = requests.get(f"{BASE}/timeline/summary", timeout=5)
summary = r.json() if r.ok else {}
check(r.ok, "获取时间轴摘要")
check("total_questions" in summary, "摘要包含 total_questions")
check("trajectory" in summary, "摘要包含 trajectory")

# ------------------------------------------------------------------
section("场景6: 参考资料列表")
r = requests.get(f"{BASE}/materials", timeout=5)
check(r.ok, "获取资料列表")

# ------------------------------------------------------------------
section("场景7: 监控启动与停止（API 层）")
# 仅测试 API 响应，不实际启动麦克风
r = requests.get(f"{BASE}/monitor_status", timeout=5)
check(r.ok, "获取监控状态")
status = r.json() if r.ok else {}
check("is_monitoring" in status, "状态包含 is_monitoring")
check("is_paused" in status, "状态包含 is_paused")

# ------------------------------------------------------------------
print("\n" + "=" * 40)
total = passed + failed
print(f"结果: {passed}/{total} 通过", end="")
if failed > 0:
    print(f"，{failed} 失败")
else:
    print("  ✓ 全部通过")
print()
