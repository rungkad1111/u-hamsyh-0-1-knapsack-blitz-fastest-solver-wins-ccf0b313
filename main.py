"""Exact 0/1 knapsack, fastest-CPU entry.

Per case the cheapest exact method is picked from the case's own bounds:
all usable items fit (a sum), a packed SWAR DP over capacities, a packed
SWAR DP over values, or meet in the middle. The SWAR DPs keep one DP cell
per 48-bit (capacity) or 64-bit (value) lane of a Python big integer, so a
whole DP row update is a shift, an add and a lane-wise max/min done by the
big-integer code in C instead of a Python loop over cells.

Lane safety: a lane is sized from the case itself, a whole number of bytes
whose guard bit (the lane's top bit) sits above every value a lane can
hold, so lane arithmetic never carries or borrows into a neighbour. A
capacity lane holds a total value; a value lane holds a weight, or a
sentinel of cap + 1 plus whatever weights later shifts add to it.
"""

import os
from bisect import bisect_right

_cap_masks = {}
_val_masks = {}
_val_low_masks = {}


def _lane_masks(cache, key, lanes, lane_bytes):
    masks = cache.get(key)
    if masks is None:
        ones = int.from_bytes(
            (b"\x01" + b"\0" * (lane_bytes - 1)) * lanes, "little")
        guard = int.from_bytes(
            (b"\0" * (lane_bytes - 1) + b"\x80") * lanes, "little")
        full = int.from_bytes(b"\xff" * (lane_bytes * lanes), "little")
        masks = (ones, guard, full)
        cache[key] = masks
    return masks


def cap_dp(items, cap, total_value):
    """Max total value within capacity `cap`, DP over capacities."""
    lane_bytes = (total_value.bit_length() + 8) // 8
    lane_bits = 8 * lane_bytes
    ones, guard, full = _lane_masks(
        _cap_masks, (cap, lane_bytes), cap + 1, lane_bytes)
    dp = 0
    for weight, value in items:
        cand = ((dp + value * ones) << (lane_bits * weight)) & full
        # Lane mask of the lanes where dp >= cand: the guard bit of
        # (dp | guard) - cand is set exactly there, with no cross-lane
        # borrow because both sides stay below the guard bit per lane.
        mark = ((dp | guard) - cand) & guard
        keep = mark | (mark - (mark >> (lane_bits - 1)))
        dp = (dp & keep) | (cand & ~keep)
    return (dp >> (lane_bits * cap)) & ((1 << lane_bits) - 1)


def val_dp(items, cap, total_value, total_weight):
    """Max total value within capacity `cap`, DP over values.

    dp[v] is the least weight reaching value v. Unreachable lanes hold a
    sentinel of cap + 1 (plus any weights later shifts add), which can
    never beat a real lane that fits and never reads as fitting itself.
    """
    lane_bytes = ((cap + 1 + total_weight).bit_length() + 8) // 8
    lane_bits = 8 * lane_bytes
    ones, guard, full = _lane_masks(
        _val_masks, (total_value, lane_bytes), total_value + 1, lane_bytes)
    inf = cap + 1
    dp = inf * ones - inf  # lane 0 is 0, every other lane is the sentinel
    for weight, value in items:
        # Lanes below `value` receive nothing from the shift; they must
        # read as the sentinel, not 0, or the lane-wise min takes them
        # as free weight.
        low = _val_low_masks.get((total_value, lane_bytes, inf, value))
        if low is None:
            low = (inf * ones) & ((1 << (lane_bits * value)) - 1)
            _val_low_masks[(total_value, lane_bytes, inf, value)] = low
        cand = (((dp + weight * ones) << (lane_bits * value)) & full) | low
        mark = ((dp | guard) - cand) & guard
        keep = mark | (mark - (mark >> (lane_bits - 1)))
        dp = (cand & keep) | (dp & ~keep)
    raw = dp.to_bytes(lane_bytes * (total_value + 1), "little")
    for value in range(total_value, -1, -1):
        lane = raw[lane_bytes * value:lane_bytes * (value + 1)]
        if int.from_bytes(lane, "little") <= cap:
            return value
    return 0


def _pareto(pairs):
    """Drop pairs another pair beats on both weight and value."""
    pairs.sort()
    kept = []
    best = -1
    for weight, value in pairs:
        if value > best:
            best = value
            kept.append((weight, value))
    return kept


