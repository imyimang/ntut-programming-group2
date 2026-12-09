"""F7 optimal timetable search: scoring, exhaustive search and backtracking."""
from time import perf_counter

from config import DAY_NAMES_EN, DAYS, PERIODS
from f1_manager import get_remaining_seats
from f7_data import validate_f7_request

_DAY_LOOKUP = {name.lower(): index + 1 for index, name in enumerate(DAY_NAMES_EN)}


def _parse_day(token):
    text = str(token).strip()
    if text.isdigit():
        day = int(text)
        return day if day in DAYS else None
    return _DAY_LOOKUP.get(text.lower())


def _parse_period(token):
    period = str(token).strip().lower()
    return period if period in PERIODS else None


def parse_blocked_slots(blocked) -> set:
    """Parse blocked slots given as (day, period) pairs or 'Mon-1' strings."""
    result = set()
    for item in blocked or []:
        day = period = None
        if isinstance(item, (tuple, list)) and len(item) == 2:
            day = _parse_day(item[0])
            period = _parse_period(item[1])
        elif isinstance(item, str):
            text = item.strip()
            if "-" in text:
                left, right = text.split("-", 1)
            elif ":" in text:
                left, right = text.split(":", 1)
            else:
                continue
            day = _parse_day(left)
            period = _parse_period(right)
        if day is not None and period is not None:
            result.add((day, period))
    return result


def _normalize_slots(raw) -> set:
    slots = set()
    if not isinstance(raw, (list, tuple)):
        return slots
    for slot in raw:
        if isinstance(slot, (tuple, list)) and len(slot) == 2:
            day = _parse_day(slot[0])
            period = _parse_period(slot[1])
            if day is not None and period is not None:
                slots.add((day, period))
    return slots


def _course_info(courses_db, course_id):
    course = courses_db.get(course_id) if isinstance(courses_db, dict) else None
    if not isinstance(course, dict):
        return None
    return {
        "id": course_id,
        "credit": course.get("credit", 0),
        "slots": _normalize_slots(course.get("timeSlot", [])),
    }


def _is_full(courses_db, enrollments, course_id) -> bool:
    """F7 rule: a course with no remaining seats cannot be chosen.

    Reuses F1's seat count so F1 enrolment and F7 search share one
    definition of "full". enrollments=None means no enrolment data was
    given, so nothing is treated as full.
    """
    if enrollments is None:
        return False
    return get_remaining_seats(courses_db, enrollments, course_id) <= 0


def _gap_count(occupied, by_day) -> int:
    gaps = 0
    for indices in by_day.values():
        gaps += (max(indices) - min(indices) + 1) - len(set(indices))
    return gaps


def evaluate_schedule(course_ids, courses_db, preferences=None) -> dict:
    """Score a set of courses against F7 preference weights (lower is better)."""
    selected = sorted(set(course_ids))
    preferences = preferences or {}

    total_credit = 0
    occupied = set()
    for course_id in selected:
        info = _course_info(courses_db, course_id)
        if info is None:
            continue
        total_credit += info["credit"]
        occupied |= info["slots"]

    by_day = {}
    for day, period in occupied:
        by_day.setdefault(day, []).append(PERIODS.index(period))

    details = {
        "noMorning8am": sum(1 for _, period in occupied if period == "1"),
        "minimizeGaps": _gap_count(occupied, by_day),
        "minimizeCampusDays": len(by_day),
    }
    score = sum(float(preferences.get(key, 0)) * value
                for key, value in details.items())

    return {
        "selectedCourses": selected,
        "totalCredit": total_credit,
        "details": details,
        "score": score,
        "occupiedSlots": sorted(occupied, key=lambda s: (s[0], PERIODS.index(s[1]))),
    }


def _build_result(course_ids, courses_db, preferences, algorithm) -> dict:
    evaluation = evaluate_schedule(course_ids, courses_db, preferences)
    return {
        "feasible": True,
        "algorithm": algorithm,
        "selectedCourses": evaluation["selectedCourses"],
        "totalCredit": evaluation["totalCredit"],
        "score": evaluation["score"],
        "scoreDetails": evaluation["details"],
        "occupiedSlots": evaluation["occupiedSlots"],
        "reason": None,
    }


