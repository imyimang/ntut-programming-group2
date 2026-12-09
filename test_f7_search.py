import unittest

from f7_search import (
    backtracking_search,
    compare_algorithms,
    evaluate_schedule,
    exhaustive_search,
    parse_blocked_slots,
    run_performance_experiment,
    search_optimal_schedule,
)


def course(cid, credit, slots):
    return {
        "id": cid,
        "name": cid,
        "credit": credit,
        "isRequired": False,
        "teacherName": "T",
        "maxStudentCount": 50,
        "classroom": "R1",
        "timeSlot": list(slots),
    }


def build_courses():
    return {
        "REQ": course("REQ", 3, [(1, "1"), (1, "2")]),
        "R2": course("R2", 3, [(1, "2"), (1, "3")]),
        "A": course("A", 3, [(2, "3"), (2, "4")]),
        "B": course("B", 3, [(2, "6"), (2, "7")]),
        "C": course("C", 3, [(3, "3"), (3, "4")]),
        "D": course("D", 3, [(2, "4"), (2, "5")]),
        "E0": course("E0", 3, [(2, "1"), (2, "2")]),
        "E5": course("E5", 2, [(2, "3"), (2, "5")]),
    }


def build_pool(size):
    courses = {"REQ": course("REQ", 3, [(1, "1"), (1, "2")])}
    for i in range(size):
        day = 2 + (i % 5)
        period = str((i % 9) + 1)
        courses["E" + str(i)] = course("E" + str(i), 3, [(day, period)])
    return courses


def base_request():
    return {
        "studentId": "S001",
        "requiredCourses": ["REQ"],
        "candidateElectives": ["A", "B", "C", "D"],
        "minCredit": 9,
        "maxCredit": 12,
        "blockedSlots": [],
        "preferences": {
            "noMorning8am": 1,
            "minimizeGaps": 1,
            "minimizeCampusDays": 10,
        },
    }


class TestBlockedSlots(unittest.TestCase):
    def test_parse_day_name_and_tuple(self):
        slots = parse_blocked_slots(["Mon-1", (2, "3"), "Fri-8"])
        self.assertEqual(slots, {(1, "1"), (2, "3"), (5, "8")})

    def test_invalid_entries_are_ignored(self):
        self.assertEqual(parse_blocked_slots(["bad", (9, "1"), "X-1"]), set())


class TestScoring(unittest.TestCase):
    def setUp(self):
        self.courses = build_courses()

    def test_counts_morning_gaps_and_campus_days(self):
        result = evaluate_schedule(["REQ", "E0"], self.courses, {
            "noMorning8am": 1, "minimizeGaps": 1, "minimizeCampusDays": 1})
        self.assertEqual(result["totalCredit"], 6)
        self.assertEqual(result["details"]["noMorning8am"], 2)
        self.assertEqual(result["details"]["minimizeGaps"], 0)
        self.assertEqual(result["details"]["minimizeCampusDays"], 2)
        self.assertEqual(result["score"], 4)

    def test_gap_detection_counts_idle_periods_between_classes(self):
        result = evaluate_schedule(["E5"], self.courses, {
            "noMorning8am": 0, "minimizeGaps": 1, "minimizeCampusDays": 0})
        self.assertEqual(result["details"]["minimizeGaps"], 1)
        self.assertEqual(result["score"], 1)

    def test_missing_preference_weight_defaults_to_zero(self):
        result = evaluate_schedule(["REQ", "E0"], self.courses,
                                   {"minimizeCampusDays": 1})
        self.assertEqual(result["score"], 2)


