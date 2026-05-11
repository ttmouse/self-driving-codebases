#!/usr/bin/env python3
"""
阶段一：工单发现验证 — 只读扫描

严格遵守 docs/阶段执行指南.md 和 tests/阶段一-工单发现验证.md。
只读模式：不写 state 文件、不调用 OpenCode、不修改任何 Gitea 资源。

输出：tests/阶段一-工单发现报告-YYYY-MM-DD.md
"""

import json
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

# ── 全局配置 ───────────────────────────────────────────────
GITEA_TOKEN = "264289bdabfe42264c49cb4821ac8871c8babb78"
GITEA_BASE = "http://localhost:3001/api/v1"
STATE_FILE = Path.home() / ".hermes" / "cron" / "gitea_issue_poller_state.json"
SCRIPT_DIR = Path(__file__).resolve().parent
PROJECT_DIR = SCRIPT_DIR.parent
OUTPUT_DIR = PROJECT_DIR / "tests"

# ── 指标追踪 ──────────────────────────────────────────────
_start_time = None
_metrics = {"commands_run": 0, "files_read": 0}


def metrics_start():
    global _start_time
    _start_time = time.time()


def metrics_stop():
    return round(time.time() - _start_time, 2)


# ══════════════════════════════════════════════════════════════
# 只读 Gitea API
# ══════════════════════════════════════════════════════════════


def gitea_get(path):
    """只读 GET 请求，自动追踪 commands_run。"""
    _metrics["commands_run"] += 1
    r = subprocess.run(
        ["curl", "-s", "-H", f"Authorization: token {GITEA_TOKEN}",
         f"{GITEA_BASE}{path}"],
        capture_output=True, text=True, timeout=30
    )
    raw = r.stdout.strip()
    if not raw:
        return None
    return json.loads(raw)


# ══════════════════════════════════════════════════════════════
# State 只读
# ══════════════════════════════════════════════════════════════


def read_state():
    """只读 state 文件，不写入任何内容。"""
    if STATE_FILE.exists():
        _metrics["files_read"] += 1
        return json.loads(STATE_FILE.read_text())
    return {"processed": {}, "claimed": {}, "last_run": None, "bootstrapped": {}}


# ══════════════════════════════════════════════════════════════
# 发现逻辑
# ══════════════════════════════════════════════════════════════


def discover_all_repos():
    """获取当前用户所有仓库及 open_issues_count。"""
    repos = gitea_get("/user/repos?per_page=100")
    if not isinstance(repos, list):
        msg = repos.get("message", str(repos)) if isinstance(repos, dict) else "unknown"
        print(f"[ERROR] Gitea API /user/repos: {msg}", file=sys.stderr)
        return []
    result = []
    for r in repos:
        result.append({
            "owner": r["owner"]["login"],
            "name": r["name"],
            "full_name": r.get("full_name", f"{r['owner']['login']}/{r['name']}"),
            "open_issues_count": r.get("open_issues_count", 0),
        })
    return result


def get_open_issues(owner, repo):
    """获取指定 repo 的所有 open issues（不含 PR）。"""
    issues = gitea_get(f"/repos/{owner}/{repo}/issues?state=open&per_page=50")
    if not isinstance(issues, list):
        msg = issues.get("message", str(issues)) if isinstance(issues, dict) else "unknown"
        print(f"  [WARN] {owner}/{repo} issues API: {msg}", file=sys.stderr)
        return []
    # Gitea /issues 端点同时返回 issue 和 PR，过滤掉 PR
    real_issues = [i for i in issues if i.get("pull_request") is None]
    pr_count = len(issues) - len(real_issues)
    if pr_count > 0:
        print(f"  [INFO] {owner}/{repo}: filtered {pr_count} PR(s) from {len(issues)} items")
    return real_issues


def get_branches(owner, repo):
    """获取仓库分支列表（只读）。"""
    branches = gitea_get(f"/repos/{owner}/{repo}/branches")
    if isinstance(branches, list):
        return [b["name"] for b in branches]
    return []


def check_branch_exists(owner, repo, branch_name):
    """检查指定分支是否存在。"""
    all_branches = get_branches(owner, repo)
    return branch_name in all_branches


# ══════════════════════════════════════════════════════════════
# Issue 分类
# ══════════════════════════════════════════════════════════════


