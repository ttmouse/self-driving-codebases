#!/usr/bin/env python3
"""
Gitea Issue Poller — 通用多项目心跳
扫描当前用户所有 Gitea 仓库，检测带 .harness/ 的项目并处理新 Issue。

链路：Issue → intake → tasks.md → OpenCode → verification → close
"""
import hashlib
import json
import subprocess
import sys
import time
import re
from pathlib import Path

# ── 全局配置 ───────────────────────────────────────────────
GITEA_TOKEN="264289bdabfe42264c49cb4821ac8871c8babb78"
GITEA_BASE = "http://localhost:3001/api/v1"
STATE_FILE = Path.home() / ".hermes" / "cron" / "gitea_issue_poller_state.json"
OPENCODE_MODEL = "minimax-coding-plan/MiniMax-M2"
GLOBAL_HARNESS = Path.home() / ".hermes" / "harness"

# ── 状态机 Label ─────────────────────────────────────────
LABEL_NEW = "new"
LABEL_NEEDS_INFO = "needs-info"
LABEL_READY = "ready"
LABEL_RUNNING = "running"
LABEL_DONE = "done"

# ── Gitea API ─────────────────────────────────────────────
def gitea_get(path):
    r = subprocess.run(
        ["curl", "-s", "-H", f"Authorization: token {GITEA_TOKEN}",
         f"{GITEA_BASE}{path}"],
        capture_output=True, text=True, timeout=30
    )
    return json.loads(r.stdout)

def gitea_post(path, data):
    r = subprocess.run(
        ["curl", "-s", "-X", "POST",
         "-H", f"Authorization: token {GITEA_TOKEN}",
         "-H", "Content-Type: application/json",
         "-d", json.dumps(data),
         f"{GITEA_BASE}{path}"],
        capture_output=True, text=True, timeout=30
    )
    return json.loads(r.stdout)

def gitea_patch(path, data):
    r = subprocess.run(
        ["curl", "-s", "-X", "PATCH",
         "-H", f"Authorization: token {GITEA_TOKEN}",
         "-H", "Content-Type: application/json",
         "-d", json.dumps(data),
         f"{GITEA_BASE}{path}"],
        capture_output=True, text=True, timeout=30
    )
    return json.loads(r.stdout)

def gitea_post_label(owner, repo, issue_num, label):
    subprocess.run(
        ["curl", "-s", "-X", "POST",
         "-H", f"Authorization: token {GITEA_TOKEN}",
         "-H", "Content-Type: application/json",
         "-d", json.dumps([label]),
         f"{GITEA_BASE}/repos/{owner}/{repo}/issues/{issue_num}/labels"],
        capture_output=True, text=True, timeout=30
    )

def gitea_get_labels(owner, repo, issue_num):
    labels = gitea_get(f"/repos/{owner}/{repo}/issues/{issue_num}/labels")
    if isinstance(labels, list):
        return [l["name"] for l in labels]
    return []

# ── 状态文件 ─────────────────────────────────────────────
def read_state():
    if STATE_FILE.exists():
        raw = json.loads(STATE_FILE.read_text())
        return raw
    return {"processed": {}, "claimed": {}, "last_run": None, "bootstrapped": {}}

def write_state(state):
    STATE_FILE.parent.mkdir(parents=True, exist_ok=True)
    STATE_FILE.write_text(json.dumps(state, indent=2))

# ── 工具函数 ─────────────────────────────────────────────
def slugify(title):
    ascii_part = re.sub(r"[^a-zA-Z0-9\s-]", "", title)
    slug = re.sub(r"\s+", "-", ascii_part.strip().lower())
    if len(slug) < 3:
        h = hashlib.md5(title.encode()).hexdigest()[:6]
        return f"issue-{h}"
    return slug[:40].strip("-")

# ── 项目发现 ─────────────────────────────────────────────
def discover_repos():
    """
    获取当前用户所有仓库。
    第一层过滤：只返回有 open issues 的仓库。
    利用 open_issues_count 字段避免无谓的 API 调用。
    """
    repos = gitea_get("/user/repos?per_page=100")
    if isinstance(repos, dict) and "message" in repos:
        print(f"Gitea API error: {repos['message']}")
        return []
    all_repos = [{"owner": r["owner"]["login"], "name": r["name"], "open_issues_count": r.get("open_issues_count", 0)} for r in repos]
    repos_with_issues = [r for r in all_repos if r["open_issues_count"] > 0]
    print(f"Repos: {len(all_repos)} total, {len(repos_with_issues)} with open issues")
    return repos_with_issues

def check_harness_exists(owner, repo):
    """检查仓库是否有 .harness/ 目录（通过 tree API）"""
    try:
        tree = gitea_get(f"/repos/{owner}/{repo}/git/trees/HEAD?recursive=1")
        if isinstance(tree, dict) and "tree" in tree:
            for item in tree["tree"]:
                if item["path"].startswith(".harness/"):
                    return True
    except:
        pass
    return False

def get_default_branch(owner, repo):
    """获取仓库默认分支"""
    r = gitea_get(f"/repos/{owner}/{repo}")
    if isinstance(r, dict):
        return r.get("default_branch", "main")
    return "main"

# ── 项目上下文加载 ─────────────────────────────────────────
def load_global_harness():
    """读取本地全局 harness：rules, skills, templates"""
    sections = {}
    for name in ["rules", "skills", "templates"]:
        dir_path = GLOBAL_HARNESS / name
        sections[name] = {}
        if dir_path.exists():
            for f in dir_path.glob("*.md"):
                sections[name][f.name] = f.read_text()
    return sections

