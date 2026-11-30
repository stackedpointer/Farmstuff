"""Hand-written merge sort (stable).

Used to rank farmers and rows in the final reports.
Time: O(n log n). Stable: equal items keep their original order.
"""


def merge_sort(items, key=lambda x: x, reverse=False):
    items = list(items)
    if len(items) <= 1:
        return items
    mid = len(items) // 2
    left = merge_sort(items[:mid], key, reverse)
    right = merge_sort(items[mid:], key, reverse)
    return _merge(left, right, key, reverse)


def _merge(left, right, key, reverse):
    out = []
    i = j = 0
    while i < len(left) and j < len(right):
        a, b = key(left[i]), key(right[j])
        # take from the left on ties, so the sort stays stable
        take_left = (a >= b) if reverse else (a <= b)
        if take_left:
            out.append(left[i])
            i += 1
        else:
            out.append(right[j])
            j += 1
    out.extend(left[i:])
    out.extend(right[j:])
    return out
