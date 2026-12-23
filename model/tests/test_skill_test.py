"""A skill test: five tagged attempts that can master a skill in one sitting."""

from vimtrainer_model.attempt import apply_attempt, rebuild, skill_test_records, skill_test_result
from vimtrainer_model.constants import DAY, TEST_PASS, TEST_SIZE, Status
from vimtrainer_model.graph import load_graph
from vimtrainer_model.state import new_state

T0 = 1760200000
PY = "python"


def _record(i, ok=True, keys=6, test=T0, skill="o.change", **extra):
    return {"t": T0 + 20 * i, "ex": f"py/{skill}/{i:04d}", "skill": skill, "lang": PY, "ok": ok, "ms": 2000,
            "keys": keys, "par": 6, "hint": False, "retry": False, "undo": 0, "test": test, **extra}


def _run(records, graph):
    state = new_state(graph)
    for record in records:
        state = apply_attempt(state, record, graph)
    return state


def test_four_of_five_within_par_masters_on_the_fifth_attempt():
    graph = load_graph()
    records = [_record(0), _record(1, keys=7), _record(2, ok=False, keys=14), _record(3), _record(4, keys=8)]
    before = _run(records[:4], graph)["skills"]["o.change"][PY]
    assert before["status"] == Status.ACTIVE
    st = _run(records, graph)["skills"]["o.change"][PY]
    assert st["status"] == Status.MASTERED and st["n"] == TEST_SIZE
    assert st["reviewsPassed"] == 0 and st["nextReview"] == records[-1]["t"] + DAY


def test_two_misses_do_not_master_and_the_test_is_done_early():
    graph = load_graph()
    records = [_record(0), _record(1, ok=False), _record(2, ok=False), _record(3), _record(4)]
    assert skill_test_result(records[:2]) == {"taken": 2, "right": 1, "done": False, "passed": False}
    assert skill_test_result(records[:3]) == {"taken": 3, "right": 1, "done": True, "passed": False}
    assert _run(records, graph)["skills"]["o.change"][PY]["status"] == Status.ACTIVE


def test_right_answers_far_over_par_do_not_master():
    graph = load_graph()
    records = [_record(i, keys=9) for i in range(TEST_SIZE)]
    assert skill_test_result(records) == {"taken": 5, "right": 5, "done": True, "passed": False}
    assert _run(records, graph)["skills"]["o.change"][PY]["status"] == Status.ACTIVE


def test_a_miss_does_not_count_against_the_key_total():
    records = [_record(0, keys=7), _record(1, keys=7), _record(2, keys=8), _record(3, keys=8), _record(4, ok=False, keys=40)]
    assert skill_test_result(records)["passed"]  # 30 keys on the four right ones, par 24: exactly 1.25


def test_a_hinted_or_retried_attempt_is_not_right():
    records = [_record(0), _record(1, hint=True), _record(2, retry=True), _record(3), _record(4)]
    assert skill_test_result(records) == {"taken": 5, "right": 3, "done": True, "passed": False}
    assert TEST_PASS == 4


def test_an_unfinished_test_changes_nothing_but_the_practice_counts():
    graph = load_graph()
    st = _run([_record(i) for i in range(4)], graph)["skills"]["o.change"][PY]
    assert st["status"] == Status.ACTIVE and st["n"] == 4


def test_records_of_a_test_are_matched_by_id_skill_and_language():
    log = [_record(0), _record(1, test=T0 + 99), _record(2, skill="o.delete"), {**_record(3), "lang": "cpp"}, _record(4)]
    assert [r["t"] - T0 for r in skill_test_records(log, log[0])] == [0, 80]
    plain = {k: v for k, v in _record(5).items() if k != "test"}
    assert skill_test_records(log, plain) == []


def test_rebuild_replays_a_passed_test():
    graph = load_graph()
    records = [_record(i) for i in range(TEST_SIZE)]
    state = _run(records, graph)
    again = rebuild(state["log"], graph)
    assert again["skills"]["o.change"][PY] == state["skills"]["o.change"][PY]


def test_a_mastered_skill_is_left_alone_by_a_later_test():
    graph = load_graph()
    state = _run([_record(i) for i in range(TEST_SIZE)], graph)
    first = state["skills"]["o.change"][PY]["nextReview"]
    for i in range(TEST_SIZE):
        state = apply_attempt(state, {**_record(i, test=T0 + 300), "t": T0 + 300 + i}, graph)
    assert state["skills"]["o.change"][PY]["nextReview"] == first