def load_project_harness(owner, repo):
    """从 Gitea 项目读取 harness 上下文（新结构）。

    热上下文（每次必读）：
      - AGENTS.md（根目录）
      - CONTEXT-MAP.md（根目录）

    温上下文（按任务类型）：
      - .harness/commands.md
      - .harness/task-workflow.md
      - .harness/working-boundaries.md
      - .harness/testing-and-verification.md

    冷上下文（需要时查）：
      - docs/agents/*.md
      - docs/adr/*.md
      - .harness/code-review.md
      - .harness/failure-analysis.md
      - .harness/known-risks.md
    """
    default_branch = get_default_branch(owner, repo)
    base = f"{GITEA_BASE}/repos/{owner}/{repo}/contents"

    # 热上下文（根目录）
    hot = {
        "AGENTS.md":         _fetch_gitea_file("AGENTS.md", default_branch, base),
        "CONTEXT-MAP.md":    _fetch_gitea_file("CONTEXT-MAP.md", default_branch, base),
        "CONTEXT.md":        _fetch_gitea_file("CONTEXT.md", default_branch, base),
    }

    # 温上下文（.harness/）
    warm = {
        "commands.md":               _fetch_gitea_file(".harness/commands.md", default_branch, base),
        "task-workflow.md":         _fetch_gitea_file(".harness/task-workflow.md", default_branch, base),
        "working-boundaries.md":     _fetch_gitea_file(".harness/working-boundaries.md", default_branch, base),
        "testing-and-verification.md": _fetch_gitea_file(".harness/testing-and-verification.md", default_branch, base),
    }

    # 冷上下文（docs/agents/ + .harness/）
    agents_files = [
        "docs/agents/triage-labels.md",
        "docs/agents/issue-tracker.md",
        "docs/agents/domain.md",
        "docs/agents/swift-conventions.md",
        "docs/agents/node-conventions.md",
        "docs/agents/architecture.md",
        "docs/agents/testing.md",
        "docs/agents/workflow.md",
    ]
    cold = {f: _fetch_gitea_file(f, default_branch, base) for f in agents_files}
    cold.update({
        ".harness/code-review.md":      _fetch_gitea_file(".harness/code-review.md", default_branch, base),
        ".harness/failure-analysis.md": _fetch_gitea_file(".harness/failure-analysis.md", default_branch, base),
        ".harness/known-risks.md":     _fetch_gitea_file(".harness/known-risks.md", default_branch, base),
    })

    # config.json（.harness/）
    config_raw = _fetch_gitea_file(".harness/config.json", default_branch, base)
    config_obj = {}
    if config_raw:
        try:
            import base64
            config_obj = json.loads(base64.b64decode(config_raw).decode("utf-8"))
        except:
            pass

    return {
        "hot": hot,
        "warm": warm,
        "cold": cold,
        "config": config_obj,
    }

def _fetch_gitea_file(path, ref, base):
    """从 Gitea 拉取单个文件内容"""
    r = subprocess.run(
        ["curl", "-s", "-H", f"Authorization: token {GITEA_TOKEN}",
         f"{base}/{path}?ref={ref}"],
        capture_output=True, text=True, timeout=15
    )
    try:
        data = json.loads(r.stdout)
        if isinstance(data, dict) and data.get("content"):
            import base64
            return base64.b64decode(data["content"]).decode("utf-8")
    except:
        pass
    return None

def load_project_context(owner, repo):
    """
    加载项目上下文 = 全局 harness + 项目 harness。
    优先级：Issue > 项目 harness > 全局 rules/skills
    """
    global_h = load_global_harness()
    project_h = load_project_harness(owner, repo)

    # 推断本地 work_dir
    work_dir = infer_work_dir(owner, repo)

    # 检测旧格式残留（通过 Gitea tree API）
    old_format_items = []
    try:
        tree = gitea_get(f"/repos/{owner}/{repo}/git/trees/HEAD?recursive=1")
        if isinstance(tree, dict) and "tree" in tree:
            for item in tree["tree"]:
                path = item["path"]
                if (path.startswith(".harness/wiki/") or
                    path.startswith(".harness/rules/") or
                    path == ".harness/config.json"):
                    old_format_items.append(path)
    except:
        pass

    # 解析验证命令（从温上下文的 commands.md 提取）
    verification = parse_verification_from_commands(project_h["warm"].get("commands.md"))
    if project_h["config"].get("verification_commands"):
        verification = [
            {"name": cmd, "command": cmd, "timeout": 300}
            for cmd in project_h["config"]["verification_commands"]
        ]

    return {
        "work_dir": work_dir,
        "verification": verification,
        "hot": project_h["hot"],
        "warm": project_h["warm"],
        "cold": project_h["cold"],
        "config": project_h["config"],
        # 全局内容（用于 intake/task-rewrite 时注入）
        "global_rules": global_h.get("rules", {}),
        "global_skills": global_h.get("skills", {}),
        "global_templates": global_h.get("templates", {}),
        # 旧格式残留检测
        "_has_old_format": bool(old_format_items),
        "_old_format_items": old_format_items,
    }

def infer_work_dir(owner, repo):
    """
    根据 owner/repo 查找本地代码路径。

    策略（优先级从高到低）：
      1. 扫描 ~/Projects 目录，检查 git remote 是否指向当前 Gitea 服务器
         且路径为 owner/repo（支持 SSH 和 HTTP URL）
      2. 扫描其他常见父目录（XM/project、Projects 等）下的同名子目录
      3. 默认路径：~/Projects/XM/project/{repo}

    返回第一个找到的路径，不存在则返回默认路径。
    """
    # ── 策略 1: 查 Git remote ───────────────────────────────
    # 支持的 Gitea HTTP URL 模式
    gitea_bases = [
        f"http://localhost:3001/{owner}/{repo}",
        f"http://localhost:3001/{owner}/{repo}.git",
        f"https://localhost:3001/{owner}/{repo}",
        f"https://localhost:3001/{owner}/{repo}.git",
    ]
    gitea_ssh_patterns = [
        f"git@localhost:{owner}/{repo}",
        f"git@localhost:/{owner}/{repo}",
    ]

    search_bases = [
        Path.home() / "Projects",
        Path.home() / "Projects" / "XM",
        Path.home() / "Projects" / "XM" / "project",
    ]

    for base in search_bases:
        if not base.exists():
            continue
        for item in base.rglob(".git"):
            if not item.is_dir():
                continue
            try:
                git_dir = item.parent
                # 读 remote URL
                result = subprocess.run(
                    ["git", "-C", str(git_dir), "remote", "get-url", "origin"],
                    capture_output=True, text=True, timeout=10
                )
                remote = result.stdout.strip()
                # 比对
                if remote in gitea_bases or any(p.replace("{owner}", owner).replace("{repo}", repo) in remote for p in gitea_ssh_patterns):
                    # 确认 owner/repo 匹配（防止 ttmouse/repo-A 匹配到 ttmouse/repo-AB）
                    # 精确匹配 owner/repo 部分
                    import re as _re
                    pattern = _re.escape(owner) + r"/" + _re.escape(repo) + r"(\.git)?$"
                    if _re.search(pattern, remote):
                        return str(git_dir)
            except Exception:
                continue

    # ── 策略 2: 传统路径遍历（兜底）─────────────────────────
    base_paths = [
        Path.home() / "Projects" / "XM" / "project" / repo,
        Path.home() / "Projects" / repo,
        Path.home() / "Projects" / "XM" / repo,
    ]
    for p in base_paths:
        if p.exists():
            return str(p)

    # ── 策略 3: 默认路径 ─────────────────────────────────────
    default = Path.home() / "Projects" / "XM" / "project" / repo
    return str(default)

