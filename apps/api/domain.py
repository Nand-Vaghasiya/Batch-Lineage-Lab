"""Pure rules for the synthetic mill. No storage or presentation dependencies."""

from collections import defaultdict


class Conflict(Exception):
    status = 409
    code = "conflict"


class Stale(Conflict):
    code = "stale_preview"


class Missing(Conflict):
    status = 404
    code = "not_found"


class Unauthorized(Conflict):
    status = 401
    code = "unauthorized"


class Forbidden(Conflict):
    status = 403
    code = "forbidden"


class Limited(Conflict):
    status = 429
    code = "rate_limited"


def descendants(root: str, edges: list[tuple[str, str]]) -> set[str]:
    """Follow all material, including the full output of any blend."""
    fanout = defaultdict(list)
    for parent, child in edges:
        fanout[parent].append(child)
    seen, stack = {root}, [root]
    while stack:
        for child in fanout[stack.pop()]:
            if child not in seen:
                seen.add(child)
                stack.append(child)
    return seen


def check_transform(
    inputs: list[tuple[str, int]], outputs: list[tuple[str, int]]
) -> None:
    if min(len(inputs), len(outputs)) != 1 or max(len(inputs), len(outputs)) < 2:
        raise Conflict("Split one lot or combine multiple lots into one.")
    parts = inputs + outputs
    if len({lot for lot, _ in parts}) != len(parts):
        raise Conflict("Use distinct source lots and new output codes.")
    if any(qty <= 0 for _, qty in parts) or sum(q for _, q in inputs) != sum(
        q for _, q in outputs
    ):
        raise Conflict("Input and output totals must match in whole kilograms.")