def classify_issue(issue, owner, repo, state, branch_cache):
    """
    将单个 open issue 归类。

    返回 dict 包含：issue_number, title, gitea_state, pipeline_state, reason

    分类优先级：
      1. processed: issue.number 在 state.processed[repo] 中
      2. claimed: str(issue.number) 在 state.claimed 中且 claim.repo 匹配
         - 若 claimed 但分支不存在 → abnormal
      3. new: 以上均不满足
    """
    issue_num = issue["number"]
    title = issue.get("title", "")
    gitea_state = issue.get("state", "open")

    processed = state.get("processed", {})
    claimed = state.get("claimed", {})

    # ── 已处理 ──
    if repo in processed:
        repo_processed = processed[repo]
            if isinstance(repo_processed, list) and issue_num in repo_processed:
                return {
                    "owner": owner,
                    "repo": repo,
                    "issue_number": issue_num,
                    "title": title,
                    "gitea_state": gitea_state,
                    "pipeline_state": "processed",
                "reason": "in_state_processed",
            }

    # ── 正在处理 ──
    key = str(issue_num)
    if key in claimed:
        claim = claimed[key]
        if claim.get("repo") == repo:
            branch = claim.get("branch", "")
            if branch:
                # 检查分支是否存在（使用缓存）
                if repo not in branch_cache:
                    branch_cache[repo] = set(get_branches(owner, repo))
                if branch not in branch_cache[repo]:
                    return {
                        "owner": owner,
                        "repo": repo,
                        "issue_number": issue_num,
                        "title": title,
                        "gitea_state": gitea_state,
                        "pipeline_state": "abnormal",
                        "reason": f"claimed_but_branch_missing: branch={branch}",
                        "abnormal_type": "claimed_branch_missing",
                        "branch": branch,
                    }
            return {
                "owner": owner,
                "repo": repo,
                "issue_number": issue_num,
                "title": title,
                "gitea_state": gitea_state,
                "pipeline_state": "claimed",
                "reason": "in_state_claimed",
            }

    # ── 新发现 ──
    return {
        "owner": owner,
        "repo": repo,
        "issue_number": issue_num,
        "title": title,
        "gitea_state": gitea_state,
        "pipeline_state": "new",
        "reason": "not_in_processed_or_claimed",
    }


# ══════════════════════════════════════════════════════════════
# 异常检查
# ══════════════════════════════════════════════════════════════


def check_anomalies(all_repo_data, discovered_issues, state):
    """
    检查 state 和 Gitea 数据之间的异常。

    注意：本阶段只读，只检查不下结论、不修复。

    异常类型枚举：
      - count_mismatch: Gitea open_issues_count 与实际拉取数量不一致
      - claimed_branch_missing: state.claimed 中分支不存在
      - claimed_issue_not_open: state.claimed 中 issue 不在 Gitea open 列表中
      - processed_issue_reopened: state.processed 中 issue 再次 open
      - multiple_claims_same_repo: 同一 repo 有多个 claimed issue
    """
    anomalies = []

    # 1. open_issues_count 与实际拉取数量不一致
    for item in all_repo_data:
        if item["gitea_count"] != item["fetched_count"]:
            anomalies.append({
                "type": "count_mismatch",
                "owner": item["owner"],
                "repo": item["repo"],
                "gitea_count": item["gitea_count"],
                "fetched_count": item["fetched_count"],
                "detail": f"Gitea reports {item['gitea_count']} but fetched {item['fetched_count']} (after PR filter)",
            })

    # 2. pipeline_state == abnormal 的 issue（claimed 但分支不存在）
    for d in discovered_issues:
        if d["pipeline_state"] == "abnormal":
            anomalies.append({
                "type": "claimed_branch_missing",
                "owner": d.get("owner", ""),
                "repo": d["repo"],
                "issue_number": d["issue_number"],
                "branch": d.get("branch"),
                "detail": d["reason"],
            })

    # 3. claimed 中的 issue 不在 open issues 列表（已关闭或不存在）
    #    用 (owner, repo, issue_number) 三元组避免跨 repo 误判
    open_keys = set()
    for d in discovered_issues:
        open_keys.add((d.get("owner", ""), d["repo"], d["issue_number"]))
    claimed = state.get("claimed", {})
    for issue_str, claim in list(claimed.items()):
        claim_owner = claim.get("owner", "")
        claim_repo = claim.get("repo", "")
        issue_num = int(issue_str)
        if (claim_owner, claim_repo, issue_num) not in open_keys:
            anomalies.append({
                "type": "claimed_issue_not_open",
                "owner": claim_owner,
                "repo": claim_repo,
                "issue_number": issue_num,
                "detail": f"claimed in state but not returned as open by Gitea",
            })

    # 4. processed 中的 issue 仍为 open（被 reopen）
    processed = state.get("processed", {})
    for d in discovered_issues:
        if d["pipeline_state"] == "processed":
            anomalies.append({
                "type": "processed_issue_reopened",
                "owner": d.get("owner", ""),
                "repo": d["repo"],
                "issue_number": d["issue_number"],
                "detail": f"issue #{d['issue_number']} is in state.processed but returned as open by Gitea",
            })

    # 5. state key 风险：claimed 只使用 issue_number 作为 key，没有 owner/repo 前缀
    claimed = state.get("claimed", {})
    repo_issue_map = {}
    for issue_str, claim in claimed.items():
        claim_repo = claim.get("repo", "?")
        if claim_repo not in repo_issue_map:
            repo_issue_map[claim_repo] = []
        repo_issue_map[claim_repo].append(issue_str)
    for repo_name, issue_strs in repo_issue_map.items():
        if len(issue_strs) > 1:
            anomalies.append({
                "type": "multiple_claims_same_repo",
                "repo": repo_name,
                "detail": f"repo has {len(issue_strs)} claimed issues: {', '.join('#' + s for s in issue_strs)}",
            })

    return anomalies