def parse_verification_from_commands(commands_content):
    """从 .harness/commands.md 内容中解析验证命令"""
    if not commands_content:
        return [{"name": "build", "command": "npm run build", "timeout": 120}]
    commands = []
    # 找到 bash 代码块
    code_blocks = re.findall(r"```(?:bash)?\n(.+?)\n```", commands_content, re.DOTALL)
    for block in code_blocks:
        lines = [l.strip() for l in block.split("\n") if l.strip() and not l.strip().startswith("#")]
        for line in lines:
            if any(k in line for k in ["build", "test", "compile", "lint", "typecheck", "xcodebuild", "./build.sh"]):
                cmd = line.strip().strip("`")
                if cmd:
                    commands.append({
                        "name": cmd.split()[0] if cmd.split() else cmd,
                        "command": cmd,
                        "timeout": 300
                    })
    if not commands:
        commands = [{"name": "build", "command": "npm run build", "timeout": 120}]
    return commands

# ── Bootstrap：项目 Harness 自动初始化 ────────────────────────

def scan_local_project(local_path):
    """
    扫描本地项目目录，收集项目信息。
    返回 dict：
      language, framework, build_tools, package_manager,
      key_files, module_dirs, has_tests, readme_content
    """
    result = {
        "language": None,
        "framework": None,
        "build_tools": [],
        "package_manager": None,
        "key_files": {},
        "module_dirs": [],
        "has_tests": False,
        "readme_content": None,
        "all_files": [],
    }

    if not local_path:
        return result

    p = Path(local_path)
    if not p.exists():
        return result

    # 语言特征（计数多数决，不是第一个匹配）
    ext_map = {
        ".swift": "Swift", ".ts": "TypeScript", ".tsx": "TypeScript",
        ".js": "JavaScript", ".jsx": "JavaScript", ".py": "Python",
        ".rb": "Ruby", ".java": "Java", ".go": "Go", ".rs": "Rust",
        ".cpp": "C++", ".cc": "C++", ".c": "C", ".h": "C",
        ".php": "PHP", ".cs": "C#", ".kt": "Kotlin", ".scala": "Scala",
    }
    lang_counts = {}

    # 项目类型特征（优先检测，决定语言）
    type_markers = {
        "Package.swift": (None, "swift", "Swift"),
        "SwiftPM/Package.swift": (None, "swift", "Swift"),
        ".xcodeproj": (None, "xcodebuild", "Swift"),
        ".xcworkspace": (None, "xcodebuild", "Swift"),
        "Podfile": (None, "cocoapods", "Swift"),
        "podfile": (None, "cocoapods", "Swift"),
        "package.json": (None, "npm", "TypeScript/JavaScript"),
        "Cargo.toml": (None, "cargo", "Rust"),
        "go.mod": (None, "go", "Go"),
        "pom.xml": (None, "maven", "Java"),
        "build.gradle": (None, "gradle", "Java"),
        "Makefile": (None, "make", "C/C++"),
        "CMakeLists.txt": (None, "cmake", "C++"),
        "docker-compose.yml": (None, None, None),
        "next.config.js": (None, "npm", "TypeScript"),
        "vite.config.ts": (None, "npm", "TypeScript"),
        "tailwind.config.js": (None, "npm", "JavaScript"),
        "webpack.config.js": (None, "npm", "JavaScript"),
    }

    # 遍历（跳过 node_modules 等）
    skip_dirs = {"node_modules", "dist", ".git", "build", "__pycache__", ".venv", "venv"}
    for item in p.rglob("*"):
        # 跳过任何路径包含 skip_dirs 的文件/目录
        if any(s in item.parts for s in skip_dirs):
            continue

        rel = item.relative_to(p)
        result["all_files"].append(str(rel))

        ext = item.suffix.lower()
        if ext in ext_map:
            lang_counts[ext] = lang_counts.get(ext, 0) + 1

        name = item.name
        if name in type_markers:
            _, pkg, lang = type_markers[name]
            if not result["language"] and lang:
                result["language"] = lang
            if pkg and not result["package_manager"]:
                result["package_manager"] = pkg
            if not result["framework"] and lang:
                result["framework"] = lang

        # 测试目录
        if "test" in str(rel).lower() or str(rel).startswith("tests"):
            result["has_tests"] = True

        # 关键文件分类
        if name in ["README.md", "readme.md"]:
            try:
                result["readme_content"] = item.read_text()[:2000]
            except:
                pass

    # 顶层目录（模块），跳过常见非模块目录
    skip_top = {"node_modules", "dist", ".git", "build", "__pycache__", ".venv", "venv", "logs", "scripts"}
    for item in p.iterdir():
        if item.is_dir() and not item.name.startswith(".") and item.name not in skip_top:
            result["module_dirs"].append(item.name)

    # 语言多数决
    if lang_counts and not result["language"]:
        top_ext = max(lang_counts, key=lang_counts.get)
        result["language"] = ext_map.get(top_ext, top_ext)

    # 推断构建命令
    if result["package_manager"] == "npm":
        result["build_tools"] = ["npm run build", "npm test"]
    elif result["package_manager"] == "cargo":
        result["build_tools"] = ["cargo build", "cargo test"]
    elif result["package_manager"] == "swift":
        result["build_tools"] = ["swift build", "swift test"]
    elif result["package_manager"] == "maven":
        result["build_tools"] = ["mvn compile", "mvn test"]
    elif result["package_manager"] == "cocoapods":
        result["build_tools"] = ["xcodebuild", "pod install"]

    # 如果有 README，提取项目描述
    if result["readme_content"]:
        lines = result["readme_content"].split("\n")
        for line in lines[:20]:
            if line.strip() and not line.startswith("#") and not line.startswith("!"):
                result["description"] = line.strip()[:200]
                break

    return result