class TestSearch(unittest.TestCase):
    def setUp(self):
        self.courses = build_courses()
        self.request = base_request()

    def test_required_courses_and_credit_range_are_respected(self):
        result = exhaustive_search(self.request, self.courses)
        self.assertTrue(result["feasible"])
        self.assertIn("REQ", result["selectedCourses"])
        self.assertGreaterEqual(result["totalCredit"], 9)
        self.assertLessEqual(result["totalCredit"], 12)

    def test_conflicting_electives_are_not_selected_together(self):
        result = exhaustive_search(self.request, self.courses)
        self.assertFalse({"A", "D"} <= set(result["selectedCourses"]))

    def test_preference_drives_optimal_choice(self):
        result = exhaustive_search(self.request, self.courses)
        self.assertEqual(result["selectedCourses"], ["B", "D", "REQ"])

    def test_backtracking_matches_exhaustive(self):
        ex = exhaustive_search(self.request, self.courses)
        bt = backtracking_search(self.request, self.courses)
        self.assertEqual(ex["feasible"], bt["feasible"])
        self.assertEqual(ex["selectedCourses"], bt["selectedCourses"])
        self.assertEqual(ex["score"], bt["score"])
        self.assertEqual(ex["totalCredit"], bt["totalCredit"])

    def test_blocked_slot_excludes_course(self):
        request = dict(self.request)
        request["blockedSlots"] = ["Tue-3"]
        result = exhaustive_search(request, self.courses)
        self.assertTrue(result["feasible"])
        self.assertNotIn("A", result["selectedCourses"])

    def test_blocked_required_course_is_infeasible(self):
        request = dict(self.request)
        request["blockedSlots"] = ["Mon-1"]
        result = backtracking_search(request, self.courses)
        self.assertFalse(result["feasible"])

    def test_conflicting_required_courses_are_infeasible(self):
        request = dict(self.request)
        request["requiredCourses"] = ["REQ", "R2"]
        result = search_optimal_schedule(request, self.courses)
        self.assertFalse(result["feasible"])

    def test_insufficient_credits_are_infeasible(self):
        request = dict(self.request)
        request["candidateElectives"] = ["A"]
        request["minCredit"] = 12
        request["maxCredit"] = 12
        result = search_optimal_schedule(request, self.courses)
        self.assertFalse(result["feasible"])

    def test_required_credits_over_max_is_infeasible(self):
        request = dict(self.request)
        request["requiredCourses"] = ["REQ", "A"]
        request["candidateElectives"] = ["B"]
        request["minCredit"] = 1
        request["maxCredit"] = 5
        result = search_optimal_schedule(request, self.courses)
        self.assertFalse(result["feasible"])

    def test_invalid_request_is_infeasible(self):
        result = search_optimal_schedule(
            {"minCredit": 10, "maxCredit": 5}, self.courses)
        self.assertFalse(result["feasible"])

    def test_unknown_algorithm_raises_value_error(self):
        with self.assertRaises(ValueError):
            search_optimal_schedule(self.request, self.courses, algorithm="astar")

    def test_compare_algorithms_reports_same_result(self):
        report = compare_algorithms(self.request, self.courses)
        self.assertTrue(report["sameResult"])
        self.assertEqual(
            report["exhaustive"]["selectedCourses"],
            report["backtracking"]["selectedCourses"],
        )


def enrolled(course_id, count, status="ENROLLED"):
    """Build `count` F1-style enrollment records for one course."""
    return [{"student_id": "X" + str(i), "course_id": course_id, "status": status}
            for i in range(count)]


class TestFullCourseExclusion(unittest.TestCase):
    """F7 必要條件：不得選擇額滿課程 (TDD, Week 10)."""

    def setUp(self):
        self.courses = build_courses()
        self.request = base_request()
        # Without enrollments the best timetable is ["B", "D", "REQ"].
        self.courses["D"]["maxStudentCount"] = 2

    def test_full_elective_is_not_selected(self):
        enrollments = enrolled("D", 2)
        result = exhaustive_search(self.request, self.courses, enrollments)
        self.assertTrue(result["feasible"])
        self.assertNotIn("D", result["selectedCourses"])

    def test_backtracking_also_skips_full_elective(self):
        enrollments = enrolled("D", 2)
        ex = exhaustive_search(self.request, self.courses, enrollments)
        bt = backtracking_search(self.request, self.courses, enrollments)
        self.assertNotIn("D", bt["selectedCourses"])
        self.assertEqual(ex["selectedCourses"], bt["selectedCourses"])
        self.assertEqual(ex["score"], bt["score"])

    def test_full_required_course_makes_search_infeasible(self):
        self.courses["REQ"]["maxStudentCount"] = 1
        enrollments = enrolled("REQ", 1)
        result = search_optimal_schedule(self.request, self.courses,
                                         enrollments=enrollments)
        self.assertFalse(result["feasible"])
        self.assertIn("full", result["reason"])

    def test_course_with_one_seat_left_can_be_selected(self):
        enrollments = enrolled("D", 1)          # boundary: 2 - 1 = 1 seat
        result = exhaustive_search(self.request, self.courses, enrollments)
        self.assertEqual(result["selectedCourses"], ["B", "D", "REQ"])

    def test_dropped_enrollments_do_not_take_seats(self):
        enrollments = enrolled("D", 2, status="DROPPED")
        result = backtracking_search(self.request, self.courses, enrollments)
        self.assertIn("D", result["selectedCourses"])


class TestPerformanceExperiment(unittest.TestCase):
    def test_reports_timings_and_consistent_results(self):
        small = base_request()
        medium = base_request()
        medium["candidateElectives"] = ["E" + str(i) for i in range(8)]
        medium["minCredit"] = 9
        medium["maxCredit"] = 15

        cases = [
            {"name": "small", "request": small, "courses": build_courses()},
            {"name": "medium", "request": medium, "courses": build_pool(8)},
        ]
        results = run_performance_experiment(cases, repeat=2)

        self.assertEqual(len(results), 2)
        for row in results:
            self.assertTrue(row["sameResult"])
            self.assertGreaterEqual(row["exhaustiveSeconds"], 0)
            self.assertGreaterEqual(row["backtrackingSeconds"], 0)
            self.assertIn("bestCourses", row)
            self.assertIn("electiveCount", row)


if __name__ == "__main__":
    unittest.main()