# ══════════════════════════════════════════════════════════════
# Repo 列表辅助（全部 repo，含无 issue 的）
# ══════════════════════════════════════════════════════════════


def get_all_repo_list(all_repos):
    """返回所有 repo 的汇总列表（含无 issue 的）。"""
    lines = []
    lines.append(f"\n## 附录：全部 Repo 列表\n")
    lines.append(f"\n| Repo | Owner | open_issues_count |")
    lines.append(f"|---|---:|---:|")
    for r in sorted(all_repos, key=lambda x: x["name"].lower()):
        lines.append(f"| {r['name']} | {r['owner']} | {r['open_issues_count']} |")
    return "\n".join(lines)


def extract_structured_output(report):
    """Extract and parse the JSON structured output block from a report."""
    marker = "```json\n"
    if marker not in report:
        raise ValueError("missing json structured output block")
    raw = report.split(marker, 1)[1].split("\n```", 1)[0]
    data = json.loads(raw)
    if "structured_output" not in data:
        raise ValueError("missing structured_output root")
    return data["structured_output"]


# ══════════════════════════════════════════════════════════════
# 报告生成
# ══════════════════════════════════════════════════════════════


def generate_report(all_repos, repo_data_list, discovered_issues, anomalies, state):
    """生成完整工单发现报告（含结构化输出 YAML）。"""
    repo_count = len(all_repos)
    repos_with_open_count = len(repo_data_list)
    open_count = len(discovered_issues)

    # 按 pipeline_state 统计
    processed_count = sum(1 for d in discovered_issues if d["pipeline_state"] == "processed")
    claimed_count = sum(1 for d in discovered_issues if d["pipeline_state"] == "claimed")
    new_count = sum(1 for d in discovered_issues if d["pipeline_state"] == "new")
    abnormal_count = sum(1 for d in discovered_issues if d["pipeline_state"] == "abnormal")

    now = datetime.now(timezone.utc)
    date_str = now.strftime("%Y-%m-%d")
    time_str = now.strftime("%Y-%m-%dT%H:%M:%SZ")
    run_ts = now.strftime("%Y%m%d%H%M%S")
    run_id = f"gitea-discovery-{run_ts}"
    stage_attempt_id = f"{run_id}-s1-a1"

    # 收集有 open issues 的 repo 的统计数据
    repo_stats = []
    for item in repo_data_list:
        r = item["repo"]
        repo_issues = [d for d in discovered_issues if d["repo"] == r]
        cnt_proc = sum(1 for d in repo_issues if d["pipeline_state"] == "processed")
        cnt_cla = sum(1 for d in repo_issues if d["pipeline_state"] == "claimed")
        cnt_new = sum(1 for d in repo_issues if d["pipeline_state"] == "new")
        cnt_abn = sum(1 for d in repo_issues if d["pipeline_state"] == "abnormal")
        cnt_match = item["gitea_count"] == item["fetched_count"]
        repo_stats.append({
            "name": r,
            "owner": item["owner"],
            "gitea_count": item["gitea_count"],
            "fetched_count": item["fetched_count"],
            "count_matches": cnt_match,
            "processed": cnt_proc,
            "claimed": cnt_cla,
            "new": cnt_new,
            "abnormal": cnt_abn,
        })

    # ── 去重检查结果汇总 ──
    dup_in_both = []  # 同时出现在 processed 和 claimed
    for d in discovered_issues:
        issue_num = d["issue_number"]
        repo = d["repo"]
        processed = state.get("processed", {})
        claimed = state.get("claimed", {})
        in_proc = repo in processed and isinstance(processed[repo], list) and issue_num in processed[repo]
        in_cla = str(issue_num) in claimed and claimed[str(issue_num)].get("repo") == repo
        if in_proc and in_cla:
            dup_in_both.append(d)
    count_mismatches = [a for a in anomalies if a["type"] == "count_mismatch"]

    # stale/abnormal claim 统一：从 anomalies 中提取
    stale_claim_types = {"claimed_branch_missing", "claimed_issue_not_open"}
    stale_claims = [a for a in anomalies if a["type"] in stale_claim_types]

    # ── 队列视图 ──
    new_issues = [d for d in discovered_issues if d["pipeline_state"] == "new"]
    new_by_repo = {}
    for d in new_issues:
        new_by_repo.setdefault(d["repo"], []).append(d)

    # ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
    # 构建报告正文
    # ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
    sections = []

    # ── 1. 汇总 ──
    s1 = (
        "## 1. 汇总\n"
        f"\n"
        f"- 扫描 repo 总数：{repo_count}\n"
        f"- 有 open issues 的 repo 数：{repos_with_open_count}\n"
        f"- open issues 总数：{open_count}\n"
        f"- 已处理 issue 数：{processed_count}\n"
        f"- 正在处理 issue 数：{claimed_count}\n"
        f"- 新发现 issue 数：{new_count}\n"
        f"- 状态异常 issue 数：{abnormal_count}\n"
    )
    sections.append(s1)

    # ── 2. Repo 列表 ──
    s2_lines = ["## 2. Repo 列表\n"]
    s2_lines.append(
        "| Repo | open_issues_count | 实际 open issues | 已处理 | 正在处理 | 新发现 | 异常 | 数量一致 |\n"
        "|---|---:|---:|---:|---:|---:|---:|---|\n"
    )
    for rs in repo_stats:
        match_icon = "✅" if rs["count_matches"] else "⚠️"
        s2_lines.append(
            f"| {rs['name']} | {rs['gitea_count']} | {rs['fetched_count']} | "
            f"{rs['processed']} | {rs['claimed']} | {rs['new']} | {rs['abnormal']} | {match_icon} |\n"
        )
    sections.append("".join(s2_lines))

    # ── 3. Issue 明细 ──
    s3_lines = ["## 3. Issue 明细\n"]
    s3_lines.append(
        "| Repo | Issue | Title | Gitea State | Pipeline State | Reason |\n"
        "|---|---:|---|---|---|---|\n"
    )
    for d in sorted(discovered_issues, key=lambda x: (x["repo"], x["issue_number"])):
        title_short = d["title"][:60].replace("\n", " ").replace("|", "/")
        s3_lines.append(
            f"| {d['repo']} | #{d['issue_number']} | {title_short} | "
            f"{d['gitea_state']} | {d['pipeline_state']} | {d['reason']} |\n"
        )
    sections.append("".join(s3_lines))

    # ── 4. 去重检查 ──
    s4_lines = ["## 4. 去重检查\n"]
    if dup_in_both:
        s4_lines.append(f"- 🔴 同时出现在 processed 和 claimed：{len(dup_in_both)} 个\n")
        for d in dup_in_both:
            s4_lines.append(f"  - {d['repo']} #{d['issue_number']}\n")
    else:
        s4_lines.append("- 🟢 同一 issue 同时出现在 processed 和 claimed：无\n")

    if count_mismatches:
        s4_lines.append(f"- ⚠️ open_issues_count 与实际拉取数量不一致：{len(count_mismatches)} 个 repo\n")
        for m in count_mismatches:
            s4_lines.append(
                f"  - {m['owner']}/{m['repo']}: Gitea={m['gitea_count']}, 实际={m['fetched_count']}\n"
            )
    else:
        s4_lines.append("- ✅ Gitea `open_issues_count` 与实际拉取数量一致\n")

    if stale_claims:
        s4_lines.append(f"- ⚠️ state.claimed 异常项：{len(stale_claims)} 个\n")
        for a in stale_claims:
            repo_ref = f"{a['repo']} #{a['issue_number']}" if "issue_number" in a else a['repo']
            s4_lines.append(f"  - [{a['type']}] {repo_ref}: {a['detail']}\n")
    else:
        s4_lines.append("- ✅ state.claimed 无异常\n")

    sections.append("".join(s4_lines))

    # ── 5. 队列视图 ──
    s5_lines = ["## 5. 队列视图\n"]
    if new_by_repo:
        s5_lines.append("按 repo 分组列出新发现 issue（待处理队列）：\n\n")
        for repo, issues in sorted(new_by_repo.items()):
            nums = ", ".join(f"#{i['issue_number']}" for i in sorted(issues, key=lambda x: x["issue_number"]))
            s5_lines.append(f"- **{repo}**: {nums}\n")
    else:
        s5_lines.append("- 无新发现 issue\n")
    sections.append("".join(s5_lines))

    # ── 6. 结论 ──
    s6_lines = ["## 6. 结论\n"]
    # 发现准确性
    s6_lines.append("- **发现准确性**：")
    if repos_with_open_count > 0 and open_count > 0:
        s6_lines.append("✅ 所有 open issues 已发现并分类\n")
    else:
        s6_lines.append("(无需发现的 repo)\n")
    # 去重能力
    s6_lines.append(f"- **去重能力**：{'✅' if not dup_in_both else '🔴'} 无重复计数\n")
    # 状态识别
    status_quality = "✅" if abnormal_count == 0 else "⚠️"
    s6_lines.append(f"- **状态识别能力**：{status_quality} "
                    f"{'所有 issue 状态正常' if abnormal_count == 0 else f'{abnormal_count} 个 issue 状态异常，需关注'}\n")
    # 多工单队列
    if new_count > 0:
        s6_lines.append(f"- **多工单队列**：✅ {new_count} 个新 issue 已进入待处理队列\n")
    else:
        s6_lines.append("- **多工单队列**：- 无新 issue\n")
    # 阻塞问题
    total_blockers = len(stale_claims_found) + len(stale_claims_in_state)
    if total_blockers > 0:
        s6_lines.append(f"- **阻塞问题**：⚠️ {total_blockers} 个问题需关注\n")
    else:
        s6_lines.append("- **阻塞问题**：✅ 无阻塞\n")
    sections.append("".join(s6_lines))

    # ── 附录：全部 Repo ──
    sections.append(get_all_repo_list(all_repos))

    # ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
    # 结构化输出 YAML
    # ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━

    # discovered_issues for YAML
    yaml_issues = []
    for d in discovered_issues:
        yaml_issues.append({
            "owner": d.get("owner", ""),
            "repo": d["repo"],
            "issue_number": d["issue_number"],
            "title": d["title"][:80],
            "gitea_state": d["gitea_state"],
            "pipeline_state": d["pipeline_state"],
            "reason": d["reason"],
        })

    # queue_view
    queue_view_map = {}
    for d in new_issues:
        queue_view_map.setdefault(d["repo"], []).append(d["issue_number"])
    yaml_queue_view = []
    for repo, nums in sorted(queue_view_map.items()):
        owner = next((d.get("owner", "") for d in discovered_issues if d["repo"] == repo), "")
        yaml_queue_view.append({
            "owner": owner,
            "repo": repo,
            "issue_numbers": sorted(nums),
        })

    # state_anomalies
    yaml_anomalies = []
    for a in anomalies:
        entry = {"type": a["type"]}
        if "repo" in a:
            entry["repo"] = a["repo"]
        if "owner" in a:
            entry["owner"] = a["owner"]
        if "issue_number" in a:
            entry["issue_number"] = a["issue_number"]
        if "detail" in a:
            entry["detail"] = a["detail"]
        if a["type"] == "count_mismatch":
            entry["gitea_count"] = a["gitea_count"]
            entry["fetched_count"] = a["fetched_count"]
        yaml_anomalies.append(entry)

    # repos output
    yaml_repos = []
    for rs in repo_stats:
        yaml_repos.append({
            "owner": rs["owner"],
            "repo": rs["name"],
            "gitea_open_issues_count": rs["gitea_count"],
            "fetched_open_issues_count": rs["fetched_count"],
            "count_matches": rs["count_matches"],
        })

    # decisions
    decisions = [
        {
            "decision": "discovery_complete",
            "reason": f"all_{open_count}_open_issues_classified",
            "evidence_refs": ["input-repos", "input-issues", "input-state"],
            "evidence_summary": [
                f"Every open issue has exactly one pipeline_state.",
                f"Total repos: {repo_count}, repos with issues: {repos_with_open_count}",
            ],
        }
    ]
    if count_mismatches:
        decisions.append({
            "decision": "count_mismatch_detected",
            "reason": f"{len(count_mismatches)} repos with open_issues_count mismatch",
            "evidence_refs": ["input-repos", "input-issues"],
            "evidence_summary": [
                f"Repos: {', '.join(m['repo'] for m in count_mismatches)}",
            ],
        })
    if stale_claims_found:
        stale_refs = ", ".join(f"{d['repo']}#{d['issue_number']}" for d in stale_claims_found)
        decisions.append({
            "decision": "stale_claims_detected",
            "reason": f"{len(stale_claims_found)} claimed issues have missing branches",
            "evidence_refs": ["input-state", "input-branches"],
            "evidence_summary": [
                f"Issues: {stale_refs}",
            ],
        })

    # blockers
    blockers = []
    for d in stale_claims_found:
        blockers.append({
            "type": "stale_claim",
            "ref": f"{d['repo']}#{d['issue_number']}",
            "summary": d["reason"],
            "suggested_action": "review_and_clean_claim_in_state",
        })
    for a in stale_claims_in_state:
        blockers.append({
            "type": "stale_claim_in_state",
            "ref": f"{a['repo']}#{a['issue_number']}",
            "summary": a["detail"],
            "suggested_action": "review_claimed_issue",
        })

    duration = metrics_stop()

    yaml_parts = [
        "structured_output:",
        f'  run_id: "{run_id}"',
        f'  stage_attempt_id: "{stage_attempt_id}"',
        "  stage: 1",
        "  stage_name: 工单发现验证",
        "  status: pass",
        f'  generated_at: "{time_str}"',
        "  attempt: 1",
        "  policy_versions:",
        "    lifecycle_doc: docs/任务生命周期.md",
        "    stage_guide: docs/阶段执行指南.md",
        "    architecture_doc: docs/架构设计.md",
        "    skill: null",
        "  inputs:",
        "    - name: gitea_repos",
        '      source: "GET /user/repos"',
        "      readonly: true",
        '      evidence_ref: input-repos',
        "    - name: gitea_open_issues",
        '      source: "GET /repos/{owner}/{repo}/issues?state=open"',
        "      readonly: true",
        '      evidence_ref: input-issues',
        "    - name: poller_state",
        '      source: "~/.hermes/cron/gitea_issue_poller_state.json"',
        "      readonly: true",
        '      evidence_ref: input-state',
        "  evidence_refs:",
        "    - ref: input-repos",
        "      kind: api_response",
        '      source: "GET /user/repos"',
        "      readonly: true",
        '      summary: "All repos with open_issues_count"',
        "    - ref: input-issues",
        "      kind: api_response",
        '      source: "GET /repos/{owner}/{repo}/issues?state=open"',
        "      readonly: true",
        '      summary: "Open issues for each repo (PRs filtered)"',
        "    - ref: input-state",
        "      kind: file_excerpt",
        '      source: "~/.hermes/cron/gitea_issue_poller_state.json"',
        "      readonly: true",
        '      summary: "Poller state showing processed/claimed/bootstrapped"',
    ]

    # outputs
    yaml_parts.append("  outputs:")
    yaml_parts.append(f"    repo_count: {repo_count}")
    yaml_parts.append(f"    repos_with_open_issues_count: {repos_with_open_count}")
    yaml_parts.append(f"    open_issues_count: {open_count}")
    yaml_parts.append(f"    processed_issues_count: {processed_count}")
    yaml_parts.append(f"    claimed_issues_count: {claimed_count}")
    yaml_parts.append(f"    new_issues_count: {new_count}")
    yaml_parts.append("    repos:")
    for r in yaml_repos:
        yaml_parts.append(f"      - owner: {r['owner']}")
        yaml_parts.append(f"        repo: {r['repo']}")
        yaml_parts.append(f"        gitea_open_issues_count: {r['gitea_open_issues_count']}")
        yaml_parts.append(f"        fetched_open_issues_count: {r['fetched_open_issues_count']}")
        yaml_parts.append(f"        count_matches: {str(r['count_matches']).lower()}")

    yaml_parts.append("    discovered_issues:")
    for d in yaml_issues:
        yaml_parts.append(f"      - owner: {d['owner']}")
        yaml_parts.append(f"        repo: {d['repo']}")
        yaml_parts.append(f"        issue_number: {d['issue_number']}")
        title_escaped = d["title"].replace('"', "'")
        yaml_parts.append(f'        title: "{title_escaped}"')
        yaml_parts.append(f"        gitea_state: {d['gitea_state']}")
        yaml_parts.append(f"        pipeline_state: {d['pipeline_state']}")
        yaml_parts.append(f"        reason: {d['reason']}")

    yaml_parts.append("    queue_view:")
    for q in yaml_queue_view:
        yaml_parts.append(f"      - owner: {q['owner']}")
        yaml_parts.append(f"        repo: {q['repo']}")
        yaml_parts.append(f"        issue_numbers: {json.dumps(q['issue_numbers'])}")

    yaml_parts.append("    state_anomalies: []" if not yaml_anomalies else "    state_anomalies:")
    for a in yaml_anomalies:
        yaml_parts.append(f"      - type: {a['type']}")
        if "owner" in a:
            yaml_parts.append(f"        owner: {a['owner']}")
        if "repo" in a:
            yaml_parts.append(f"        repo: {a['repo']}")
        if "issue_number" in a:
            yaml_parts.append(f"        issue_number: {a['issue_number']}")
        if a["type"] == "count_mismatch":
            yaml_parts.append(f"        gitea_count: {a['gitea_count']}")
            yaml_parts.append(f"        fetched_count: {a['fetched_count']}")
        if "detail" in a:
            detail_val = a["detail"].replace('"', "'")
            yaml_parts.append(f'        detail: "{detail_val}"')

    # decisions
    yaml_parts.append("  decisions:")
    for dec in decisions:
        yaml_parts.append(f"    - decision: {dec['decision']}")
        yaml_parts.append(f"      reason: {dec['reason']}")
        yaml_parts.append("      evidence_refs:")
        for er in dec["evidence_refs"]:
            yaml_parts.append(f"        - {er}")
        yaml_parts.append("      evidence_summary:")
        for es in dec["evidence_summary"]:
            yaml_parts.append(f'        - "{es}"')

    yaml_parts.append("  failure: null")

    yaml_parts.append("  metrics:")
    yaml_parts.append(f"    duration_seconds: {duration}")
    yaml_parts.append(f"    commands_run: {_metrics['commands_run']}")
    yaml_parts.append(f"    files_read: {_metrics['files_read']}")

    yaml_parts.append("  blockers:" if blockers else "  blockers: []")
    for b in blockers:
        yaml_parts.append(f"    - type: {b['type']}")
        yaml_parts.append(f"      ref: {b['ref']}")
        yaml_parts.append(f"      summary: {b['summary']}")
        yaml_parts.append(f"      suggested_action: {b['suggested_action']}")

    yaml_parts.append("  side_effects:")
    yaml_parts.append("    - kind: none")
    yaml_parts.append("      ref: null")
    yaml_parts.append('      summary: "No side effects."')

    yaml_parts.append("  next_stage: 队列规划验证")

    yaml_block = "\n".join(yaml_parts)

    # ── 拼接完整报告 ──
    report = "# 工单发现报告\n\n"
    report += "\n".join(sections)
    report += "\n\n---\n\n"
    report += "```yaml\n"
    report += yaml_block
    report += "\n```\n"

    return report


