"""从页面请求追到后端和页面回显。只解析源码和表达式，不运行应用或 Watch。"""

import ast
import dis
import json
import re
import shutil
import subprocess
import xml.etree.ElementTree as ET
from functools import cache
from pathlib import Path
from types import CodeType

import pytest

ROOT = Path(__file__).resolve().parents[1]
LEARNING = ROOT / "docs" / "learning"
HTML = (LEARNING / "eduagent_studio.html").read_text(encoding="utf-8")
ROUTES = json.loads(re.search(r'<script [^>]*id="studio-data"[^>]*>(.*?)</script>', HTML, re.S)[1])

# 页面对应的请求行、接口路径和 FastAPI 入口
ENTRY_POINTS = {
    "/chat": ("views/UnifiedChatView.vue", 219, "/chat/stream", "unified_chat.py"),
    "/qa": ("views/qa/QAChatView.vue", 233, "/qa/chat/stream", "qa.py"),
    "/resume": ("api/resume.ts", 54, "/resume/upload", "resume.py"),
    "/exam": ("api/exam.ts", 101, "/exam/submit", "exam.py"),
    "/interview": ("api/interview.ts", 80, "/interview/sessions", "interview.py"),
}


def steps_of(route):
    return [s for phase in route["phases"] for s in phase["steps"]]


def test_studio_navigation():
    ids = {r["id"] for r in ROUTES}
    assert len(ids) == len(ROUTES) == 33
    assert {r["page"] for r in ROUTES} == set(ENTRY_POINTS)
    for route in ROUTES:
        assert route["section"] in {"intent", "agents", "topics"}
        assert not {"param", "altParams"}.intersection(route)
        assert re.search(r"[\u4e00-\u9fff]", route["launch"]), route["id"]
        assert isinstance(route["related"], list)
        assert set(route["related"]) <= ids - {route["id"]}, route["id"]
        assert route["to"] in ids, route["id"]


def test_studio_entry_points_and_exports():
    for name, view in (("eduagent.html", "flow"), ("eduagent_debug_mindmap.html", "mind")):
        assert f"eduagent_studio.html?view={view}" in (LEARNING / name).read_text(encoding="utf-8")
    opml = ET.parse(LEARNING / "eduagent.opml").getroot()
    assert opml.tag == "opml"
    exported = {o.get("text"): o for o in opml.findall("./body/outline/outline/outline")}
    assert len(exported) == len(ROUTES)
    for route in ROUTES:
        title = f"{route['name']} · {route['page']}"
        texts = [o.get("text") for o in exported[title].iter("outline")]
        assert route["launch"] in texts and route["api"] in texts, title
        exported_steps = [text for text in texts if re.match(r"^#\d+ ", text)]
        assert exported_steps == [
            f"#{s['num']} {s['label']} · {s['path']}:{s['line']}" for s in steps_of(route)
        ], title


def test_learning_material_uses_application_sources():
    assert not list(LEARNING.glob("*_lab.py"))
    assert not list(LEARNING.glob("debug_*.py"))
    stale = re.compile(r"\b(?:\w+_lab|debug_\w+)\.py\b|\b(?:ASGITransport|FakeListChatModel)\b")
    for path in LEARNING.iterdir():
        if path.suffix in {".html", ".md", ".opml"}:
            assert not stale.search(path.read_text(encoding="utf-8")), path


@cache
def post_handler_lines(module, suffix):
    # 以实际注册的处理函数范围为准，包含其中定义的 SSE 生成器。
    tree = ast.parse((ROOT / module).read_text(encoding="utf-8"))
    for func in tree.body:
        if not isinstance(func, ast.AsyncFunctionDef):
            continue
        for dec in func.decorator_list:
            if (isinstance(dec, ast.Call) and isinstance(dec.func, ast.Attribute)
                    and dec.func.attr == "post" and dec.args
                    and isinstance(dec.args[0], ast.Constant) and dec.args[0].value == suffix):
                return range(func.lineno, func.end_lineno + 1)
    pytest.fail(f"{module} 中未找到 POST {suffix}")


@pytest.mark.parametrize("route", ROUTES, ids=lambda route: route["id"])
def test_studio_request_and_response(route):
    steps = steps_of(route)
    first, last = steps[0], steps[-1]
    source, line, endpoint, module = ENTRY_POINTS[route["page"]]
    assert (first["path"], first["line"]) == (f"frontend/src/{source}", line)
    assert not first.get("static") and not last.get("static")
    lines = (ROOT / first["path"]).read_text(encoding="utf-8").splitlines()
    assert endpoint in lines[line - 1]
    if source.endswith(".vue"):
        assert "fetch(" in lines[line - 1] and "method: 'POST'" in lines[line]
    else:
        assert "client.post" in lines[line - 1]
    backend = f"backend/api/v1/{module}"
    handler = post_handler_lines(backend, endpoint.removeprefix(route["page"]))
    assert any(s["path"] == backend and s["line"] in handler and not s.get("static") for s in steps[1:-1])
    assert last["path"].startswith("frontend/src/views/") and last["path"].endswith(".vue")
    if route["id"] == "index":
        assert route["page"] == "/qa"