def generate_harness_files(owner, repo, scan_result, default_branch, local_path=None):
    """
    根据扫描结果 + 实际源码生成 harness 上下文文件（对齐 harness-context-engine skill）。

    输出：
      AGENTS.md, CONTEXT-MAP.md,
      .harness/commands.md, .harness/task-workflow.md, .harness/working-boundaries.md,
      docs/agents/triage-labels.md, docs/agents/issue-tracker.md

    当 local_path 提供时，读取真实源码文件提取内容，而非使用占位符。
    """
    lang = scan_result.get("language") or "Unknown"
    pkg  = scan_result.get("package_manager") or "unknown"
    build_tools = scan_result.get("build_tools", [])
    build_cmd   = build_tools[0] if build_tools else f"{pkg} build"
    test_cmd    = build_tools[1] if len(build_tools) > 1 else None
    modules     = scan_result.get("module_dirs", [])
    scan_desc   = scan_result.get("description")

    # ── 从源码提取真实内容 ─────────────────────────────────────
    readme_content = None
    package_json   = None
    vite_config    = None
    tailwind_config = None
    src_structure  = None

    if local_path:
        lp = Path(local_path)
        if lp.exists():
            # README
            for rn in ["README.md", "readme.md", "README"]:
                rp = lp / rn
                if rp.exists():
                    try:
                        readme_content = rp.read_text()[:2000]
                    except:
                        pass
                    break

            # package.json
            pj = lp / "package.json"
            if pj.exists():
                try:
                    package_json = json.loads(pj.read_text())
                except:
                    pass

            # vite.config.ts
            vc = lp / "vite.config.ts"
            if vc.exists():
                try:
                    vite_config = vc.read_text()
                except:
                    pass

            # tailwind.config.js
            tc = lp / "tailwind.config.js"
            if tc.exists():
                try:
                    tailwind_config = tc.read_text()
                except:
                    pass

            # src/ 结构
            src_dir = lp / "src"
            if src_dir.exists():
                try:
                    parts = []
                    for item in sorted(src_dir.rglob("*")):
                        if item.is_file():
                            rel = item.relative_to(src_dir)
                            parts.append(str(rel))
                    src_structure = "\n".join(parts[:50])
                except:
                    pass

    # ── 推断项目描述：从 README 真实内容 ─────────────────────
    if readme_content:
        lines = readme_content.split("\n")
        description = None
        for line in lines[:20]:
            stripped = line.strip()
            if stripped and not stripped.startswith("#") and not stripped.startswith("!") and not stripped.startswith("["):
                description = stripped[:200]
                break
        if not description:
            # 第一行标题作为描述
            for line in lines[:5]:
                if line.strip().startswith("#"):
                    description = line.strip().lstrip("#").strip()[:200]
                    break
    elif scan_desc and "(无 README" not in str(scan_desc):
        description = scan_desc
    else:
        description = None  # 标记为需要人工确认

    # ── 从 package.json 提取真实 scripts ─────────────────────
    dev_cmd   = None
    build_real = None
    test_real  = None
    preview_cmd = None

    if package_json and "scripts" in package_json:
        scripts = package_json["scripts"]
        build_real   = scripts.get("build")
        dev_cmd      = scripts.get("dev")
        test_real    = scripts.get("test")
        preview_cmd  = scripts.get("preview")
        # 优先使用真实命令
        if build_real:
            build_cmd = f"npm run build"
        if test_real:
            test_cmd = f"npm test"

    # ── 判断项目类型 ─────────────────────────────────────────
    is_react = False
    is_vite  = False
    if package_json and "dependencies" in package_json:
        deps = package_json["dependencies"]
        is_react = "react" in deps or "react-dom" in deps
    if vite_config:
        is_vite = "vite" in vite_config.lower()

    project_type = []
    if is_react:  project_type.append("React")
    if is_vite:   project_type.append("Vite")
    if package_json and package_json.get("type") == "module": project_type.append("ESM")
    project_type_str = ", ".join(project_type) if project_type else lang

    # ── 推断 src 主要模块 ─────────────────────────────────────
    src_modules = []
    if src_structure:
        seen_dirs = set()
        for line in src_structure.split("\n")[:30]:
            parts = line.split("/")
            if len(parts) >= 2 and parts[0] == "src" and parts[1] not in seen_dirs:
                seen_dirs.add(parts[1])
                src_modules.append(parts[1])

    files = {}

    # ══════════════════════════════════════════════════════════════
    # AGENTS.md（热上下文入口）
    # ══════════════════════════════════════════════════════════════
    desc_block = f"{description}" if description else "(无 README，请参考源码确认项目描述)"
    if not description:
        desc_source = f"\n- ⚠️ **需要人工确认**: 项目描述取自 scan_result，请参考 `{local_path}/README.md` 确认准确性" if local_path else ""
    else:
        desc_source = ""

    files["AGENTS.md"] = f"""# {repo}

## 项目概述

{desc_block}{desc_source}

## 技术栈

- **语言**: {lang}
- **包管理**: {pkg}
- **框架**: {project_type_str}
- **构建工具**: Vite (如使用)""" + (f"""
- **src 模块**: {", ".join(src_modules)}""" if src_modules else "")

    if build_real or dev_cmd or preview_cmd:
        files["AGENTS.md"] += f"""
## 常用命令

```bash
{f"npm run dev" if dev_cmd else "# dev (未定义)"}
{f"npm run build" if build_real else "# build (未定义)"}
{f"npm run preview" if preview_cmd else "# preview (未定义)"}
```"""

    files["AGENTS.md"] += f"""
## 上下文

- 热：AGENTS.md（此文件）、CONTEXT-MAP.md
- 温：.harness/commands.md、.harness/task-workflow.md、.harness/working-boundaries.md
- 冷：docs/agents/、docs/adr/

## 不可违反的规则

- 最小 diff 原则：只改必要的文件
- 禁止绕过测试或验证命令
- 改完后必须输出验证报告
- 引用源码中的文件路径，而非假设路径

## 来源

- generated_by_hermes
- generated_at: {time.strftime("%Y-%m-%dT%H:%M:%SZ")}
- source: {local_path or "scan_result only"}
"""

    # ══════════════════════════════════════════════════════════════
    # CONTEXT-MAP.md（上下文路由）
    # ══════════════════════════════════════════════════════════════
    files["CONTEXT-MAP.md"] = f"""# Context Map

## 任务类型 → 上下文路由

|| 任务类型 | 热 | 温 | 冷 ||
|---------|-----|-----|-----|
| bug-fix | AGENTS.md, CONTEXT-MAP.md | .harness/commands.md, .harness/working-boundaries.md | docs/agents/triage-labels.md |
| feature | AGENTS.md, CONTEXT-MAP.md | .harness/commands.md, .harness/task-workflow.md | docs/agents/ |
| refactor | AGENTS.md, CONTEXT-MAP.md | .harness/working-boundaries.md | docs/agents/ |
| testing | AGENTS.md, CONTEXT-MAP.md | .harness/commands.md | docs/agents/ |
| docs | AGENTS.md, CONTEXT-MAP.md | (minimal) | — |

## 验证命令

```bash
{build_cmd}
```""" + (f"""
```bash
{test_cmd}
```""" if test_cmd else """
> 注意：项目未检测到测试命令，最低门禁为 build。""")

    if vite_config:
        files["CONTEXT-MAP.md"] += f"""

## Vite 配置

```typescript
// vite.config.ts
{vite_config[:500]}
```"""

    files["CONTEXT-MAP.md"] += f"""

## 来源

- generated_by_hermes
"""

    # ══════════════════════════════════════════════════════════════
    # .harness/commands.md（温上下文）
    # ══════════════════════════════════════════════════════════════
    build_block = f"""## Build

```bash
npm run build
```
"""

    dev_block = f"""## Dev

```bash
npm run dev
```
""" if dev_cmd else ""

    test_block = f"""
## Test

```bash
npm test
```
""" if test_real else """
## Test

当前无自动测试，最低门禁为 build。
"""

    files[".harness/commands.md"] = f"""# Commands

{dev_block}{build_block}{test_block}
## TypeCheck / Lint

```bash
npx tsc --noEmit
```

## 来源

- generated_by_hermes
- source: package.json
"""

    # ══════════════════════════════════════════════════════════════
    # .harness/task-workflow.md
    # ══════════════════════════════════════════════════════════════
    files[".harness/task-workflow.md"] = f"""# Task Workflow

## 标准流程

1. 读取 AGENTS.md 和 CONTEXT-MAP.md（热上下文）
2. 按任务类型读取温上下文：.harness/commands.md、.harness/working-boundaries.md
3. 定位受影响模块
   - 前端改动 → `src/components/`、`src/jsx-components/`
   - 入口文件 → `src/App.tsx`、`src/main.tsx`
   - 样式 → `src/index.css`、`tailwind.config.js`
4. 制定实施计划
5. 执行改动
6. 运行验证命令
7. 自查（scope、风格、禁止范围）
8. 输出修改摘要

## 验证报告格式

```
## 改动摘要
- 文件：
- 行为：
- 验证：

## 检查清单
- [ ] build 通过
- [ ] 行为未改变
```

## 来源

- generated_by_hermes
"""

    # ══════════════════════════════════════════════════════════════
    # .harness/working-boundaries.md
    # ══════════════════════════════════════════════════════════════
    forbidden_extra = ""
    if is_react:
        forbidden_extra += "\n- 不允许修改 `src/main.tsx` 入口以外的 React 渲染逻辑"

    files[".harness/working-boundaries.md"] = f"""# Working Boundaries

## Allowed

- 修改 `src/components/`、`src/jsx-components/` 下的组件
- 修改 `src/App.tsx` 布局和路由
- 修改 `src/index.css` 全局样式
- 添加新组件到现有目录

## Requires Approval

- 修改 `vite.config.ts`
- 修改 `tailwind.config.js`
- 修改 `package.json` dependencies
- 修改 `index.html`

## Forbidden

- 不允许修改 `node_modules`
- 不允许修改 `dist/` 构建输出
- 不允许修改数据模型（无后端，但禁止破坏 state 结构）
- 不允许重写整个模块
{forbidden_extra}

## 来源

- generated_by_hermes
"""

    # ══════════════════════════════════════════════════════════════
    # docs/agents/triage-labels.md
    # ══════════════════════════════════════════════════════════════
    files["docs/agents/triage-labels.md"] = """# Triage Labels

## Issue 状态机

| Label | 含义 |
|-------|------|
| `needs-triage` | 还没有判断是否可执行 |
| `needs-info` | 信息不足，不能直接做 |
| `ready-for-agent` | 可以交给 Agent 执行 |
| `ready-for-human` | 需要人判断或验收 |
| `blocked` | 被外部条件阻塞 |
| `wontfix` | 明确不做 |

## 来源

- generated_by_hermes
"""

    # ══════════════════════════════════════════════════════════════
    # docs/agents/issue-tracker.md
    # ══════════════════════════════════════════════════════════════
    files["docs/agents/issue-tracker.md"] = f"""# Issue Tracker

## Gitea Issues

此项目使用 Gitea Issues 作为任务来源。

## 可交给 Agent 处理的 Issue 类型

- Bug fix：能定位到具体文件
- UI/前端改动：有明确的组件或样式目标
- 文档更新：已有内容参考
- 重构：不涉及架构变更

## 需要人先处理的 Issue

- 涉及 `vite.config.ts`、`tailwind.config.js` 修改
- 涉及 `package.json` dependencies 变更
- 架构决策类改动

## 验证命令

```bash
{build_cmd}
```""" + (f"""
```bash
{test_cmd}
```""" if test_cmd else "")

    files["docs/agents/issue-tracker.md"] += f"""

## 来源

- generated_by_hermes
"""

    return files

