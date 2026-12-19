"""Resolve Final Battle character edit rows from the installed Steam JP build.

The game executable is only read as bytes. Its model lookup, texture lookup
and archive substitutions are parsed once per catalog. No game code runs.
"""

from hashlib import sha256
from pathlib import Path
from struct import pack, unpack_from

if __package__:
    from .source_flower import record
else:
    from source_flower import record


JP_EXE = "a20e26495e3a955b28588fed9f10a64facf9bf80c3e1ceda0243c58d098ac4c0"
EDIT_TABLE = "b94d06461b5c9ccd826eba7659dfb1d5ec2597d4c5a729ee892d7bdf33977ea5"
MODEL_TABLE = "5eab43db39caaec15b19048c7c2dbc1641f56783a1e4e81454e62ed82f34ebba"
PATCH_MAP = "017735e49e17964901ecc009b531ace330f67dd88cdd9340131f4779c6c7b9c9"
PATCH = "PATCH/LINKDATA_PATCH_000.BIN"
RVA_DELTA = 0xC00

# PATCH[9] row start, row size, rows per gender (or shared), enable bytes,
# expected descriptor category at PATCH[30] +18. Ranges include padding and
# unused options. The two bytes identify base/expansion and enabled status.
ROWS = {
    "body":      (0x0000,  4,   2,  2, 3584),
    "eye":       (0x0008,  8,  10,  2, 294),
    "brow":      (0x0058,  8, 100,  2, 295),
    "nose":      (0x0378,  8,  15,  2, 296),
    "mouth":     (0x03F0, 16,  15,  2, 297),
    "hair":      (0x04E0,  8, 100,  2, 298),
    "inner":     (0x0800, 12,  50,  4, 555),
    "accessory": (0x0CB0, 24,  22, 16, 557),
    "jacket":    (0xA730,  8,   4,  2, 318),
    "cape":      (0xA770,  8,   3,  2, 319),
}


def _checked(data: bytes, digest: str, label: str) -> bytes:
    if sha256(data).hexdigest() != digest:
        raise ValueError(f"{label} differs from the verified AOT2 build 4403644")
    return data


def _u16(data: bytes, offset: int) -> int:
    return unpack_from("<H", data, offset)[0]


def _u32(data: bytes, offset: int) -> int:
    return unpack_from("<I", data, offset)[0]


def _model_lookup(exe: bytes) -> list[tuple[int, int]]:
    # RVA D3B500 constructs an array of global LINKDATA numbers on the
    # stack. Verify each displacement before consuming its four-byte value.
    pos = 0xD3B528 - RVA_DELTA
    entries = []
    for index in range(_u32(exe, 0xD3FBAF - RVA_DELTA)):
        displacement = index * 4
        if index == 0:
            prefix = bytes.fromhex("c7 04 24")
        elif displacement < 128:
            prefix = bytes.fromhex("c7 44 24") + pack("<B", displacement)
        elif displacement < 384:
            prefix = bytes.fromhex("c7 45") + pack("<b", displacement - 256)
        else:
            prefix = bytes.fromhex("c7 85") + pack("<i", displacement - 256)
        if not exe.startswith(prefix, pos):
            raise ValueError(f"invalid AOT2 model lookup at row {index}")
        entries.append((_u32(exe, pos + len(prefix)), pos + RVA_DELTA))
        pos += len(prefix) + 4
    if pos + RVA_DELTA != 0xD3FBAD:
        raise ValueError("AOT2 model lookup length mismatch")
    return entries


