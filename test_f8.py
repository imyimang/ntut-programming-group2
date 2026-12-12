# test_f8.py
import pytest
from f8_benchmark import (
    build_benchmark_case,
    compare_f8_algorithms,
    run_backtracking_f8,
    run_exhaustive_f8,
    run_f8_scale_benchmark,
)


def test_f8_solution_set_consistency():
    """[F8-TC01 一致性驗證]：8 門候選課下，窮舉與回溯產生的可行解數量與組合集合必須完全一致"""
    request, courses_db = build_benchmark_case(8)
    comp = compare_f8_algorithms(request, courses_db, timeout=5.0)

    assert comp["consistent"] is True
    assert comp["exhaustive"]["timedOut"] is False
    assert comp["backtracking"]["timedOut"] is False
    assert comp["exhaustive"]["feasibleCount"] == comp["backtracking"]["feasibleCount"]
    assert comp["exhaustive"]["feasibleSet"] == comp["backtracking"]["feasibleSet"]
    assert comp["backtracking"]["feasibleCount"] > 0


def test_f8_backtracking_pruning_efficiency():
    """[F8-TC02 剪枝效率驗證]：回溯搜尋走訪的節點數必須顯著少於窮舉搜尋 (2^8 = 256)"""
    request, courses_db = build_benchmark_case(8)
    comp = compare_f8_algorithms(request, courses_db, timeout=5.0)

    assert comp["exhaustive"]["nodesVisited"] == 256
    assert comp["backtracking"]["nodesVisited"] < comp["exhaustive"]["nodesVisited"]
    assert comp["pruningRatePercent"] > 0


def test_f8_timeout_protection():
    """[F8-TC03 超時保護]：設定極短超時上限 (0.0001秒) 測試 16 門課，窮舉搜尋須安全中斷並標記 timedOut=True"""
    request, courses_db = build_benchmark_case(16)
    ex = run_exhaustive_f8(request, courses_db, timeout=0.0001)

    assert ex["timedOut"] is True
    assert ex["nodesVisited"] > 0


def test_f8_scale_8_12_16_benchmark():
    """[F8-TC04 規模基準測試]：驗證 8、12、16 門候選課程皆能完整執行並產出統計數據"""
    rows = run_f8_scale_benchmark(sizes=(8, 12, 16), repeat=1, timeout=5.0)

    assert len(rows) == 3
    assert [r["electiveCount"] for r in rows] == [8, 12, 16]
    for r in rows:
        assert r["backtrackingTimedOut"] is False
        assert r["backtrackingNodes"] <= r["exhaustiveNodes"]
        assert r["consistent"] is True
