import os
import tempfile
import unittest
from f7_data import validate_f7_request, save_f7_preferences, load_f7_preferences


class TestF7DataAndPersistence(unittest.TestCase):
    def setUp(self):
        self.valid_request = {
            "studentId": "114590038",
            "requiredCourses": ["CS101", "MATH101"],
            "candidateElectives": ["GE101", "EE201"],
            "minCredit": 12,
            "maxCredit": 22,
            "blockedSlots": ["Mon-1", "Fri-8"],
            "preferences": {
                "noMorning8am": 0.4,
                "minimizeGaps": 0.3,
                "minimizeCampusDays": 0.3,
            },
        }
        self.temp_dir = tempfile.TemporaryDirectory()
        self.test_file = os.path.join(self.temp_dir.name, "test_f7_prefs.json")

    def tearDown(self):
        self.temp_dir.cleanup()

    def test_valid_f7_request_passes(self):
        is_valid, errors = validate_f7_request(self.valid_request)
        self.assertTrue(is_valid)
        self.assertEqual(errors, [])

    def test_min_credit_greater_than_max_credit_fails(self):
        bad_request = dict(self.valid_request)
        bad_request["minCredit"] = 25
        bad_request["maxCredit"] = 20
        is_valid, errors = validate_f7_request(bad_request)
        self.assertFalse(is_valid)
        self.assertIn("Invalid credit range: minCredit must be <= maxCredit", errors)

    def test_overlapping_required_and_elective_fails(self):
        bad_request = dict(self.valid_request)
        bad_request["candidateElectives"] = ["CS101", "GE101"]
        is_valid, errors = validate_f7_request(bad_request)
        self.assertFalse(is_valid)
        self.assertIn("Required courses and candidate electives cannot overlap", errors)

    def test_negative_preference_weight_fails(self):
        bad_request = dict(self.valid_request)
        bad_request["preferences"] = {"noMorning8am": -0.5}
        is_valid, errors = validate_f7_request(bad_request)
        self.assertFalse(is_valid)
        self.assertIn("Preference weights must be non-negative numbers", errors)

    def test_non_dict_request_fails(self):
        is_valid, errors = validate_f7_request("not_a_dict")
        self.assertFalse(is_valid)
        self.assertIn("Request must be a dictionary", errors)

    def test_load_missing_file_returns_empty_dict(self):
        self.assertEqual(load_f7_preferences(self.test_file), {})

    def test_save_and_load_f7_preferences_persists_data(self):
        prefs = {"noMorning8am": 0.5, "minimizeGaps": 0.5}
        result = save_f7_preferences("114590038", prefs, self.test_file)
        self.assertTrue(result)
        loaded = load_f7_preferences(self.test_file)
        self.assertEqual(loaded["114590038"], prefs)

    def test_save_invalid_preferences_raises_value_error(self):
        with self.assertRaises(ValueError):
            save_f7_preferences("114590038", {"noMorning8am": -1.0}, self.test_file)

    def test_min_credit_zero_fails(self):
        ok, errors = validate_f7_request({"minCredit": 0, "maxCredit": 10})
        self.assertFalse(ok)

    def test_max_credit_zero_fails(self):
        ok, _ = validate_f7_request({"minCredit": 0, "maxCredit": 0})
        self.assertFalse(ok)

    def test_min_max_credit_one_success(self):
        ok, _ = validate_f7_request({"minCredit": 1, "maxCredit": 1})
        self.assertTrue(ok)


if __name__ == "__main__":
    unittest.main()
