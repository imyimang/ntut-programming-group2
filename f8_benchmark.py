# f8_benchmark.py
"""F8 搜尋演算法比較模組：窮舉搜尋 vs. 回溯搜尋效能與一致性基準實驗。"""
from time import perf_counter

from config import PERIODS
from f1_manager import get_remaining_seats
from f7_data import validate_f7_request
from f7_search import (
    _course_info,
    _is_full,
    evaluate_schedule,
    parse_blocked_slots,
)


def _prepare_f8_context(request: dict, courses_db: dict, enrollments=None):
    """前置驗證與候選課程預處理"""
    valid, errors = validate_f7_request(request)
    if not valid:
        return None, "Invalid request: " + "; ".join(errors)

    min_credit = request["minCredit"]
    max_credit = request["maxCredit"]
    preferences = request.get("preferences", {})
    blocked = parse_blocked_slots(request.get("blockedSlots", []))
    required = list(dict.fromkeys(request.get("requiredCourses", [])))
    electives = list(dict.fromkeys(request.get("candidateElectives", [])))

    required_credit = 0
    required_slots = set()
    for cid in required:
        info = _course_info(courses_db, cid)
        if info is None:
            return None, f"Required course not found: {cid}"
        if _is_full(courses_db, enrollments, cid):
            return None, f"Required course is full: {cid}"
        if info["slots"] & blocked:
            return None, f"Required course uses a blocked slot: {cid}"
        if required_slots & info["slots"]:
            return None, f"Required courses conflict with each other: {cid}"
        required_slots |= info["slots"]
        required_credit += info["credit"]

    if required_credit > max_credit:
        return None, f"Required courses exceed max credit: {required_credit}"

    elective_infos = []
    for cid in electives:
        info = _course_info(courses_db, cid)
        if info is not None and not _is_full(courses_db, enrollments, cid):
            elective_infos.append(info)
    elective_infos.sort(key=lambda x: x["id"])

    return {
        "minCredit": min_credit,
        "maxCredit": max_credit,
        "preferences": preferences,
        "blocked": blocked,
        "required": required,
        "requiredCredit": required_credit,
        "requiredSlots": required_slots,
        "electives": elective_infos,
    }, None


def run_exhaustive_f8(request: dict, courses_db: dict, enrollments=None, timeout: float = 5.0) -> dict:
    """
    F8-1 窮舉搜尋：產生所有 2^N 候選選修課組合，逐一檢查限制條件。
    完整記錄：搜尋節點數 (nodesVisited)、執行時間 (elapsedSeconds)、可行解數量 (feasibleCount)、
    可行解集合 (feasibleSet) 與超時中斷狀態 (timedOut)。
    """
    start = perf_counter()
    ctx, err = _prepare_f8_context(request, courses_db, enrollments)
    if err is not None:
        return {
            "algorithm": "exhaustive",
            "feasibleCount": 0,
            "feasibleSet": set(),
            "bestSchedule": None,
            "nodesVisited": 0,
            "elapsedSeconds": perf_counter() - start,
            "timedOut": False,
            "reason": err,
        }

    electives = ctx["electives"]
    nodes_visited = 0
    timed_out = False
    feasible_set = set()
    best_schedule = None

    for mask in range(1 << len(electives)):
        if timeout is not None and nodes_visited % 256 == 0 and (perf_counter() - start) > timeout:
            timed_out = True
            break

        nodes_visited += 1
        selected = list(ctx["required"])
        occupied = set(ctx["requiredSlots"])
        credits = ctx["requiredCredit"]
        conflict = False

        for idx, info in enumerate(electives):
            if (mask >> idx) & 1:
                if (info["slots"] & ctx["blocked"]) or (occupied & info["slots"]):
                    conflict = True
                    break
                occupied |= info["slots"]
                credits += info["credit"]
                selected.append(info["id"])

        if conflict or not (ctx["minCredit"] <= credits <= ctx["maxCredit"]):
            continue

        ev = evaluate_schedule(selected, courses_db, ctx["preferences"])
        combo_key = tuple(ev["selectedCourses"])
        feasible_set.add(combo_key)

        if (best_schedule is None
                or ev["score"] < best_schedule["score"]
                or (ev["score"] == best_schedule["score"] and ev["totalCredit"] > best_schedule["totalCredit"])):
            best_schedule = ev

    return {
        "algorithm": "exhaustive",
        "feasibleCount": len(feasible_set),
        "feasibleSet": feasible_set,
        "bestSchedule": best_schedule,
        "nodesVisited": nodes_visited,
        "elapsedSeconds": perf_counter() - start,
        "timedOut": timed_out,
        "reason": "Search timed out" if timed_out else None,
    }


