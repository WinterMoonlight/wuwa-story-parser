"""Bounded little-endian table reads for UniverseEditorConfig."""
from struct import Struct

U8, U16, U32, I32 = map(Struct, ("<B", "<H", "<I", "<i"))


class Buffer:
    def __init__(self, data, name="<buffer>"):
        self.data = data
        self.name = name

    def check(self, pos, size):
        if pos < 0 or size < 0 or pos + size > len(self.data):
            raise ValueError(f"{self.name}: invalid span {pos}+{size}")

    def read(self, pos, fmt=U32):
        self.check(pos, fmt.size)
        return fmt.unpack_from(self.data, pos)[0]

    def target(self, pos):
        delta = self.read(pos)
        if delta < 4:
            raise ValueError(f"{self.name}: invalid relative pointer at {pos}")
        self.check(pos + delta, 4)
        return pos + delta

    def root(self, flow=False):
        start = 0
        if flow:
            if self.data[:4] != b"FLWH":
                raise ValueError(f"{self.name}: expected FLWH")
            start = self.read(4)
            if start < 8:
                raise ValueError(f"{self.name}: invalid FLWH header")
        return Table(self, self.target(start))


class Table:
    def __init__(self, buf, pos):
        self.buf = buf
        self.pos = pos
        self.vtable = pos - buf.read(pos, I32)
        self.length = buf.read(self.vtable, U16)
        self.size = buf.read(self.vtable + 2, U16)
        if self.length < 4 or self.length % 2 or self.size < 4:
            raise ValueError(f"{buf.name}: invalid table at {pos}")
        buf.check(self.vtable, self.length)
        buf.check(pos, self.size)

    def field(self, slot, width=4):
        index = 4 + 2 * slot
        if index >= self.length:
            return None
        offset = self.buf.read(self.vtable + index, U16)
        if not offset:
            return None
        if offset < 4 or offset + width > self.size:
            raise ValueError(f"{self.buf.name}: invalid slot {slot} at {self.pos}")
        return self.pos + offset

    def number(self, slot, fmt=I32):
        pos = self.field(slot, fmt.size)
        return self.buf.read(pos, fmt) if pos is not None else 0

    def child(self, slot):
        pos = self.field(slot)
        return Table(self.buf, self.buf.target(pos)) if pos is not None else None

    def _vector(self, slot, width=4):
        pos = self.field(slot)
        if pos is None:
            return
        vector = self.buf.target(pos)
        count = self.buf.read(vector)
        self.buf.check(vector + 4, count * width)
        for i in range(count):
            yield vector + 4 + width * i

    def tables(self, slot):
        for pos in self._vector(slot):
            yield Table(self.buf, self.buf.target(pos))

    def integers(self, slot):
        return [self.buf.read(pos, I32) for pos in self._vector(slot)]

    def doubles(self, slot):
        double = Struct("<d")
        return [self.buf.read(pos, double) for pos in self._vector(slot, double.size)]

    def strings(self, slot):
        return [self._text_at(pos) for pos in self._vector(slot)]

    def text(self, slot):
        pos = self.field(slot)
        if pos is None:
            return ""
        return self._text_at(pos)

    def _text_at(self, pos):
        start = self.buf.target(pos)
        length = self.buf.read(start)
        self.buf.check(start + 4, length + 1)
        end = start + 4 + length
        if self.buf.data[end]:
            raise ValueError(f"{self.buf.name}: unterminated string at {start}")
        return self.buf.data[start + 4:end].decode("utf-8")
