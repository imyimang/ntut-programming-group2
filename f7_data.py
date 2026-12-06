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