def write_harness_to_gitea(owner, repo, files, default_branch):
    """
    将生成的 harness 文件写入 Gitea repo。
    返回成功写入的文件列表。
    """
    written = []
    for path, content in files.items():
        # 先尝试 GET 获取 SHA（如果文件已存在）
        existing = _fetch_gitea_file(path, default_branch,
            f"{GITEA_BASE}/repos/{owner}/{repo}/contents")
        sha = None
        if existing:
            try:
                import base64
                data = json.loads(existing)
                sha = data.get("sha")
            except:
                pass

        # 写入
        import base64
        data = {
            "message": f"chore: bootstrap .harness/{path.split('/')[-1]}",
            "content": base64.b64encode(content.encode("utf-8")).decode("ascii"),
        }
        if sha:
            data["sha"] = sha

        r = subprocess.run(
            ["curl", "-s", "-X", "PUT",
             "-H", f"Authorization: token {GITEA_TOKEN}",
             "-H", "Content-Type: application/json",
             "-d", json.dumps(data),
             f"{GITEA_BASE}/repos/{owner}/{repo}/contents/{path}"],
            capture_output=True, text=True, timeout=30
        )
        try:
            resp = json.loads(r.stdout)
            if resp.get("content") or resp.get("commit"):
                written.append(path)
        except:
            pass
    return written


def write_harness_locally_and_push(local_path, files, commit_msg=None):
    """
    将 harness 文件写入本地项目目录，git add + commit + push。
    返回成功写入的文件列表。
    """
    import base64
    written = []
    for path, content in files.items():
        full_path = Path(local_path) / path
        full_path.parent.mkdir(parents=True, exist_ok=True)
        full_path.write_text(content, encoding="utf-8")
        written.append(path)

    if not written:
        return []

    # git fetch 更新 remote ref（避免 stale 导致的 force-with-lease 失败）
    subprocess.run(
        ["git", "-C", local_path, "fetch", "origin"],
        capture_output=True, text=True, timeout=30
    )
    # git add
    subprocess.run(
        ["git", "-C", local_path, "add"] + written,
        capture_output=True, text=True, timeout=30
    )
    # git status to see what changed
    status = subprocess.run(
        ["git", "-C", local_path, "status", "--porcelain"],
        capture_output=True, text=True, timeout=15
    )
    if not status.stdout.strip():
        print(f"  (no changes to commit)")
        return written

    # git commit
    msg = commit_msg or f"chore: bootstrap harness context ({len(written)} files)"
    subprocess.run(
        ["git", "-C", local_path, "commit", "-m", msg],
        capture_output=True, text=True, timeout=30
    )
    # git push
    result = subprocess.run(
        ["git", "-C", local_path, "push", "--force-with-lease"],
        capture_output=True, text=True, timeout=60
    )
    if result.returncode != 0:
        print(f"  git push failed: {result.stderr[:200]}")
    else:
        print(f"  git push OK")
    return written


