"""Independent verifier. A correct negative verdict is valid audit work, not an audit failure."""
def source_matches(claim, source):
    return claim == source and all(type(claim.get(key)) is int for key in (
        "unit_price", "delivery_days", "capacity", "quality"))

def evaluate(task, decision, sources):
    """Calculate expected facts from authoritative synthetic records, not the coordinator."""
    checks, eligible = [], []
    comparison = decision.get("comparison")
    structurally_valid = isinstance(comparison, list) and all(
        isinstance(item, dict) and isinstance(item.get("id"), str) for item in comparison)
    comparison = comparison if structurally_valid else []
    lookup = {item["id"]: item for item in comparison}
    approved = structurally_valid and len(comparison) == len(sources) == len(lookup)
    for source in sources:
        item = lookup.get(source["id"], {})
        total = source["unit_price"] * task["quantity"]
        violations = {
            name for condition, name in (
                (total > task["budget"], "budget"),
                (source["delivery_days"] > task["deadline_days"], "delivery"),
                (source["capacity"] < task["quantity"], "capacity"),
                (source["quality"] < task["min_quality"], "quality"),
            ) if condition
        }
        reasons = item.get("reasons")
        ok = all(item.get(k) == v for k, v in source.items()) and (
            type(item.get("total")) is int and item["total"] == total and
            item.get("eligible") is (not violations) and isinstance(reasons, list)
            and all(isinstance(x, str) for x in reasons) and set(reasons) == violations
            and len(reasons) == len(violations)
        )
        checks.append({"supplier": source["id"], "passed": ok})
        approved = approved and ok
        if not violations:
            eligible.append((total, -source["quality"], source["id"]))
    expected_id = min(eligible)[2] if eligible else None
    winner = decision.get("winner")
    if expected_id is None:
        approved = approved and winner is None and decision.get("savings") is None
    else:
        approved = approved and isinstance(winner, dict) and winner.get("id") == expected_id and (
            winner == lookup.get(expected_id) and decision.get("savings") == task["budget"] - winner["total"])
    return {"passed": bool(approved), "checked": len(sources), "supplier_checks": checks,
            "criteria": ["source values", "budget", "deadline", "capacity", "quality", "minimum cost"]}
