import json
import os


def validate_f7_request(request: dict) -> tuple[bool, list]:
    """Validate F7 optimal schedule search constraints and preference weights."""
    errors = []
    if not isinstance(request, dict):
        return False, ["Request must be a dictionary"]

    min_credit = request.get("minCredit", 0)
    max_credit = request.get("maxCredit", 0)
    if type(min_credit) is not int or type(max_credit) is not int or min_credit < 0 or min_credit > max_credit:
        errors.append("Invalid credit range: minCredit must be <= maxCredit")

    required = set(request.get("requiredCourses", []))
    electives = set(request.get("candidateElectives", []))
    if required & electives:
        errors.append("Required courses and candidate electives cannot overlap")

    prefs = request.get("preferences", {})
    if not isinstance(prefs, dict) or any(
        not isinstance(w, (int, float)) or isinstance(w, bool) or w < 0
        for w in prefs.values()
    ):
        errors.append("Preference weights must be non-negative numbers")

    return len(errors) == 0, errors


def save_f7_preferences(student_id: str, preferences: dict, filepath: str = "f7_preferences.json") -> bool:
    """Validate and persist student F7 preference weights to a JSON file."""
    is_valid, _ = validate_f7_request({"preferences": preferences})
    if not student_id or not is_valid:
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
