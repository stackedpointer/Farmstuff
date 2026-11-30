"""Hand-written binary max-heap.

Used for:
  * deciding which farmer is served next (highest priority first)
  * the waitlist of farmers who were only partly served
  * picking the top-k recommended crops for a farmer

Every item is stored as (key, tie, value). The largest key comes out first.
Ties are broken by the smaller `tie` number first (e.g. earlier arrival),
which keeps results repeatable.

Time: push O(log n), pop O(log n), peek O(1), build from a list O(n).
"""


class MaxHeap:
    def __init__(self, items=None):
        # items: optional list of (key, tie, value)
        self._data = list(items) if items else []
        self._heapify()

    # ---- comparison -------------------------------------------------
    @staticmethod
    def _higher(a, b):
        """True if item a should come out before item b."""
        if a[0] != b[0]:
            return a[0] > b[0]
        return a[1] < b[1]

    # ---- internal moves ---------------------------------------------
    def _sift_up(self, i):
        data = self._data
        while i > 0:
            parent = (i - 1) // 2
            if self._higher(data[i], data[parent]):
                data[i], data[parent] = data[parent], data[i]
                i = parent
            else:
                break

    def _sift_down(self, i):
        data = self._data
        n = len(data)
        while True:
            left, right = 2 * i + 1, 2 * i + 2
            best = i
            if left < n and self._higher(data[left], data[best]):
                best = left
            if right < n and self._higher(data[right], data[best]):
                best = right
            if best == i:
                return
            data[i], data[best] = data[best], data[i]
            i = best

    def _heapify(self):
        for i in range(len(self._data) // 2 - 1, -1, -1):
            self._sift_down(i)

    # ---- public API -------------------------------------------------
    def push(self, key, tie, value):
        self._data.append((key, tie, value))
        self._sift_up(len(self._data) - 1)

    def pop(self):
        """Remove and return (key, tie, value) with the highest key."""
        if not self._data:
            raise IndexError("pop from empty heap")
        data = self._data
        top = data[0]
        last = data.pop()
        if data:
            data[0] = last
            self._sift_down(0)
        return top

    def peek(self):
        if not self._data:
            raise IndexError("peek from empty heap")
        return self._data[0]

    def items(self):
        """All items in no particular order (used to save the waitlist)."""
        return list(self._data)

    def __len__(self):
        return len(self._data)

    def __bool__(self):
        return bool(self._data)


def top_k(scored_items, k):
    """Return the k highest-scoring (score, value) pairs, best first."""
    heap = MaxHeap([(score, i, value) for i, (score, value) in enumerate(scored_items)])
    out = []
    while heap and len(out) < k:
        score, _, value = heap.pop()
        out.append((score, value))
    return out