def _overrides(exe: bytes) -> dict[int, int]:
    # RVA 11632A0 initializes individual records and consecutive ranges.
    # Retain the actual table numbers so updated face and clothing variants
    # (including those not present in the selected save) use the same rules.
    pos = 0x11632A0 - RVA_DELTA
    table, first_patch = 0x204ABD0, 0x5E74
    starts = {bytes.fromhex(k): r for k, r in (
        ("488d05", "a"), ("488d0d", "c"), ("488d15", "d"), ("4c8d05", "8"))}
    ranges = {bytes.fromhex(k): v for k, v in (
        ("8908ffc14883c004483bc27cf3", ("a", "d", "c")),
        ("8911ffc24883c104483bc87cf3", ("c", "a", "d")),
        ("8911ffc24883c104493bc87cf3", ("c", "8", "d")))}
    pads = [bytes.fromhex(k) for k in ("90", "0f1f4000", "0f1f440000", "660f1f440000",
                                       "0f1f840000000000", "660f1f840000000000",
                                       "66660f1f840000000000")]
    regs = {}
    result = {}
    while pos < 0x11654D5 - RVA_DELTA:
        if exe.startswith(b"\xc7\x05", pos):
            target = pos + RVA_DELTA + 10 + _u32(exe, pos + 2)
            result[(target - table) // 4] = _u32(exe, pos + 6) - first_patch
            pos += 10
        elif exe[pos:pos + 3] in starts:
            target = pos + RVA_DELTA + 7 + _u32(exe, pos + 3)
            regs[starts[exe[pos:pos + 3]]] = (target - table) // 4
            pos += 7
        elif exe[pos] in (0xB9, 0xBA):
            regs["c" if exe[pos] == 0xB9 else "d"] = _u32(exe, pos + 1) - first_patch
            pos += 5
        elif exe[pos:pos + 13] in ranges:
            left, right, source = ranges[exe[pos:pos + 13]]
            for n in range(regs[left], regs[right]):
                result[n] = regs[source] + n - regs[left]
            regs[left] = regs[right]
            pos += 13
        else:
            pad = next((p for p in pads if exe.startswith(p, pos)), None)
            if not pad:
                raise ValueError(f"unexpected AOT2 patch map at {pos + RVA_DELTA:#x}")
            pos += len(pad)
    _checked(b"".join(pack("<II", k, v) for k, v in sorted(result.items())),
             PATCH_MAP, "archive substitutions")
    return result


class Catalog:
    def __init__(self, install: Path):
        exe = _checked((install / "AOT2_JP.exe").read_bytes(), JP_EXE, "AOT2_JP.exe")
        self.models = _model_lookup(exe)
        self.overrides = _overrides(exe)
        self.folder = install / "LINKDATA"
        self.archives = []
        for suffix in ("A", "B", "C"):
            path = f"LINKDATA_{suffix}.BIN"
            with (self.folder / path).open("rb") as stream:
                magic, count, unit, _ = unpack_from("<4I", stream.read(16))
            if magic != 0x77DF9 or unit != 256:
                raise ValueError(f"invalid archive header for {path}")
            self.archives.append((path, count))
        self.table = _checked(record(self.folder / PATCH, self.overrides[1]),
                              EDIT_TABLE, "character edit table")
        self.descriptors = _checked(record(self.folder / PATCH, self.overrides[70]),
                                    MODEL_TABLE, "model table")
        self.labels = record(self.folder / "LINKDATA_DEBUG.BIN", 51).decode("utf-8").splitlines()
        # RVA D3B4E0 looks up texture IDs in a separate u32 array.
        n = max(_u16(self.descriptors, 16 + i * 1152 + 60)
                for i in range(_u32(self.descriptors, 0))
                if _u16(self.descriptors, 16 + i * 1152 + 60) != 0xFFFF)
        self.textures = unpack_from(f"<{n + 1}I", exe, 0x1ABBB30)

    def location(self, number: int) -> tuple[str, int]:
        if number in self.overrides:
            return PATCH, self.overrides[number]
        for path, count in self.archives:
            if number < count:
                return path, number
            number -= count
        raise ValueError("model or texture outside supported AOT2 archives")

    def row(self, role: str, selection: int, gender: int = 0) -> int:
        start, step, count, enabled, _ = ROWS[role]
        if gender not in (0, 1) or not 0 <= selection < count:
            raise ValueError(f"{role}: out-of-range AOT2 selection {selection}")
        bank = gender if role in ("inner", "cape", "jacket") else 0
        offset = start + step * (selection + bank * count)
        if _u16(self.table, offset + enabled) not in (0x101, 0x102):
            raise ValueError(f"{role}: disabled AOT2 selection {selection}")
        return offset

    def part(self, role: str, row: int) -> dict:
        model_id = _u16(self.table, row)
        # The native table omits 180 reserved entries. RVA C8FFB9 maps
        # expanded IDs into the shorter descriptor array. The +22 reference
        # can be FFFF on expansion-only records. Verify category as well.
        descriptor_id = model_id if model_id < 0x4BC else model_id - 0xB4
        desc = 16 + 1152 * descriptor_id
        if (model_id >= 0x69B or descriptor_id >= _u32(self.descriptors, 0)
                or _u16(self.descriptors, desc + 18) != ROWS[role][4]
                or _u16(self.descriptors, desc + 22) not in (model_id, 0xFFFF)):
            raise ValueError(f"{role}: unexpected model descriptor {model_id}")
        index, rva = self.models[model_id]
        archive, entry = self.location(index)
        data = record(self.folder / archive, entry)
        if b"_M1G7300" not in data or b"GM1G4400" not in data:
            raise ValueError(f"{role}: no supported G1M in {archive}[{entry}]")
        texture_id = _u16(self.descriptors, desc + 60)
        if texture_id >= len(self.textures):
            raise ValueError(f"{role}: missing AOT2 texture {texture_id}")
        path, number = self.location(self.textures[texture_id])
        g1t = record(self.folder / path, number)
        if g1t[:8] != b"GT1G0600":
            raise ValueError(f"{role}: unsupported G1T in {path}[{number}]")
        return {
            "id": model_id, "label": self.labels[model_id].split(",", 1)[1].strip(),
            "edit_table_offset": row, "model_lookup_rva": rva,
            "model_archive": archive, "model_index": entry,
            "model_sha256": sha256(data).hexdigest(),
            "texture_id": texture_id, "texture_archive": path, "texture_index": number,
            "texture_sha256": sha256(g1t).hexdigest(),
        }
