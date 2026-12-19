"""Read local AOT3 character tables, FDATA records and their original names.

The caller supplies the game root. This module does not write to the game
directory, export assets, load any executable, or open a game process.
"""

from dataclasses import dataclass
from functools import cached_property
import hashlib
import importlib.util
from pathlib import Path
import struct
import zlib

if __package__:
    from .archive_cipher import encrypt_entry
else:
    from archive_cipher import encrypt_entry


BUILD = "7025ed923ee5561d4102f3bcb33739039347076d05e8f7625da41d4d374fee13"
READER = "24b3310a8c55dca8b9016e1e53c69e37ed7e449ce754910722a054285ff75c63"
ARC_MAGIC = 0x9186A482


class ArchiveSet:
    """Use the user's existing AOT3 Game State reader for stock ARC entries."""

    def __init__(self, game: Path):
        root = Path(game)
        exe = root / "AOT3.exe"
        if hashlib.sha256(exe.read_bytes()).hexdigest() != BUILD:
            raise ValueError("Unsupported AOT3 build")
        reader = root / "aot3mods/mods/aot3-gamestate/namelayer.py"
        if not reader.is_file():
            raise FileNotFoundError(f"Install AlystriaAI's AOT3 Mod Loader with Game State: {reader}")
        source = reader.read_bytes()
        if hashlib.sha256(source).hexdigest() != READER:
            raise ValueError(f"Unsupported AOT3 Game State ARC reader. The tested reader is Game State 0.1.13 ({reader})")
        spec = importlib.util.spec_from_file_location("aot3_namelayer", reader)
        self._reader = importlib.util.module_from_spec(spec)
        # Execute the existing module from source without producing a .pyc there.
        exec(compile(source, str(reader), "exec"), vars(self._reader))
        self._context = self._reader.read_crypto(exe)
        if self._context is None:
            raise ValueError("Unsupported AOT3 Game State reader or game version")
        self.paths = [root / f"asset/archive/data{i}.arc" for i in range(5)]
        self.tables = []
        for p in self.paths:
            table = self._reader.arc_table(p)
            if not table:
                raise ValueError(f"Could not read ARC directory: {p}")
            self.tables.append(list(table.items()))

    def entry(self, archive: int, index: int, *, expected_hash: int | None = None) -> bytes:
        key, span = self.tables[archive][index]
        if expected_hash is not None and key != expected_hash:
            raise ValueError(f"Unexpected archive entry hash at {archive}/{index}")
        raw = self._reader.entry_bytes(self.paths[archive], span)
        if raw is None:
            raise ValueError(f"Entry unavailable or larger than Game State reader limit: {archive}/{index}")
        return self._reader.decrypt_entry(raw, self._context)

    def mod_entry(self, index: int, changed: bytes, *, verify=True) -> tuple[int, bytes]:
        """Wrap a replacement data0 table for the Mod Loader's ArcEntries API."""
        entry_hash, span = self.tables[0][index]
        if span[0] != len(changed):
            raise ValueError("Equipment ARC replacement must retain its stock table size")
        out = encrypt_entry(changed, self._context)
        if verify and self._reader.decrypt_entry(out, self._context) != changed:
            raise ValueError(f"Equipment ARC readback failed for entry {index}")
        return entry_hash, out

    @staticmethod
    def patch_archive_data(data: bytes, replacements: dict[int, bytes]) -> tuple[bytes, set[int]]:
        """Replace stored entries in an archive held in memory.

        The archive header, table and every unmodified entry are kept byte for
        byte. Replacement entries must have the stored entry's length.
        """
        if len(data) < 0x20:
            raise ValueError("Truncated AOT3 archive")
        magic, version, _header_size, entry_size, count, table_offset = (
            struct.unpack_from("<IIQIIQ", data, 0))
        if (magic != ARC_MAGIC or version != 1 or entry_size != 0x20 or
                table_offset < 0x20 or count > 1000000 or
                table_offset + count * 0x20 > len(data)):
            raise ValueError("Unsupported AOT3 archive")
        out = bytearray(data)
        found = set()
        for i in range(count):
            entry_hash, _flag, _pad, size, offset = struct.unpack_from(
                "<QIIQQ", data, table_offset + i * 0x20)
            if entry_hash not in replacements:
                continue
            replacement = replacements[entry_hash]
            if size != len(replacement) or offset > len(data) or size > len(data) - offset:
                raise ValueError(f"Archive entry {entry_hash:016x} has an unexpected size")
            out[offset:offset + size] = replacement
            found.add(entry_hash)
        return bytes(out), found

    def patch_archive(self, archive: int, entries) -> bytes:
        """Return a mountable archive with stock entries and additional ones.

        ``entries`` contains (entry hash, stored bytes) pairs as returned by
        mod_entry.  Existing entries with the same hash are replaced; the
        remaining entries of the archive are kept byte for byte.  The game
        mounts archives in name order, so a later patch archive of another
        File Mod still wins over this copy.
        """
        raw = self.paths[archive].read_bytes()
        magic, version, _header_size, entry_size, count, table_offset = (
            struct.unpack_from("<IIQIIQ", raw, 0))
        if (magic != ARC_MAGIC or version != 1 or entry_size != 0x20 or
                table_offset < 0x20 or table_offset + count * 0x20 > len(raw)):
            raise ValueError(f"Unsupported AOT3 archive {self.paths[archive]}")
        rows = []
        for i in range(count):
            entry_hash, flag, pad, size, offset = struct.unpack_from(
                "<QIIQQ", raw, table_offset + i * 0x20)
            if offset > len(raw) or size > len(raw) - offset:
                raise ValueError(f"Invalid archive entry in {self.paths[archive]}")
            rows.append([entry_hash, flag, pad, bytearray(raw[offset:offset + size])])
        by_hash = {row[0]: row for row in rows}
        for entry_hash, stored in entries:
            if entry_hash in by_hash:
                by_hash[entry_hash][3] = bytearray(stored)
            else:
                rows.append([entry_hash, 0xFFFFFFFF, 0, bytearray(stored)])
        data_start = (0x20 + len(rows) * 0x20 + 0x1F) & ~0x1F
        head = bytearray(data_start)
        struct.pack_into("<IIQIIQ", head, 0, ARC_MAGIC, 1, 0x20, 0x20, len(rows), 0x20)
        cursor = data_start
        for i, (entry_hash, flag, pad, stored) in enumerate(rows):
            struct.pack_into("<QIIQQ", head, 0x20 + i * 0x20,
                             entry_hash, flag, pad, len(stored), cursor)
            cursor = (cursor + len(stored) + 0x1F) & ~0x1F
        out = head
        for _, _, _, stored in rows:
            out.extend(bytes(-len(out) % 0x20))
            out.extend(stored)
        out.extend(bytes(-len(out) % 0x20))
        if len(out) != cursor:
            raise ValueError("Patched archive layout did not round trip")
        return bytes(out)