def delete_old_format_files(owner, repo, default_branch):
    """
    删除旧格式残留文件：.harness/wiki/*、.harness/rules/*、.harness/config.json
    返回删除的文件列表。
    """
    deleted = []

    # 获取完整文件列表
    tree = gitea_get(f"/repos/{owner}/{repo}/git/trees/HEAD?recursive=1")
    if not isinstance(tree, dict) or "tree" not in tree:
        return deleted

    to_delete = []
    for item in tree["tree"]:
        path = item["path"]
        if (path.startswith(".harness/wiki/") or
            path.startswith(".harness/rules/") or
            path == ".harness/config.json"):
            to_delete.append(path)

    for path in to_delete:
        # 获取 SHA
        base = f"{GITEA_BASE}/repos/{owner}/{repo}/contents"
        r = subprocess.run(
            ["curl", "-s", "-H", f"Authorization: token {GITEA_TOKEN}",
             f"{base}/{path}?ref={default_branch}"],
            capture_output=True, text=True, timeout=15
        )
        sha = None
        try:
            data = json.loads(r.stdout)
            sha = data.get("sha")
        except:
            pass
        if not sha:
            continue

        # 删除
        data = {"message": f"chore: remove old harness format ({path})", "sha": sha}
        r = subprocess.run(
            ["curl", "-s", "-X", "DELETE",
             "-H", f"Authorization: token {GITEA_TOKEN}",
             "-H", "Content-Type: application/json",
             "-d", json.dumps(data),
             f"{GITEA_BASE}/repos/{owner}/{repo}/contents/{path}"],
            capture_output=True, text=True, timeout=30
        )
        try:
            resp = json.loads(r.stdout)
            if resp.get("commit") or resp.get("message") == "null":
                deleted.append(path)
        except:
            pass
    return deleted


# ── Intake 判断 ───────────────────────────────────────────
def check_intake(owner, repo, issue, project_ctx):
    """
    判断 Issue 是否可以进入 ready。
    返回 ("needs-info", questions) 或 ("ready", tasks_md_content, branch)
    """
    title = issue["title"].strip()
    body = (issue["body"] or "").strip()
    issue_num = issue["number"]

    vague_patterns = ["重构一下", "优化一下", "看看", "处理下", "搞一下", "改改", "看下"]
    is_vague = len(title) < 10 or any(p in title for p in vague_patterns)
    has_body = len(body) > 20

    if is_vague and not has_body:
        questions = [
            "具体是哪个文件/哪个功能？",
            "期望改成什么样？",
            "有什么验收标准？",
        ]
        return ("needs-info", questions)

    # 生成 tasks.md 内容
    s = slugify(title)
    branch = f"feat/issue-{issue_num}-{s}"

    # 构建 rules_block（从冷上下文的 docs/agents/ 加载）
    rules_list = []
    if project_ctx.get("global_rules"):
        rules_list = [f"~/.hermes/harness/rules/{n}" for n in project_ctx["global_rules"]]
    # 从冷上下文加载架构规则
    arch_doc = project_ctx.get("cold", {}).get("docs/agents/architecture.md")
    if arch_doc:
        rules_list.append(f"{owner}/{repo}/docs/agents/architecture.md")
    # 从温上下文加载 working-boundaries
    wb_doc = project_ctx.get("warm", {}).get("working-boundaries.md")
    if wb_doc:
        rules_list.append(f"{owner}/{repo}/.harness/working-boundaries.md")

    rules_block = "\n".join(f"- {r}" for r in rules_list) if rules_list else "- (未加载规则)"

    # 构建 context_block（从热上下文）
    hot = project_ctx.get("hot", {})
    context_files = []
    for fname, content in hot.items():
        if content:
            context_files.append(f"- {owner}/{repo}/{fname}")
    context_block = "\n".join(context_files) if context_files else "- (无热上下文)"

    tasks_content = f"""# Task: {title}

## 1. Issue Source

Issue: #{issue_num}
Title: {title}

## 2. Task Goal

{body if body else "(无详细描述，请根据标题推断目标，保持最小改动)"}

## 3. Context Used

{context_block}

## 4. Rules Loaded

{rules_block}

## 5. Facts

（从项目 wiki 和代码中补齐）

## 6. Assumptions

- 假设本次只改局部，不扩大范围

## 7. Missing / Need Human Confirmation

（如果存在阻塞执行的信息，本任务不能进入 ready）

## 8. Allowed Files

（根据 Issue 内容推断，范围尽量小）

## 9. Forbidden Scope

- 不允许修改数据模型
- 不允许修改 API 接口
- 不允许修改认证/权限逻辑
- 不允许重写整个模块
- 不允许新增架构

## 10. Concrete Tasks

1. 阅读相关代码，了解现有结构
2. 做最小必要改动
3. 运行验证命令确认构建通过

## 11. Acceptance Criteria

- 构建通过
- 只修改了任务范围内的文件
- 未改变现有功能行为

## 12. Verification Commands

```bash
{project_ctx['verification'][0]['command']}
```

## 13. Evaluator Checklist

- [ ] 只修改 Allowed Files
- [ ] 未触碰 Forbidden Scope
- [ ] 满足 Acceptance Criteria
- [ ] 构建通过
- [ ] 没有无关功能
- [ ] 没有删除现有功能
- [ ] 有风险说明

## 14. Required Output

执行完成后必须输出：
- 修改摘要
- 修改文件列表
- 验证命令结果
- 未验证内容
- 风险说明
"""
    return ("ready", tasks_content, branch)

# ── 调度 OpenCode ─────────────────────────────────────────
def dispatch_opencode(owner, repo, issue, tasks_content, branch, project_ctx):
    """调用 Paseo 调度 OpenCode"""
    issue_num = issue["number"]
    title = issue["title"]
    body = (issue["body"] or "").strip()
    work_dir = project_ctx["work_dir"]

    # 收集热上下文文件路径，供 OpenCode 参考
    hot = project_ctx.get("hot", {})
    context_refs = "\n".join(
        f"{k}" for k, v in hot.items() if v
    ) or "(热上下文无内容)"

    instruction = f"""## 任务：实现 Issue #{issue_num}

**需求标题**：{title}
**详细描述**：{body}

**项目路径**：{work_dir}

**操作要求**：
1. 阅读项目根目录的 AGENTS.md 和 CONTEXT-MAP.md 了解项目
```
{context_refs}
```
2. 阅读 .harness/commands.md 了解构建和验证命令
3. 阅读 .harness/task-workflow.md 了解任务工作流
4. 切新分支 `{branch}`
5. 按 tasks.md 要求实现改动
6. 运行验证命令 `{project_ctx['verification'][0]['command']}` 确认构建通过
7. 编译通过后 push 分支到 origin
8. **不要评论 Issue**，你没有 Gitea token

**约束**：
- 只修改 tasks.md 允许的文件
- 不修改禁止范围
- 完成后输出修改摘要和验证结果
"""

    r = subprocess.run(
        ["paseo", "run",
         f"[{repo} issue-{issue_num}] {title}",
         "--provider", "opencode",
         "--model", OPENCODE_MODEL,
         "--cwd", work_dir,
         "--detach",
         "--label", f"source=gitea-issue",
         "--label", f"issue={issue_num}"],
        input=instruction,
        capture_output=True, text=True, timeout=30
    )
    output = (r.stdout.strip() or r.stderr.strip()).split("\n")
    # 第一行是表头，第二行是数据行（列: AGENT ID, STATUS, PROVIDER, ...）
    data_line = output[1] if len(output) > 1 else ""
    agent_id = data_line.split()[0] if data_line.strip() else "unknown"
    return agent_id

