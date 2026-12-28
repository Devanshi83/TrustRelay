"""Evidence-backed reputation: neutral Beta(1,1) prior, separate from displayed review ratings."""
def estimate(successes, failures):
    n = successes + failures
    return {"successes": successes, "failures": failures, "evidence": n,
            "estimate": round((successes + 1) / (n + 2), 4),
            "label": "probation" if n < 3 else "established"}

def rank(candidates, verified_runs):
    ordered = sorted(candidates, key=lambda a: (-a["estimate"], -a["evidence"], a["id"]))
    if not ordered:
        raise RuntimeError("No eligible candidate")
    newcomers = [a for a in ordered if a["evidence"] == 0]
    if verified_runs and verified_runs % 3 == 0 and newcomers:
        return ordered, newcomers[0], "bounded newcomer trial"
    return ordered, ordered[0], "eligible skill and evidence ranking"
