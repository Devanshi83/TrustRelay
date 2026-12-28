"""Traverse all descendants; rejected intermediaries may still have valid audit evidence."""
from collections import deque
def descendants(roots, children, status):
    visited = set(roots)
    affected = {x for x in roots if status(x) == "verified"}
    pending = deque(roots)
    while pending:
        for child in children(pending.popleft()):
            if child in visited:
                continue
            visited.add(child)
            pending.append(child)
            if status(child) == "verified":
                affected.add(child)
    return affected