def run_backtracking_f8(request: dict, courses_db: dict, enrollments=None, timeout: float = 5.0) -> dict:
    """
    F8-2 回溯搜尋：在搜尋過程中及早剪枝（衝堂、禁止時段、學分上限、後綴學分不足）。
    完整記錄所有搜尋樹走訪節點數 (nodesVisited) 與可行解集合。
    """
    start = perf_counter()
    ctx, err = _prepare_f8_context(request, courses_db, enrollments)
    if err is not None:
        return {
            "algorithm": "backtracking",
            "feasibleCount": 0,
            "feasibleSet": set(),
            "bestSchedule": None,
            "nodesVisited": 0,
            "elapsedSeconds": perf_counter() - start,
            "timedOut": False,
            "reason": err,
        }

    electives = ctx["electives"]
    count = len(electives)
    remaining_credit = [0] * (count + 1)
    for i in range(count - 1, -1, -1):
        remaining_credit[i] = remaining_credit[i + 1] + electives[i]["credit"]

    nodes_visited = 0
    timed_out = False
    feasible_set = set()
    best_schedule = None

    def dfs(index: int, selected: list, occupied: set, credits: int):
        nonlocal nodes_visited, timed_out, best_schedule
        if timed_out:
            return
        if timeout is not None and nodes_visited % 256 == 0 and (perf_counter() - start) > timeout:
            timed_out = True
            return

        nodes_visited += 1

        # 剪枝 1：即使剩餘所有候選課全選也達不到最低學分
        if credits + remaining_credit[index] < ctx["minCredit"]:
            return

        if index == count:
            ev = evaluate_schedule(selected, courses_db, ctx["preferences"])
            feasible_set.add(tuple(ev["selectedCourses"]))
            if (best_schedule is None
                    or ev["score"] < best_schedule["score"]
                    or (ev["score"] == best_schedule["score"] and ev["totalCredit"] > best_schedule["totalCredit"])):
                best_schedule = ev
            return

        # 分支 1：不選第 index 門課
        dfs(index + 1, selected, occupied, credits)

        # 分支 2：選第 index 門課（剪枝 2：學分不超標、不踩禁止時段、不衝堂才展開）
        info = electives[index]
        if credits + info["credit"] <= ctx["maxCredit"]:
            if not (info["slots"] & ctx["blocked"]) and not (occupied & info["slots"]):
                dfs(index + 1, selected + [info["id"]], occupied | info["slots"], credits + info["credit"])

    dfs(0, list(ctx["required"]), set(ctx["requiredSlots"]), ctx["requiredCredit"])

    return {
        "algorithm": "backtracking",
        "feasibleCount": len(feasible_set),
        "feasibleSet": feasible_set,
        "bestSchedule": best_schedule,
        "nodesVisited": nodes_visited,
        "elapsedSeconds": perf_counter() - start,
        "timedOut": timed_out,
        "reason": "Search timed out" if timed_out else None,
    }


def compare_f8_algorithms(request: dict, courses_db: dict, enrollments=None, timeout: float = 5.0) -> dict:
    """F8-3 比較兩種演算法對相同輸入的節點數、執行時間與可行解集合一致性"""
    ex = run_exhaustive_f8(request, courses_db, enrollments=enrollments, timeout=timeout)
    bt = run_backtracking_f8(request, courses_db, enrollments=enrollments, timeout=timeout)

    if ex["timedOut"] or bt["timedOut"]:
        consistent = None  # 若任一方超時未完成，則標記為無法完整比對
    else:
        consistent = (ex["feasibleSet"] == bt["feasibleSet"])

    ex_nodes = ex["nodesVisited"]
    bt_nodes = bt["nodesVisited"]
    pruning_rate = round((1 - bt_nodes / ex_nodes) * 100, 2) if ex_nodes > 0 else 0.0

    return {
        "exhaustive": ex,
        "backtracking": bt,
        "consistent": consistent,
        "pruningRatePercent": pruning_rate,
    }


