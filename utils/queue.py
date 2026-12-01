"""Hand-written FIFO queue (linked list).

Used to simulate first-come-first-served: farmers are served in the order
they arrived, which is how inputs are often handed out today.

Time: enqueue O(1), dequeue O(1).
"""


class _Node:
    __slots__ = ("value", "next")

    def __init__(self, value):
        self.value = value
        self.next = None


class Queue:
    def __init__(self, items=None):
        self._head = None
        self._tail = None
        self._size = 0
        for item in items or []:
            self.enqueue(item)

    def enqueue(self, value):
        node = _Node(value)
        if self._tail is None:
            self._head = self._tail = node
        else:
            self._tail.next = node
            self._tail = node
        self._size += 1

    def dequeue(self):
        if self._head is None:
            raise IndexError("dequeue from empty queue")
        node = self._head
        self._head = node.next
        if self._head is None:
            self._tail = None
        self._size -= 1
        return node.value

    def __len__(self):
        return self._size

    def __bool__(self):
        return self._size > 0
