"""离线核对 Studio 路线、断点与当前源码，不导入业务模块或执行 Watch。"""

import ast
import json
import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
LEARNING = ROOT / "docs" / "learning"
HTML = (LEARNING / "eduagent_studio.html").read_text(encoding="utf-8")
ROUTES = json.loads(re.search(r'<script [^>]*id="studio-data"[^>]*>(.*?)</script>', HTML, re.S)[1])


def test_studio_routes_and_cli():
    script = ast.parse((LEARNING / "debug_eduagent.py").read_text(encoding="utf-8"))
    choices = next(
        node.value for node in ast.walk(script) if isinstance(node, ast.Assign)
        and any(isinstance(t, ast.Name) and t.id == "cases" for t in node.targets)
    )
    cases = {item.value for item in choices.elts}
    ids = {r["id"] for r in ROUTES}
    assert len(ids) == len(ROUTES)
    # 另有只运行脚本的对照练习，如 demo，不要求它们各自有一张流程图。
    assert ids | {p for r in ROUTES for p in r["altParams"]} == cases
    for route in ROUTES:
        assert route["param"] == route["id"]
        assert route["to"] in ids, route["id"]


@pytest.mark.parametrize("route", ROUTES, ids=lambda route: route["id"])
def test_studio_steps(route):
    phases = route["phases"]
    assert len({p["id"] for p in phases}) == len(phases)
    assert phases and all(p["steps"] for p in phases)
    steps = [s for p in phases for s in p["steps"]]
    assert [s["num"] for s in steps] == list(range(1, route["totalSteps"] + 1))
    anchors = [str(s["progressKey"] if s.get("progressKey") is not None else s["num"]) for s in steps]
    assert len(set(anchors)) == len(steps)
    assert all(re.fullmatch(r"[\w-]+", anchor) for anchor in anchors)

    flow = {}
    for step in steps:
        flow.setdefault(step["flowNode"], []).append(step["num"])
    assert flow == route["flowSteps"]
    if "nodes" in route:
        assert set(route["nodes"]) == set(flow)


@pytest.mark.parametrize("route", ROUTES, ids=lambda route: route["id"])
def test_studio_source_and_expressions(route):
    sources = {}
    for phase in route["phases"]:
        for step in phase["steps"]:
            path = (ROOT / step["path"]).resolve()
            assert path.is_relative_to(ROOT) and path.suffix == ".py"
            if path not in sources:
                sources[path] = path.read_text(encoding="utf-8").splitlines()
            location = f"{route['id']} #{step['num']} {step['path']}:{step['line']}"
            assert step["line"] in dict(step["code"]), location
            for line, text in step["code"]:
                assert 1 <= line <= len(sources[path]), location
                assert sources[path][line - 1] == text, f"{location} 附近第 {line} 行"
            if not step.get("static"):
                target = sources[path][step["line"] - 1].strip()
                assert target and not target.startswith("#"), location
                ast.parse(step["watch"], filename=location, mode="eval")
            if step.get("condition"):
                ast.parse(step["condition"], filename=location, mode="eval")