@pytest.mark.parametrize("route", ROUTES, ids=lambda route: route["id"])
def test_post_matching_and_dependency_order(route):
    """注册和参数声明可供阅读。运行时先解析依赖，再调用处理函数。"""
    steps = steps_of(route)
    _, _, endpoint, module = ENTRY_POINTS[route["page"]]
    path = f"backend/api/v1/{module}"
    suffix = endpoint.removeprefix(route["page"])
    handler = post_handler_lines(path, suffix)
    first_call = next(i for i, s in enumerate(steps)
                      if s["path"] == path and s["line"] in handler and not s.get("static"))
    before = steps[:first_call]
    assert steps[0]["subtitle"] == "POST /api/v1" + endpoint
    assert [s["trace"] for s in before if s.get("trace")] == [
        "match", "depends", "bearer", "inject", "validate",
    ]
    match, depends, bearer, schema = [s for s in before if s.get("static")]
    assert match["path"] == depends["path"] == schema["path"] == path
    assert match["endpoint"] == "/api/v1" + endpoint
    assert f'@router.post("{suffix}"' in dict(match["code"])[match["line"]]
    assert "Depends(get_current_user)" in dict(depends["code"])[depends["line"]]
    assert "Depends(bearer_scheme)" in dict(bearer["code"])[bearer["line"]]
    assert [s["line"] for s in before if s["path"] == "backend/dependencies.py"
            and not s.get("static")] == [54, 59, 69]
    if route["page"] == "/chat":
        assert [s["line"] for s in steps[first_call:first_call + 3]] == [298, 379, 300]


def test_greeting_stops_before_model_routing():
    route = next(r for r in ROUTES if r["id"] == "intent_rule")
    assert route["page"] == "/chat"
    chat = [s for s in steps_of(route) if s["path"] == "backend/api/v1/unified_chat.py"]
    assert any(s["fn"] == "_pre_filter()" for s in chat)
    assert not any(s["fn"] == "_llm_route()" for s in chat)
    targets = "\n".join(dict(s["code"])[s["line"]] for s in chat)
    assert re.findall(r'"type":\s*"(\w+)"', targets) == ["token", "done"]


def test_routing_walkthrough_follows_status_to_the_card():
    for route in ROUTES:
        if route["section"] != "intent":
            continue
        steps = steps_of(route)
        cards = [s for s in steps if s["path"].endswith("/RoutingDecisionCard.vue")]
        if not any(s["fn"] == "_llm_route()" for s in steps):
            assert not cards
            continue
        assert any("decision.fallback_used" in s["watch"] for s in steps if s["path"].endswith(".py"))
        assert any("evt.fallback_used" in s["watch"] for s in steps)
        assert len(cards) == 1 and "execution_mode" in cards[0]["watch"]
        assert "decision.confidence" not in json.dumps(route)


@pytest.mark.parametrize("route", ROUTES, ids=lambda route: route["id"])
def test_studio_steps(route):
    phases = route["phases"]
    assert len({p["id"] for p in phases}) == len(phases)
    assert phases and all(p["steps"] for p in phases)
    steps = steps_of(route)
    assert [s["num"] for s in steps] == list(range(1, route["totalSteps"] + 1))
    anchors = [str(s["progressKey"] if s.get("progressKey") is not None else s["num"]) for s in steps]
    assert len(set(anchors)) == len(steps)
    assert all(re.fullmatch(r"[\w-]+", anchor) for anchor in anchors)

    flow = {}
    for step in steps:
        flow.setdefault(step["flowNode"], []).append(step["num"])
    assert flow == route["flowSteps"]
    # 流程图按节点插入顺序连线，阶段选择器依赖每个阶段都有独立入口。
    assert list(route["nodes"]) == list(flow)
    assert all(nums == list(range(nums[0], nums[-1] + 1)) for nums in flow.values())
    for phase in phases:
        first = phase["steps"][0]
        assert flow[first["flowNode"]][0] == first["num"]
    assert all(title.strip() for title in route["nodes"].values())


@cache
def executable_lines(path):
    # 包含异步生成器和嵌套函数中的断点。编译源码不会导入后端依赖。
    pending = [compile(path.read_text(encoding="utf-8"), str(path), "exec")]
    lines = set()
    while pending:
        code = pending.pop()
        lines.update(line for _, line in dis.findlinestarts(code))
        pending.extend(c for c in code.co_consts if isinstance(c, CodeType))
    return lines


@pytest.mark.parametrize("route", ROUTES, ids=lambda route: route["id"])
def test_studio_source_and_expressions(route):
    sources = {}
    for phase in route["phases"]:
        for step in phase["steps"]:
            path = (ROOT / step["path"]).resolve()
            python = path.is_relative_to(ROOT / "backend") and path.suffix == ".py"
            browser = path.is_relative_to(ROOT / "frontend" / "src") and path.suffix in {".vue", ".ts"}
            assert python or browser, step["path"]
            if path not in sources:
                sources[path] = path.read_text(encoding="utf-8").splitlines()
            location = f"{route['id']} #{step['num']} {step['path']}:{step['line']}"
            assert step["line"] in dict(step["code"]), location
            for line, text in step["code"]:
                assert 1 <= line <= len(sources[path]), location
                assert sources[path][line - 1] == text, f"{location} 附近第 {line} 行"
            if not step.get("static"):
                target = sources[path][step["line"] - 1].strip()
                assert target and not target.startswith(("#", "//", "<!--")), location
                assert step["watch"].strip(), location
                if python:
                    assert step["line"] in executable_lines(path), location
                    ast.parse(step["watch"], filename=location, mode="eval")
            if python and step.get("condition"):
                ast.parse(step["condition"], filename=location, mode="eval")


@pytest.mark.skipif(not shutil.which("node"), reason="前端表达式语法检查需要 Node.js")
def test_studio_browser_expressions():
    expressions = []
    for route in ROUTES:
        for step in steps_of(route):
            if not step["path"].startswith("frontend/") or step.get("static"):
                continue
            for field in ("watch", "condition"):
                if step.get(field):
                    expressions.append(f"// {route['id']} #{step['num']} {field}\nvoid ({step[field]});")
    result = subprocess.run(
        ["node", "--check"], input="\n".join(expressions), capture_output=True, text=True
    )
    assert result.returncode == 0, result.stderr
