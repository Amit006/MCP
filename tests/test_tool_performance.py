from scripts.demo_tool_performance import build_cases, error_of

from app.main import registry
from app.tools.filesystem import register_file_tools


def test_every_tool_has_a_valid_case(tmp_path):
    tools = {t["name"]: registry.get(t["name"]) for t in registry.list_tools()}
    tools |= {t.name: t for t in register_file_tools()}
    cases = build_cases(tmp_path, "user", "token")
    assert set(cases) == set(tools)
    for name, tool in tools.items():
        tool.input_schema.model_validate(cases[name](0)[0])


def test_failures_inside_a_200_response_are_detected():
    assert error_of({"error": "Neo4j unavailable"}) == "Neo4j unavailable"
    assert error_of({"success": False}) and error_of({"valid": False})
    assert error_of({"success": True, "content": "x"}) is None
    assert error_of({"word_count": 3}) is None
