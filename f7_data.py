import json
import os


def validate_credit_range(min_credit, max_credit) -> list:
    """學分上下限須為正整數，且最低學分不得大於最高學分。"""
    if (type(min_credit) is not int or type(max_credit) is not int
            or min_credit < 1 or min_credit > max_credit):
        return ["Invalid credit range: minCredit must be <= maxCredit"]
    return []


def validate_preferences(prefs) -> list:
    """偏好權重須為非負實數（排除 bool）。"""
    if not isinstance(prefs, dict) or any(
        not isinstance(w, (int, float)) or isinstance(w, bool) or w < 0
        for w in prefs.values()
    ):
        return ["Preference weights must be non-negative numbers"]
    return []


def validate_f7_request(request: dict) -> tuple[bool, list]:
    """Validate F7 optimal schedule search constraints and preference weights."""
    if not isinstance(request, dict):
        return False, ["Request must be a dictionary"]

    errors = []
    errors += validate_credit_range(request.get("minCredit", 0),
                                    request.get("maxCredit", 0))

    required = set(request.get("requiredCourses", []))
    electives = set(request.get("candidateElectives", []))
    if required & electives:
        errors.append("Required courses and candidate electives cannot overlap")

    errors += validate_preferences(request.get("preferences", {}))

    return len(errors) == 0, errors


def save_f7_preferences(student_id: str, preferences: dict, filepath: str = "f7_preferences.json") -> bool:
    """Validate and persist student F7 preference weights to a JSON file."""
    if not student_id or validate_preferences(preferences):
        raise ValueError("Invalid student_id or preference weights")

    records = load_f7_preferences(filepath)
    records[student_id] = preferences
    with open(filepath, "w", encoding="utf-8") as f:
        json.dump(records, f, ensure_ascii=False, indent=2)
    return True


def load_f7_preferences(filepath: str = "f7_preferences.json") -> dict:
    """Load persisted student F7 preference weights from a JSON file."""
    if not os.path.exists(filepath):
        return {}
    with open(filepath, "r", encoding="utf-8") as f:
        return json.load(f)
