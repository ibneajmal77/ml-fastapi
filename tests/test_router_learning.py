from app.router_learning import extract_features


def test_extract_features_marks_tool_tokens():
    features = extract_features("Search the CRM and draft an email", use_tools=True)
    assert features["contains_crm"] == 1.0
    assert features["contains_email"] == 1.0
    assert features["use_tools"] == 1.0