@dataclass(frozen=True, slots=True)
class ResourceEntry:
    path: Path
    offset: int
    length: int  # full stored IDRK record, including its header
    size: int  # decoded payload
    type_id: int
    rdb_offset: int
    rdb_length: int


class ResourceDB:
    """Index root.rdb FDATA entries. Multi-file assets with 17-byte locators
    and localized UI archives are outside the character reader's scope.
    """

    def __init__(self, game: Path, *, rdx_source: Path | None = None):
        self.root = Path(game) / "asset/fdata/release"
        rdb = (self.root / "root.rdb").read_bytes()
        rdx = (rdx_source or self.root / "root.rdx").read_bytes()
        if rdb[:8] != b"_DRK0000" or len(rdx) % 8:
            raise ValueError("Unsupported resource index")
        paths = {}
        for idx, mount, lang, name in struct.iter_unpack("<HBBI", rdx):
            if lang != 0xFF:
                continue
            folder = self.root if mount == 0xFF else self.root / f"MountPoint_{mount}"
            paths[idx] = folder / f"0x{name:08x}.fdata"
        self.entries: dict[int, ResourceEntry] = {}
        self.records: dict[int, bytes] = {}
        pos, _, count, self.name_id = struct.unpack_from("<4I", rdb, 8)
        self.header = rdb[:pos]
        last = -1
        for _ in range(count):
            magic, length, tail, size, _, key, typ = struct.unpack_from("<8sQQQIII", rdb, pos)
            end = pos + length
            if magic != b"IDRK0000" or length < 56 + tail or end > len(rdb) or key <= last:
                raise ValueError(f"Invalid RDB entry at {pos:#x}")
            last = key
            self.records[key] = rdb[pos:end]
            if tail == 13:
                _, offset, span, index, _ = struct.unpack_from("<HIIHB", rdb, end - tail)
                if index in paths:
                    self.entries[key] = ResourceEntry(paths[index], offset, span, size, typ, pos, length)
            pos = (end + 3) & ~3
        if pos != len(rdb):
            raise ValueError("Invalid RDB end")

    def raw(self, key: int) -> bytes:
        obj = self.entries[key]
        with obj.path.open("rb") as f:
            f.seek(obj.offset)
            data = f.read(obj.length)
        if len(data) != obj.length or len(data) < 56:
            raise ValueError(f"Truncated IDRK at {obj.path} + {obj.offset:#x}")
        sig, length, stored, size, _, ktid, typ = struct.unpack_from("<8sQQQIII", data)
        if (sig, length, size, ktid, typ) != (b"IDRK0000", obj.length, obj.size, key, obj.type_id):
            raise ValueError(f"FDATA and RDB disagree for {key:#x}")
        if stored > length - 56:
            raise ValueError(f"Invalid length for {key:#x}")
        if zlib.crc32(data[length - stored:]) != struct.unpack_from("<I", data, 48)[0]:
            raise ValueError(f"FDATA checksum mismatch for {key:#x}")
        return data

    def blob(self, key: int) -> bytes:
        data = self.raw(key)
        stored, size = struct.unpack_from("<QQ", data, 16)
        pos = len(data) - stored
        if not struct.unpack_from("<I", data, 44)[0] & 0x400000:
            if size != stored:
                raise ValueError(f"Unknown payload type at {key:#x}")
            return data[pos:]
        out = bytearray()
        while pos < len(data) - 2:
            if pos + 10 > len(data):
                raise ValueError(f"Truncated block header at {key:#x}")
            length = struct.unpack_from("<H", data, pos)[0]
            pos += 10
            if not length or pos + length > len(data):
                raise ValueError(f"Truncated compressed block at {key:#x}")
            out += zlib.decompress(data[pos : pos + length])
            pos += length
            if len(out) > size:
                raise ValueError(f"Unexpected decoded size for {key:#x}")
        if data[pos:] != b"\0\0" or len(out) != size:
            raise ValueError(f"Decoded size mismatch for {key:#x}")
        return bytes(out)

    @cached_property
    def names(self) -> dict[int, str]:
        raw = self.blob(self.name_id)
        if raw[:8] != b"_RNK0000":
            raise ValueError("Unknown name database")
        pos, _, count, size = struct.unpack_from("<4I", raw, 8)
        if size != len(raw):
            raise ValueError("Truncated name database")
        names = {}
        for _ in range(count):
            sig, length, key, n, first = struct.unpack_from("<8sIIII", raw, pos)
            end = pos + length
            if sig != b"IRNK0000" or not n or not 20 + n * 4 <= first < length or end > size:
                raise ValueError(f"Malformed name at {pos:#x}")
            name = raw[pos + first : raw.index(b"\0", pos + first, end)].decode("utf8")
            names[key] = name.replace("［", "[").replace("］", "]")
            pos = (end + 3) & ~3
        return names