def _infeasible(reason, algorithm) -> dict:
    return {
        "feasible": False,
        "algorithm": algorithm,
        "selectedCourses": [],
        "totalCredit": 0,
        "score": None,
        "scoreDetails": {},
        "occupiedSlots": [],
        "reason": reason,
    }


def _is_better(candidate, best) -> bool:
    if best is None:
        return True
    if candidate["score"] != best["score"]:
        return candidate["score"] < best["score"]
    if candidate["totalCredit"] != best["totalCredit"]:
        return candidate["totalCredit"] > best["totalCredit"]
    return candidate["selectedCourses"] < best["selectedCourses"]


def _prepare(request, courses_db, algorithm, enrollments=None):
    valid, errors = validate_f7_request(request)
    if not valid:
        return None, _infeasible("Invalid request: " + "; ".join(errors), algorithm)

    min_credit = request["minCredit"]
    max_credit = request["maxCredit"]
    preferences = request.get("preferences", {})
    blocked = parse_blocked_slots(request.get("blockedSlots", []))
    required = list(dict.fromkeys(request.get("requiredCourses", [])))
    electives = list(dict.fromkeys(request.get("candidateElectives", [])))

    required_credit = 0
    required_slots = set()
    for course_id in required:
        info = _course_info(courses_db, course_id)
        if info is None:
            return None, _infeasible("Required course not found: " + course_id, algorithm)
        if _is_full(courses_db, enrollments, course_id):
            return None, _infeasible("Required course is full: " + course_id, algorithm)
        if info["slots"] & blocked:
            return None, _infeasible(
                "Required course uses a blocked slot: " + course_id, algorithm)
        if required_slots & info["slots"]:
            return None, _infeasible(
                "Required courses conflict with each other: " + course_id, algorithm)
        required_slots |= info["slots"]
        required_credit += info["credit"]

    if required_credit > max_credit:
        return None, _infeasible(
            "Required courses exceed max credit: " + str(required_credit), algorithm)

    elective_infos = []
    for course_id in electives:
        info = _course_info(courses_db, course_id)
        if info is not None and not _is_full(courses_db, enrollments, course_id):
            elective_infos.append(info)
    elective_infos.sort(key=lambda info: info["id"])

    context = {
        "minCredit": min_credit,
        "maxCredit": max_credit,
        "preferences": preferences,
        "blocked": blocked,
        "required": required,
        "requiredCredit": required_credit,
        "requiredSlots": required_slots,
        "electives": elective_infos,
    }
    return context, None


def _search_exhaustive(context, courses_db, algorithm) -> dict:
    electives = context["electives"]
    best = None
    evaluated = 0

    for mask in range(1 << len(electives)):
        selected = list(context["required"])
        occupied = set(context["requiredSlots"])
        credits = context["requiredCredit"]
        conflict = False

        for index, info in enumerate(electives):
            if mask >> index & 1:
                if occupied & info["slots"]:
                    conflict = True
                    break
                occupied |= info["slots"]
                credits += info["credit"]
                selected.append(info["id"])

        evaluated += 1
        if conflict or occupied & context["blocked"]:
            continue
        if credits < context["minCredit"] or credits > context["maxCredit"]:
            continue

        candidate = _build_result(
            selected, courses_db, context["preferences"], algorithm)
        if _is_better(candidate, best):
            best = candidate

    if best is None:
        return _infeasible("No feasible timetable satisfies the constraints", algorithm)
    best["evaluated"] = evaluated
    return best