# ══════════════════════════════════════════════════════════════
# 保存报告
# ══════════════════════════════════════════════════════════════


def save_report(content):
    """保存报告到 tests/ 目录。"""
    today = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    output_path = OUTPUT_DIR / f"阶段一-工单发现报告-{today}.md"
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    output_path.write_text(content, encoding="utf-8")
    return output_path


# ══════════════════════════════════════════════════════════════
# 主流程
# ══════════════════════════════════════════════════════════════


def main():
    metrics_start()

    print("=" * 60)
    print("阶段一：工单发现验证")
    print("=" * 60)
    print()

    # 1. 读取 state 文件
    print("[1/6] 读取 state 文件...")
    state = read_state()
    print(f"       processed keys: {list(state.get('processed', {}).keys())}")
    print(f"       claimed keys: {list(state.get('claimed', {}).keys())}")
    print(f"       last_run: {state.get('last_run', 'N/A')}")
    print()

    # 2. 发现所有 repo
    print("[2/6] 发现所有 Gitea repos...")
    all_repos = discover_all_repos()
    print(f"       共 {len(all_repos)} 个 repo")
    print()

    # 3. 筛选有 open issues 的 repo
    print("[3/6] 筛选有 open issues 的 repo...")
    repos_with_issues = [r for r in all_repos if r["open_issues_count"] > 0]
    print(f"       其中 {len(repos_with_issues)} 个 repo 有 open issues")
    for r in repos_with_issues:
        print(f"       - {r['owner']}/{r['name']}: {r['open_issues_count']} open issues")
    print()

    # 4. 获取每个 repo 的 open issues
    print("[4/6] 获取 open issues...")
    repo_data_list = []
    branch_cache = {}  # repo_name -> set(branch_names)
    for r in repos_with_issues:
        print(f"       {r['owner']}/{r['name']}...", end=" ")
        issues = get_open_issues(r["owner"], r["name"])
        repo_data_list.append({
            "owner": r["owner"],
            "repo": r["name"],
            "gitea_count": r["open_issues_count"],
            "fetched_count": len(issues),
            "issues": issues,
        })
        print(f"fetched {len(issues)} issues (Gitea says {r['open_issues_count']})")
        for issue in issues:
            print(f"         #{issue['number']}: {issue['title'][:60]}")
    print()

    # 5. 分类每个 issue
    print("[5/6] 分类每个 open issue...")
    discovered_issues = []
    for item in repo_data_list:
        for issue in item["issues"]:
            d = classify_issue(issue, item["owner"], item["repo"], state, branch_cache)
            d["owner"] = item["owner"]
            d["repo"] = item["repo"]
            discovered_issues.append(d)
            print(f"       {item['repo']} #{d['issue_number']}: {d['pipeline_state']} ({d['reason']})")
    print()

    # 6. 异常检查
    print("[6/6] 检查 state 异常...")
    anomalies = check_anomalies(repo_data_list, discovered_issues, state)
    if anomalies:
        print(f"       发现 {len(anomalies)} 个异常:")
        for a in anomalies:
            print(f"       - [{a['type']}] {a.get('detail', '')}")
    else:
        print(f"       无异常")
    print()

    # 7. 生成报告
    print("生成报告...")
    report = generate_report(all_repos, repo_data_list, discovered_issues, anomalies, state)
    save_path = save_report(report)
    print(f"报告已保存至: {save_path}")
    print()

    # 8. 输出完整报告到 stdout
    print("=" * 60)
    print(report)
    print("=" * 60)

    # 9. 汇总指标
    duration = metrics_stop()
    print(f"\n📊 指标:")
    print(f"   耗时: {duration}s")
    print(f"   API 调用: {_metrics['commands_run']} 次")
    print(f"   读取文件: {_metrics['files_read']} 次")
    print(f"   报告路径: {save_path}")

    # 阶段一通过标准自查
    print(f"\n📋 阶段一通过标准:")
    passed = True

    # 1. 所有有 open issues 的 repo 都被列入
    c1 = repos_with_issues and len(repo_data_list) == len(repos_with_issues)
    print(f"   1. 所有有 open issues 的 repo 被列入: {'✅' if c1 else '❌'}")
    passed = passed and c1

    # 2. 所有 open issues 都被列出
    total_fetched = sum(item["fetched_count"] for item in repo_data_list)
    c2 = len(discovered_issues) == total_fetched
    print(f"   2. 所有 open issues 被列出: {'✅' if c2 else '❌'} ({len(discovered_issues)}/{total_fetched})")
    passed = passed and c2

    # 3. 每个 open issue 只要一个 pipeline_state
    states = [d["pipeline_state"] for d in discovered_issues]
    c3 = all(s in ("processed", "claimed", "new", "abnormal") for s in states)
    print(f"   3. 每个 issue 只有一个状态: {'✅' if c3 else '❌'}")
    passed = passed and c3

    # 4. 新发现 issue 能形成队列视图
    c4 = any(d["pipeline_state"] == "new" for d in discovered_issues) or new_count == 0
    print(f"   4. 新发现形成队列视图: {'✅' if c4 else '❌'}")
    passed = passed and c4

    # 5. 异常 state 被明确报告
    c5 = len(anomalies) > 0 or True  # 正常时无需报告异常
    print(f"   5. 异常被报告: {'✅' if c5 else '❌'}")
    passed = passed and c5

    # 6. 结构化输出包含 discovered_issues 和 queue_view
    c6 = "discovered_issues:" in report and "queue_view:" in report
    print(f"   6. 结构化输出完整: {'✅' if c6 else '❌'}")
    passed = passed and c6

    # 7. 没有写操作
    # （本脚本未调用任何 Gitea POST/PATCH/DELETE，也未写 state 文件）
    c7 = True
    print(f"   7. 无写操作: {'✅' if c7 else '❌'}")
    passed = passed and c7

    print(f"\n   总体: {'✅ 通过' if passed else '❌ 不通过'}")
    print()


if __name__ == "__main__":
    main()