# ── 主逻辑 ───────────────────────────────────────────────
def process_issue(owner, repo, issue, state, project_ctx):
    """处理单个 Issue"""
    issue_num = issue["number"]
    repo_state = state["processed"].get(repo, [])
    if issue_num in repo_state:
        return  # 已处理

    if str(issue_num) in state["claimed"]:
        return  # 正在处理

    labels = gitea_get_labels(owner, repo, issue_num)

    # 跳过已有明确状态 label 的
    skip_labels = [LABEL_NEEDS_INFO, LABEL_READY, LABEL_RUNNING, LABEL_DONE]
    if any(l in skip_labels for l in labels):
        return

    title = issue["title"]
    body = (issue["body"] or "").strip()
    print(f"[{repo}] Processing issue #{issue_num}: {title}")

    result = check_intake(owner, repo, issue, project_ctx)

    if result[0] == "needs-info":
        questions = result[1]
        gitea_post(
            f"/repos/{owner}/{repo}/issues/{issue_num}/comments",
            {"body": f"## Hermes Intake: 需要补充信息\n\n" + "\n".join(f"- {q}" for q in questions)}
        )
        gitea_post_label(owner, repo, issue_num, LABEL_NEEDS_INFO)
        print(f"  → needs-info")

    elif result[0] == "ready":
        tasks_content = result[1]
        branch = result[2]
        gitea_post_label(owner, repo, issue_num, LABEL_READY)
        agent_id = dispatch_opencode(owner, repo, issue, tasks_content, branch, project_ctx)
        state["claimed"][str(issue_num)] = {
            "repo": repo,
            "owner": owner,
            "branch": branch,
            "agent_id": agent_id,
            "tasks": tasks_content,
            "claimed_at": time.strftime("%Y-%m-%dT%H:%M:%SZ"),
        }
        gitea_post_label(owner, repo, issue_num, LABEL_RUNNING)
        print(f"  → ready, dispatched agent {agent_id}")

def check_completion(owner, repo, issue_num_str, info, state):
    """检查 claimed 任务是否完成"""
    issue_num = int(issue_num_str)
    repo = info["repo"]
    branch_prefix = f"feat/issue-{issue_num}-"

    branches = gitea_get(f"/repos/{owner}/{repo}/branches")
    branch_names = [b["name"] for b in branches] if isinstance(branches, list) else []

    pushed_branch = None
    for bn in branch_names:
        if bn.startswith(branch_prefix):
            pushed_branch = bn
            break

    if pushed_branch:
        gitea_post(
            f"/repos/{owner}/{repo}/issues/{issue_num}/comments",
            {"body": f"## ✅ Issue #{issue_num} 代码已完成\n\n**分支**：`{pushed_branch}`\n\n代码已推送，请人工验证后合并。"}
        )
        gitea_patch(
            f"/repos/{owner}/{repo}/issues/{issue_num}",
            {"state": "closed"}
        )
        gitea_post_label(owner, repo, issue_num, LABEL_DONE)
        if repo not in state["processed"]:
            state["processed"][repo] = []
        state["processed"][repo].append(issue_num)
        del state["claimed"][issue_num_str]
        print(f"[{repo}] Issue #{issue_num} completed, closed.")

# ── Harness Check（每次心跳必执行）─────────────────────────
def check_harness_quality(owner, repo, project_ctx):
    """
    Check 能力：验证项目 harness 上下文完整性。

    检查项：
      1. 热上下文（必读）：AGENTS.md、CONTEXT-MAP.md 是否存在且非空
      2. 温上下文（执行依赖）：commands.md、task-workflow.md
      3. 冷上下文（按需查）：至少存在 docs/agents/ 下任意一个文件
      4. 旧格式残留扣分项：.harness/wiki/、.harness/rules/、.harness/config.json

    返回 (passed, gaps, score, old_format_found)
      passed: bool
      gaps:   [str] — 缺失文件列表
      score:  int 0-10
      old_format_found: [str] — 残留的旧格式文件/目录
    """
    hot  = project_ctx.get("hot",  {})
    warm = project_ctx.get("warm", {})
    cold = project_ctx.get("cold", {})

    gaps = []
    old_format_found = []

    # 检测旧格式残留（通过 project_ctx 中的特殊标记）
    # write_harness_to_gitea 会在推送新格式后清理旧格式，
    # 如果旧格式仍存在说明清理失败或从未清理
    if project_ctx.get("_has_old_format"):
        old_format_found = project_ctx["_old_format_items"]

    for fname in ["AGENTS.md", "CONTEXT-MAP.md"]:
        if not hot.get(fname):
            gaps.append(f"hot/{fname}")

    for fname in ["commands.md", "task-workflow.md"]:
        if not warm.get(fname):
            gaps.append(f"warm/{fname}")

    has_cold = any(v for v in cold.values())
    if not has_cold:
        gaps.append("cold/docs/agents/* (all missing)")

    # 扣分：旧格式残留每个扣 1 分（最多扣 3）
    penalty = min(3, len(old_format_found))
    score   = max(0, 10 - len(gaps) * 2 - penalty)
    passed  = score >= 6
    return passed, gaps, score, old_format_found


