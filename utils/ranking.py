def comes_first(a, b):
    if a[0] != b[0]:
        return a[0] > b[0]
    return a[1] < b[1]


class MaxHeap:
    def __init__(self, items=None):
        self._data = list(items) if items else []
        self._heapify()

    def _sift_up(self, i):
        data = self._data
        while i > 0:
            parent = (i - 1) // 2
            if comes_first(data[i], data[parent]):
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
            if left < n and comes_first(data[left], data[best]):
                best = left
            if right < n and comes_first(data[right], data[best]):
                best = right
            if best == i:
                return
            data[i], data[best] = data[best], data[i]
            i = best

    def _heapify(self):
        for i in range(len(self._data) // 2 - 1, -1, -1):
            self._sift_down(i)

    def push(self, key, tie, value):
        self._data.append((key, tie, value))
        self._sift_up(len(self._data) - 1)

    def pop(self):
        if not self._data:
            raise IndexError("pop from empty heap")
        data = self._data
        top = data[0]
        last = data.pop()
        if data:
            data[0] = last
            self._sift_down(0)
        return top

    def items(self):
        return list(self._data)

    def size(self):
        return len(self._data)

    def is_empty(self):
        return len(self._data) == 0


def top_k(scored_items, k):
    heap = MaxHeap([(score, i, value) for i, (score, value) in enumerate(scored_items)])
    out = []
    while not heap.is_empty() and len(out) < k:
        score, _, value = heap.pop()
        out.append((score, value))
    return out
