"""问答图、规则和简历数据结构的自测，不调用外部服务。"""

import pytest
from langchain_core.messages import AIMessage, HumanMessage, SystemMessage
from pydantic import ValidationError

from backend.agents.qa import nodes as qa
from backend.agents.qa.graph import build_qa_graph
from backend.agents.resume.prompts import DIMENSION_REVIEW_PROMPTS, EXTRACT_STRUCTURED_PROMPT
from backend.agents.resume.state import EducationItem, IssueItem, IssueList, ProjectItem, ResumeStructured


def test_qa_graph_nodes():
    graph = build_qa_graph().get_graph()
    assert set(graph.nodes) - {"__start__", "__end__"} == {
        "classify_query", "hyde_generate", "multi_query_rewrite", "retrieve", "generate_rag",
        "web_search", "generate_direct", "generate_general", "enqueue_pending", "save_memory",
    }


def test_qa_history_and_system_prompt():
    history = [
        SystemMessage(content="你是一个专家"),
        HumanMessage(content="你是谁"),
        AIMessage(content="我叫张三"),
    ]
    assert qa._format_history_for_prompt(history) == "学员：你是谁\nAI：我叫张三..."
    prompt = qa._build_system_content("已学习梯度计算")
    assert "【当前时间】" in prompt
    assert "已学习梯度计算" in prompt


def test_qa_query_rules():
    assert qa._extract_query_and_web_flag("什么是AI, 如果不知道可以联网搜索") == ("什么是AI", True)
    assert qa._rule_classify_general("你好")
    assert qa._rule_classify_specialized("AI课程怎么样")
    assert qa._fast_rag_strategy("全面的帮我概括下") == "BROAD"


def test_resume_prompt_fields():
    text = "张三，后端开发，熟悉 Spring Boot"
    assert text in EXTRACT_STRUCTURED_PROMPT.format(resume_text=text)
    assert len(DIMENSION_REVIEW_PROMPTS) == 6
    fields = dict(focus="项目是否有量化数据", structured_summary="姓名：张三", resume_text=text)
    for key, template in DIMENSION_REVIEW_PROMPTS.items():
        prompt = template.format(**fields)
        assert all(value in prompt for value in fields.values()), key
    assert "90-100" in DIMENSION_REVIEW_PROMPTS["project_depth"]


def test_resume_structured_fields():
    resume = ResumeStructured(
        name="张三",
        target_position="后端开发",
        education=[EducationItem(school="某大学", major="计算机", degree="本科", duration="2020.09-2024.06")],
        skills_list=["Java", "Spring Boot", "MySQL"],
        projects=[ProjectItem(
            name="电商系统", role="后端", duration="2023.06-2023.12",
            tech_stack=["Spring Boot", "Redis"], description="做了下单与库存",
        )],
    )
    data = resume.model_dump()
    assert data["education"][0]["major"] == "计算机"
    assert data["projects"][0]["tech_stack"] == ["Spring Boot", "Redis"]
    issues = IssueList(items=[IssueItem(
        priority="high", dimension="项目深度", description="项目描述空洞",
        location="项目-电商-第2句", suggestion="补充技术难点",
    )])
    assert issues.items[0].priority == "high"


def test_education_requires_major_degree_and_duration():
    with pytest.raises(ValidationError) as error:
        EducationItem(school="只有学校")
    missing = {item["loc"][0] for item in error.value.errors() if item["type"] == "missing"}
    assert missing == {"major", "degree", "duration"}