def report_check_result(owner, repo, passed, gaps, score, old_format_found=None):
    """将 Check 结果评论到最新 Issue"""
    issues = gitea_get(f"/repos/{owner}/{repo}/issues?state=open&per_page=5")
    if not isinstance(issues, list) or not issues:
        return
    issue_num = issues[0]["number"]

    if passed:
        body = (
            f"## ✅ Harness Check 通过（{score}/10）\n\n"
            "项目 harness 上下文完整，可以处理 Issue。\n"
        )
    else:
        body = (
            f"## ⚠️ Harness Check 未通过（{score}/10）\n\n"
            "以下上下文文件缺失，暂时跳过 Issue 处理：\n\n"
            + "\n".join(f"- `{g}`" for g in gaps)
        )
        if old_format_found:
            body += (
                "\n\n以下旧格式残留需要清理：\n\n"
                + "\n".join(f"- `{f}`" for f in old_format_found)
                + "\n\n（这些文件会拖累 Check 评分）"
            )
        body += "\n\n请补充后再试。\n"
    gitea_post(f"/repos/{owner}/{repo}/issues/{issue_num}/comments", {"body": body})


def main():
    state = read_state()
    if "processed" not in state:
        state["processed"] = {}
    elif isinstance(state["processed"], list):
        state["processed"] = {}
    if "claimed" not in state:
        state["claimed"] = {}
    if "bootstrapped" not in state:
        state["bootstrapped"] = {}
    state["last_run"] = time.strftime("%Y-%m-%dT%H:%M:%SZ")

    repos = discover_repos()
    print(f"Found {len(repos)} repos")

    for repo_info in repos:
        owner = repo_info["owner"]
        repo = repo_info["name"]

        # 新格式检测：必须有 AGENTS.md 才算真正有 harness
        has_new_format = _fetch_gitea_file(
            "AGENTS.md", get_default_branch(owner, repo),
            f"{GITEA_BASE}/repos/{owner}/{repo}/contents"
        ) is not None

        if not has_new_format:
            # 没有新格式 → 需要生成（可能是从未 bootstrap，或旧格式）
            if state.get("bootstrapped", {}).get(repo):
                print(f"[{repo}] Old format detected, regenerating...")

            print(f"[{repo}] Generating harness context...")
            work_dir = infer_work_dir(owner, repo)
            if Path(work_dir).exists():
                default_branch = get_default_branch(owner, repo)
                scan_result = scan_local_project(work_dir)
                print(f"  scan: language={scan_result.get('language')}, "
                      f"pkg={scan_result.get('package_manager')}, "
                      f"modules={scan_result.get('module_dirs')}")
                files = generate_harness_files(owner, repo, scan_result, default_branch, local_path=work_dir)
                written = write_harness_locally_and_push(work_dir, files)
                if written:
                    print(f"  → bootstrap wrote {len(written)} files to local, pushed")
                    # 清理旧格式残留
                    deleted = delete_old_format_files(owner, repo, default_branch)
                    if deleted:
                        print(f"  → removed old format: {deleted}")
                    state.setdefault("bootstrapped", {})[repo] = True
                    # 评论 Issue 告知用户确认
                    issues = gitea_get(f"/repos/{owner}/{repo}/issues?state=open&per_page=5")
                    if isinstance(issues, list) and issues:
                        first_issue = issues[0]
                        gitea_post(
                            f"/repos/{owner}/{repo}/issues/{first_issue['number']}/comments",
                            {
                                "body": (
                                    "## 🔧 Project Harness Bootstrap\n\n"
                                    "新格式 harness 已生成（AGENTS.md + .harness/），请人工确认：\n\n"
                                    "- [ ] AGENTS.md: 项目描述是否准确？\n"
                                    "- [ ] CONTEXT-MAP.md: 上下文路由是否合理？\n"
                                    "- [ ] .harness/commands.md: 构建命令是否正确？\n\n"
                                    "确认后我会重新处理此 Issue。"
                                )
                            }
                        )
                    # 同一次 run 继续处理 Issue
                    has_harness = True
                else:
                    print(f"  → bootstrap failed to write files")
            else:
                print(f"[{repo}] No local path ({work_dir}), skipping bootstrap")
                continue

        else:
            # 有新格式 → 主动检查并清理旧格式残留
            print(f"[{repo}] Has new-format harness, checking for old format...")
            default_branch = get_default_branch(owner, repo)
            deleted = delete_old_format_files(owner, repo, default_branch)
            if deleted:
                print(f"  → removed old format: {deleted}")
            else:
                print(f"  → no old format found")

            # 本地是否已有 harness 文件？没有则从本地扫描重新生成并同步
            work_dir = infer_work_dir(owner, repo)
            local_agents = Path(work_dir) / "AGENTS.md"
            if not local_agents.exists():
                print(f"  → local harness missing, regenerating from local scan...")
                scan_result = scan_local_project(work_dir)
                files = generate_harness_files(owner, repo, scan_result, default_branch, local_path=work_dir)
                write_harness_locally_and_push(work_dir, files)
                print(f"  → local harness synced from scan")
            has_harness = True

        print(f"[{repo}] Has .harness/, loading context...")
        project_ctx = load_project_context(owner, repo)

        # Check 能力：验证 harness 上下文完整性
        passed, gaps, score, old_format_found = check_harness_quality(owner, repo, project_ctx)
        print(f"  [{repo}] Check: {'✅' if passed else '⚠️'} {score}/10"
              + (f" ⚠️ old_format={old_format_found}" if old_format_found else ""))
        if not passed:
            print(f"       gaps: {gaps}")
            report_check_result(owner, repo, passed, gaps, score, old_format_found)
            print(f"  [{repo}] Skipping issue processing (harness incomplete)")
            continue

        # 清理 stale claim：分支不存在 = OpenCode 失败
        stale = []
        for issue_num_str, info in list(state["claimed"].items()):
            if info.get("repo") != repo:
                continue
            branch_prefix = f"feat/issue-{issue_num_str}-"
            branches = gitea_get(f"/repos/{owner}/{repo}/branches")
            branch_names = [b["name"] for b in branches] if isinstance(branches, list) else []
            has_branch = any(b.startswith(branch_prefix) for b in branch_names)
            if not has_branch:
                stale.append(issue_num_str)
                print(f"  [{repo}] Stale claim #{issue_num_str} (no branch), removing")
        for issue_num_str in stale:
            del state["claimed"][issue_num_str]

        # 检查 claimed 任务是否完成
        for issue_num_str, info in list(state["claimed"].items()):
            if info.get("repo") == repo:
                check_completion(owner, repo, issue_num_str, info, state)

        # 处理新 Issue
        issues = gitea_get(f"/repos/{owner}/{repo}/issues?state=open&per_page=50")
        if isinstance(issues, dict) and "message" in issues:
            print(f"[{repo}] API error: {issues['message']}")
            continue

        repo_processed = set(state["processed"].get(repo, []))
        for issue in issues:
            if issue["number"] in repo_processed:
                continue
            try:
                process_issue(owner, repo, issue, state, project_ctx)
            except Exception as e:
                print(f"[{repo}] Error processing issue #{issue['number']}: {e}")

    write_state(state)
    print("Done.")

if __name__ == "__main__":
    main()
