import json
from datetime import date
from pathlib import Path

from backend.schemas.email_intelligence import (
    BusinessImpact,
    Department,
    EmailCategory,
    SenderType,
    Urgency,
)


FIXTURE_PATH = Path(__file__).parent / "fixtures" / "email_intelligence_cases.json"

REQUIRED_CASE_FIELDS = {
    "case_id",
    "description",
    "email",
    "expected",
}

REQUIRED_EXPECTED_FIELDS = {
    "category",
    "sender_type",
    "department",
    "urgency",
    "business_impact",
    "expected_action_count",
    "expected_deadlines",
    "date_entities_allowed",
}

VALID_ENUMS = {
    "category": {item.value for item in EmailCategory},
    "sender_type": {item.value for item in SenderType},
    "department": {item.value for item in Department},
    "urgency": {item.value for item in Urgency},
    "business_impact": {item.value for item in BusinessImpact},
}


def load_evaluation_cases():
    with FIXTURE_PATH.open("r", encoding="utf-8") as file:
        return json.load(file)


def test_dataset_contains_complete_cases():
    cases = load_evaluation_cases()

    assert isinstance(cases, list)
    assert len(cases) > 0

    for case in cases:
        assert isinstance(case, dict)
        assert set(case.keys()) == REQUIRED_CASE_FIELDS
        assert set(case["expected"].keys()) == REQUIRED_EXPECTED_FIELDS


def test_case_metadata_and_ids_are_valid():
    cases = load_evaluation_cases()

    case_ids = []

    for case in cases:
        assert isinstance(case["case_id"], str)
        assert case["case_id"].strip()

        assert isinstance(case["description"], str)
        assert case["description"].strip()

        assert isinstance(case["email"], str)
        assert case["email"].strip()

        case_ids.append(case["case_id"])

    assert len(case_ids) == len(set(case_ids))


def test_expected_results_have_valid_values():
    cases = load_evaluation_cases()

    for case in cases:
        expected = case["expected"]

        for field, valid_values in VALID_ENUMS.items():
            assert expected[field] in valid_values, (
                f"{case['case_id']}: invalid {field}: {expected[field]}"
            )

        action_count = expected["expected_action_count"]

        assert isinstance(action_count, int)
        assert not isinstance(action_count, bool)
        assert action_count >= 0

        deadlines = expected["expected_deadlines"]

        assert isinstance(deadlines, list)

        for deadline in deadlines:
            assert isinstance(deadline, str)

            parsed_date = date.fromisoformat(deadline)
            assert parsed_date.isoformat() == deadline

        assert isinstance(expected["date_entities_allowed"], bool)
