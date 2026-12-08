import pandas as pd

from balaghat.config import OUT_OF_SCOPE, ROUTE_AUTO, ROUTE_REVIEW
from balaghat.policy import Policy, apply_policy, routing_cost, urgency_cost


def _scores(**over):
    base = dict(department_pred="الإنارة", dept_conf=0.8, p_urgent=0.9, rule_fired=False,
                novelty_sim=1.0, has_latin=False, n_chars=30)
    base.update(over)
    return pd.DataFrame([base])


POL = Policy(urgent_threshold=0.5, dept_conf_threshold=0.4, gray_band=0.1, novelty_sim_threshold=0.7)


def test_confident_familiar_report_is_automatic():
    r = apply_policy(_scores(), POL).iloc[0]
    assert r.urgent == 1 and r.route == ROUTE_AUTO and r.review_reasons == ""


def test_rule_overrides_model_but_conflict_goes_to_review():
    r = apply_policy(_scores(p_urgent=0.1, rule_fired=True), POL).iloc[0]
    assert r.urgent == 1 and r.route == ROUTE_REVIEW and "rule_model_conflict" in r.review_reasons


def test_each_uncertainty_signal_routes_to_review():
    cases = {
        "low_dept_conf": dict(dept_conf=0.3),
        "urgency_gray_zone": dict(p_urgent=0.55),
        "novel_report": dict(novelty_sim=0.5),
        "non_arabic": dict(has_latin=True),
        "out_of_scope_but_urgent": dict(department_pred=OUT_OF_SCOPE, p_urgent=0.9),
        "empty_text": dict(n_chars=0),
    }
    for reason, over in cases.items():
        r = apply_policy(_scores(**over), POL).iloc[0]
        assert r.route == ROUTE_REVIEW and reason in r.review_reasons, reason


def test_confidence_is_min_of_components():
    r = apply_policy(_scores(dept_conf=0.6, p_urgent=0.9), POL).iloc[0]
    assert abs(r.confidence - 0.6) < 1e-9
    r = apply_policy(_scores(dept_conf=0.95, p_urgent=0.2), POL).iloc[0]
    assert r.urgent == 0 and abs(r.confidence - 0.8) < 1e-9


def test_costs_penalise_missed_urgent_more_than_false_alarm():
    assert urgency_cost([1], [0]) > urgency_cost([0], [1])
    dec = pd.DataFrame({"department": ["أ", "ب", "ج"], "urgent": [0, 1, 0],
                        "route": [ROUTE_AUTO, ROUTE_AUTO, ROUTE_REVIEW]})
    c = routing_cost(dec, ["أ", "س", "ج"], [1, 0, 1], w_fn=10, w_fp=1, w_dept=2, w_review=0.5)
    assert (c["auto_fn_urgent"], c["auto_fp_urgent"], c["auto_wrong_dept"], c["review"]) == (1, 1, 1, 1)
    assert c["cost"] == 10 + 1 + 2 + 0.5