def _search_backtracking(context, courses_db, algorithm) -> dict:
    electives = context["electives"]
    count = len(electives)
    remaining_credit = [0] * (count + 1)
    for index in range(count - 1, -1, -1):
        remaining_credit[index] = remaining_credit[index + 1] + electives[index]["credit"]

    best = None
    evaluated = 0

    def visit(index, selected, occupied, credits):
        nonlocal best, evaluated
        if credits + remaining_credit[index] < context["minCredit"]:
            return
        if index == count:
            evaluated += 1
            candidate = _build_result(
                selected, courses_db, context["preferences"], algorithm)
            if _is_better(candidate, best):
                best = candidate
            return

        visit(index + 1, selected, occupied, credits)

        info = electives[index]
        if credits + info["credit"] > context["maxCredit"]:
            return
        if info["slots"] & context["blocked"] or occupied & info["slots"]:
            return
        visit(index + 1, selected + [info["id"]],
              occupied | info["slots"], credits + info["credit"])

    visit(0, list(context["required"]), set(context["requiredSlots"]),
          context["requiredCredit"])

    if best is None:
        return _infeasible("No feasible timetable satisfies the constraints", algorithm)
    best["evaluated"] = evaluated
    return best


def _run_search(request, courses_db, algorithm, runner, enrollments=None) -> dict:
    context, failure = _prepare(request, courses_db, algorithm, enrollments)
    if failure is not None:
        failure["evaluated"] = 0
        return failure
    return runner(context, courses_db, algorithm)


def exhaustive_search(request, courses_db, enrollments=None) -> dict:
    """Enumerate every elective subset and return the best feasible timetable."""
    return _run_search(request, courses_db, "exhaustive", _search_exhaustive, enrollments)


def backtracking_search(request, courses_db, enrollments=None) -> dict:
    """Depth-first search with credit and conflict pruning."""
    return _run_search(request, courses_db, "backtracking", _search_backtracking, enrollments)


def search_optimal_schedule(request, courses_db, algorithm="backtracking",
                            enrollments=None) -> dict:
    if algorithm == "exhaustive":
        return exhaustive_search(request, courses_db, enrollments)
    if algorithm == "backtracking":
        return backtracking_search(request, courses_db, enrollments)
    raise ValueError("Unknown algorithm: " + repr(algorithm))


def _same_outcome(first, second) -> bool:
    return (
        first["feasible"] == second["feasible"]
        and first["selectedCourses"] == second["selectedCourses"]
        and first["score"] == second["score"]
        and first["totalCredit"] == second["totalCredit"]
    )


def compare_algorithms(request, courses_db) -> dict:
    """Run both algorithms on the same input and report whether they agree."""
    exhaustive = exhaustive_search(request, courses_db)
    backtracking = backtracking_search(request, courses_db)
    return {
        "exhaustive": exhaustive,
        "backtracking": backtracking,
        "sameResult": _same_outcome(exhaustive, backtracking),
    }


def _timed(runner, request, courses_db):
    start = perf_counter()
    result = runner(request, courses_db)
    return result, perf_counter() - start


def run_performance_experiment(cases, repeat=1) -> list:
    """Time exhaustive vs backtracking search across the given cases."""
    rounds = max(1, repeat)
    rows = []
    for case in cases:
        request = case.get("request", {})
        courses_db = case.get("courses", {})
        exhaustive = backtracking = None
        exhaustive_time = backtracking_time = 0.0

        for _ in range(rounds):
            exhaustive, elapsed = _timed(exhaustive_search, request, courses_db)
            exhaustive_time += elapsed
            backtracking, elapsed = _timed(backtracking_search, request, courses_db)
            backtracking_time += elapsed

        rows.append({
            "name": case.get("name", ""),
            "electiveCount": len(request.get("candidateElectives", [])),
            "exhaustiveSeconds": exhaustive_time / rounds,
            "backtrackingSeconds": backtracking_time / rounds,
            "exhaustiveEvaluated": exhaustive.get("evaluated", 0),
            "backtrackingEvaluated": backtracking.get("evaluated", 0),
            "sameResult": _same_outcome(exhaustive, backtracking),
            "feasible": exhaustive["feasible"],
            "bestScore": exhaustive["score"],
            "bestCourses": exhaustive["selectedCourses"],
        })
    return rows