def _enumerate(part, cap):
    """Subset (weight, value) pairs of one half, dominated ones dropped.

    Pruning after every item keeps the frontier tiny when values are not
    tied to weights. When almost nothing prunes (values proportional to
    weights) the repeated sorts cost more than they save, so past a
    frontier that is still most of every subset, enumerate plainly and
    prune once at the end.
    """
    pairs = [(0, 0)]
    for index, (weight, value) in enumerate(part):
        pairs += [(w + weight, v + value) for w, v in pairs
                  if w + weight <= cap]
        if len(pairs) > 512:
            pairs = _pareto(pairs)
            if len(pairs) > 4096 and len(pairs) * 10 > 7 << (index + 1):
                pairs = [(0, 0)]
                for weight, value in part:
                    pairs += [(w + weight, v + value) for w, v in pairs
                              if w + weight <= cap]
                return _pareto(pairs)
    return _pareto(pairs)


def meet_in_middle(items, cap):
    half = len(items) // 2
    right = _enumerate(items[half:], cap)
    weights = [weight for weight, value in right]
    values = [value for weight, value in right]
    answer = 0
    for weight, value in _enumerate(items[:half], cap):
        total = value + values[bisect_right(weights, cap - weight) - 1]
        if total > answer:
            answer = total
    return answer


def solve_case(cap, weights, values):
    if weights and max(weights) <= cap and sum(weights) <= cap:
        return sum(values)
    items = []
    append = items.append
    total_weight = 0
    total_value = 0
    for weight, value in zip(weights, values):
        if weight <= cap and value:
            append((weight, value))
            total_weight += weight
            total_value += value
    if not items:
        return 0
    if total_weight <= cap:
        return total_value
    n = len(items)
    cap_cost = n * (cap + 1) if cap <= 400000 else None
    val_cost = n * (total_value + 1) if total_value <= 400000 else None
    mitm_cost = (1 << ((n + 1) // 2)) * 60 if n <= 36 else None
    costs = [c for c in (cap_cost, val_cost, mitm_cost) if c is not None]
    if not costs:
        # Outside the stated bounds; the value DP is the safer fallback
        # because its lane count is the total value, never the capacity.
        return val_dp(items, cap, total_value, total_weight)
    cheapest = min(costs)
    if cheapest == mitm_cost:
        return meet_in_middle(items, cap)
    if cheapest == cap_cost:
        if n > 4 * cap > 0:
            # At most cap // weight items of one weight can ever be taken,
            # so only that many of the most valuable ones can matter.
            buckets = {}
            for weight, value in items:
                bucket = buckets.get(weight)
                if bucket is None:
                    buckets[weight] = [value]
                else:
                    bucket.append(value)
            kept = []
            for weight, bucket in buckets.items():
                bucket.sort(reverse=True)
                kept += [(weight, value) for value in bucket[:cap // weight]]
            items = kept
        return cap_dp(items, cap, total_value)
    if n > 4 * total_value > 0:
        # At most total_value // value items of one value can ever be
        # taken, so only that many of the lightest ones can matter.
        buckets = {}
        for weight, value in items:
            bucket = buckets.get(value)
            if bucket is None:
                buckets[value] = [weight]
            else:
                bucket.append(weight)
        kept = []
        for value, bucket in buckets.items():
            bucket.sort()
            kept += [(weight, value)
                     for weight in bucket[:total_value // value]]
        items = kept
    return val_dp(items, cap, total_value, total_weight)


def main():
    input_dir = os.environ.get("MAKEFUN_INPUT_DIR", "/input")
    output_dir = os.environ.get("MAKEFUN_OUTPUT_DIR", "/output")
    name = os.listdir(input_dir)[0]
    with open(input_dir + "/" + name, "rb") as handle:
        nums = list(map(int, handle.read().split()))
    answers = []
    index = 1
    for _ in range(nums[0]):
        count = nums[index]
        cap = nums[index + 1]
        index += 2
        segment = nums[index:index + 2 * count]
        index += 2 * count
        answers.append(solve_case(cap, segment[0::2], segment[1::2]))
    out_name = name.rsplit(".", 1)[0] + ".out"
    with open(output_dir + "/" + out_name, "wb") as handle:
        handle.write(("\n".join(map(str, answers)) + "\n").encode())


if __name__ == "__main__":
    main()