def build_benchmark_case(num_electives: int) -> tuple[dict, dict]:
    """建立候選課程數量為 8、12、16 門的基準測試資料（含部分時段重疊以觀察剪枝效果）"""
    courses_db = {
        "REQ01": {
            "id": "REQ01", "name": "必修資料結構", "credit": 3,
            "maxStudentCount": 50, "classroom": "A101",
            "timeSlot": [(1, "1"), (1, "2")],
        }
    }
    elective_ids = []
    for i in range(num_electives):
        cid = f"E{i:02d}"
        elective_ids.append(cid)
        day = 1 + (i % 5)
        period = PERIODS[i % 8]
        courses_db[cid] = {
            "id": cid, "name": f"選修課程{i}", "credit": 3,
            "maxStudentCount": 40, "classroom": f"B{100 + i}",
            "timeSlot": [(day, period)],
        }

    request = {
        "studentId": "S001",
        "requiredCourses": ["REQ01"],
        "candidateElectives": elective_ids,
        "minCredit": 9,
        "maxCredit": 15,
        "blockedSlots": [(3, "1")],
        "preferences": {
            "noMorning8am": 2,
            "minimizeGaps": 1,
            "minimizeCampusDays": 10,
        },
    }
    return request, courses_db


def run_f8_scale_benchmark(sizes=(8, 12, 16), repeat: int = 3, timeout: float = 5.0) -> list:
    """執行 8、12、16 門候選課程效能實驗並回傳統計結果列"""
    rounds = max(1, repeat)
    rows = []

    for n in sizes:
        request, courses_db = build_benchmark_case(n)
        ex_total_time = 0.0
        bt_total_time = 0.0
        last_comp = None

        for _ in range(rounds):
            last_comp = compare_f8_algorithms(request, courses_db, timeout=timeout)
            ex_total_time += last_comp["exhaustive"]["elapsedSeconds"]
            bt_total_time += last_comp["backtracking"]["elapsedSeconds"]

        ex = last_comp["exhaustive"]
        bt = last_comp["backtracking"]
        rows.append({
            "electiveCount": n,
            "exhaustiveMs": round((ex_total_time / rounds) * 1000, 3),
            "backtrackingMs": round((bt_total_time / rounds) * 1000, 3),
            "exhaustiveNodes": ex["nodesVisited"],
            "backtrackingNodes": bt["nodesVisited"],
            "pruningRatePercent": last_comp["pruningRatePercent"],
            "feasibleCount": bt["feasibleCount"],
            "exhaustiveTimedOut": ex["timedOut"],
            "consistent": last_comp["consistent"],
        })

    return rows


def print_f8_benchmark_report(sizes=(8, 12, 16), repeat: int = 3, timeout: float = 5.0):
    """格式化輸出 F8 演算法效能比較 Markdown 表格"""
    rows = run_f8_scale_benchmark(sizes=sizes, repeat=repeat, timeout=timeout)
    print("\n=== F8 搜尋演算法效能比較實驗結果 ===")
    print("| 候選課數 | 窮舉耗時(ms) | 回溯耗時(ms) | 窮舉節點數 | 回溯節點數 | 節點減少率 | 可行解數 | 窮舉超時 | 結果一致 |")
    print("|---:|---:|---:|---:|---:|---:|---:|:---:|:---:|")
    for r in rows:
        consistent_str = "未完成" if r["consistent"] is None else ("是" if r["consistent"] else "否")
        timeout_str = "是" if r["exhaustiveTimedOut"] else "否"
        print(
            f"| {r['electiveCount']} | {r['exhaustiveMs']:.3f} | {r['backtrackingMs']:.3f} "
            f"| {r['exhaustiveNodes']} | {r['backtrackingNodes']} | {r['pruningRatePercent']}% "
            f"| {r['feasibleCount']} | {timeout_str} | {consistent_str} |"
        )
    return rows


if __name__ == "__main__":
    print_f8_benchmark_report()
