"""Reproducible F7 performance experiment: exhaustive vs backtracking search.

Run with:  python benchmark_f7.py
"""
from f7_search import run_performance_experiment


def make_courses(size):
    courses = {
        "REQ": {
            "id": "REQ", "name": "REQ", "credit": 3,
            "timeSlot": [(1, "1"), (1, "2")],
        },
    }
    for index in range(size):
        day = 2 + (index % 5)
        period = str((index % 9) + 1)
        course_id = "E" + str(index)
        courses[course_id] = {
            "id": course_id, "name": course_id, "credit": 3,
            "timeSlot": [(day, period)],
        }
    return courses


def make_request(size):
    return {
        "studentId": "S001",
        "requiredCourses": ["REQ"],
        "candidateElectives": ["E" + str(i) for i in range(size)],
        "minCredit": 9,
        "maxCredit": 15,
        "blockedSlots": [],
        "preferences": {
            "noMorning8am": 1,
            "minimizeGaps": 1,
            "minimizeCampusDays": 10,
        },
    }


def main():
    sizes = [4, 8, 12, 16]
    cases = [
        {"name": "n=" + str(size),
         "request": make_request(size),
         "courses": make_courses(size)}
        for size in sizes
    ]

    print("| 選修數 n | 窮舉 (ms) | 回溯 (ms) | 窮舉評估次數 | 回溯評估次數 | 結果一致 |")
    print("|---:|---:|---:|---:|---:|:---:|")
    for row in run_performance_experiment(cases, repeat=3):
        print("| {n} | {ex:.3f} | {bt:.3f} | {exn} | {btn} | {same} |".format(
            n=row["electiveCount"],
            ex=row["exhaustiveSeconds"] * 1000,
            bt=row["backtrackingSeconds"] * 1000,
            exn=row["exhaustiveEvaluated"],
            btn=row["backtrackingEvaluated"],
            same="是" if row["sameResult"] else "否",
        ))


if __name__ == "__main__":
    main()
