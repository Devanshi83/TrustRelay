"""Coordinator: choose the least expensive eligible quote; never establishes trust itself."""

def choose(task, quotes):
    comparison = []
    for quote in quotes:
        total = quote["unit_price"] * task["quantity"]
        failures = []
        if total > task["budget"]:
            failures.append("budget")
        if quote["delivery_days"] > task["deadline_days"]:
            failures.append("delivery")
        if quote["capacity"] < task["quantity"]:
            failures.append("capacity")
        if quote["quality"] < task["min_quality"]:
            failures.append("quality")
        comparison.append({**quote, "total": total, "eligible": not failures, "reasons": failures})
    eligible = sorted((q for q in comparison if q["eligible"]),
                      key=lambda q: (q["total"], -q["quality"], q["id"]))
    winner = eligible[0] if eligible else None
    return {"winner": winner, "comparison": comparison,
            "savings": task["budget"] - winner["total"] if winner else None}
