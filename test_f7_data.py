import unittest
from f7_data import validate_f7_request


class TestF7RequestValidation(unittest.TestCase):
    def setUp(self):
        self.valid_request = {
            "studentId": "S001",
            "requiredCourses": ["CS101"],
            "candidateElectives": ["CS102", "GE101"],
            "minCredit": 12,
            "maxCredit": 22,
            "blockedSlots": [(1, "1")],
            "preferences": {
                "fewerDays": 0.3,
                "fewerGaps": 0.3,
                "noMorning8am": 0.2,
                "clusteredSlots": 0.1,
                "preferredCourseRatio": 0.1,
            },
        }

    def test_valid_f7_request_passes(self):
        is_valid, errors = validate_f7_request(self.valid_request)
        self.assertTrue(is_valid)
        self.assertEqual(errors, [])

    def test_min_credit_greater_than_max_credit_fails(self):
        self.valid_request["minCredit"] = 25
        self.valid_request["maxCredit"] = 20
        is_valid, errors = validate_f7_request(self.valid_request)
        self.assertFalse(is_valid)
        self.assertTrue(len(errors) > 0)

    def test_overlapping_required_and_elective_fails(self):
        self.valid_request["candidateElectives"] = ["CS101", "GE101"]
        is_valid, errors = validate_f7_request(self.valid_request)
        self.assertFalse(is_valid)

    def test_negative_preference_weight_fails(self):
        self.valid_request["preferences"]["noMorning8am"] = -0.5
        is_valid, errors = validate_f7_request(self.valid_request)
        self.assertFalse(is_valid)

    def test_non_dict_request_fails(self):
        is_valid, errors = validate_f7_request("not_a_dict")
        self.assertFalse(is_valid)
        self.assertEqual(errors, ["Request must be a dictionary"])


if __name__ == "__main__":
    unittest.main()
