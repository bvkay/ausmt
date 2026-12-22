#!/usr/bin/env python3
"""Which HDF5 releases can read a file, judged from the file's own dataset headers.

An HDF5 library writes each dataset's datatype and layout as versioned header messages, and a
reader refuses a message version newer than it knows. A build host on a newer HDF5 than its readers
can therefore write a file that opens and lists its groups, yet whose arrays and tables cannot be
read. This module reads the two message versions of every dataset straight from the file's bytes,
so a build can prove what it wrote without an old library to read it back with.

The limits are the versions a file written under the HDF5 1.10 format bound carries: datatype
message 3 and layout message 4. HDF5 1.14 reads both and refuses version 5 of either, which HDF5 2
writes for compound datatypes and for tables when asked for its newest format.

Needs h5py to walk the file and to give each dataset's header address; the header is then parsed
from the bytes, following the HDF5 file format specification for version 1 and version 2 object
headers.
"""
from __future__ import annotations

import mmap
import struct
from pathlib import Path

DATATYPE_MAX = 3
LAYOUT_MAX = 4

_SIGNATURE = b"\x89HDF\r\n\x1a\n"
_DATATYPE, _LAYOUT, _CONTINUATION = 0x03, 0x08, 0x10
_SHARED = 0x02


class HeaderError(ValueError):
    """The bytes at a dataset's header address are not an object header this module can read."""


def _continuation(data: bytes, size_of_offsets: int, size_of_lengths: int) -> tuple[int, int]:
    offset = int.from_bytes(data[:size_of_offsets], "little")
    length = int.from_bytes(data[size_of_offsets:size_of_offsets + size_of_lengths], "little")
    return offset, length


def _messages_v2(raw, addr: int, size_of_offsets: int, size_of_lengths: int):
    flags = raw[addr + 5]
    p = addr + 6 + (16 if flags & 0x20 else 0) + (4 if flags & 0x10 else 0)
    width = 1 << (flags & 0x03)
    size = int.from_bytes(raw[p:p + width], "little")
    p += width
    order = 2 if flags & 0x04 else 0
    blocks = [(p, p + size)]
    while blocks:
        p, end = blocks.pop(0)
        while p + 4 + order <= end:
            mtype, msize, mflags = raw[p], struct.unpack_from("<H", raw, p + 1)[0], raw[p + 3]
            start = p + 4 + order
            data = bytes(raw[start:start + msize])
            if mtype == _CONTINUATION:
                offset, length = _continuation(data, size_of_offsets, size_of_lengths)
                if raw[offset:offset + 4] != b"OCHK":
                    raise HeaderError(f"continuation block at {offset} has no OCHK signature")
                blocks.append((offset + 4, offset + length - 4))
            yield mtype, mflags, data
            p = start + msize


def _messages_v1(raw, addr: int, size_of_offsets: int, size_of_lengths: int):
    count = struct.unpack_from("<H", raw, addr + 2)[0]
    size = struct.unpack_from("<I", raw, addr + 8)[0]
    blocks = [(addr + 16, addr + 16 + size)]
    seen = 0
    while blocks and seen < count:
        p, end = blocks.pop(0)
        while p + 8 <= end and seen < count:
            mtype, msize, mflags = struct.unpack_from("<HHB", raw, p)
            data = bytes(raw[p + 8:p + 8 + msize])
            seen += 1
            if mtype == _CONTINUATION:
                offset, length = _continuation(data, size_of_offsets, size_of_lengths)
                blocks.append((offset, offset + length))
            yield mtype, mflags, data
            p += 8 + msize


def _messages(raw, addr: int, size_of_offsets: int, size_of_lengths: int):
    """Yield (type, flags, data) for each header message of the object header at `addr`."""
    if raw[addr:addr + 4] == b"OHDR":
        if raw[addr + 4] != 2:
            raise HeaderError(f"object header version {raw[addr + 4]} at {addr}")
        return _messages_v2(raw, addr, size_of_offsets, size_of_lengths)
    if raw[addr] == 1:
        return _messages_v1(raw, addr, size_of_offsets, size_of_lengths)
    raise HeaderError(f"no object header at {addr}")


def dataset_message_versions(path) -> dict:
    """The datatype and layout message versions of every dataset in an HDF5 file.

    Args:
        path: The HDF5 file.

    Returns:
        {dataset path: (datatype version, layout version)}. A version is None where the header
        carries no such message, and the datatype version is "shared" where the message points at
        a datatype stored elsewhere in the file, which this module does not follow.

    Raises:
        HeaderError: The file is not HDF5, or a dataset's header cannot be parsed.
    """
    import h5py  # noqa: PLC0415  (the module stays importable where h5py is absent)
    out: dict = {}
    with open(path, "rb") as fh, mmap.mmap(fh.fileno(), 0, access=mmap.ACCESS_READ) as raw:
        if raw[:8] != _SIGNATURE:
            raise HeaderError(f"{Path(path).name} does not start with the HDF5 signature")
        size_of_offsets, size_of_lengths = (raw[9], raw[10]) if raw[8] >= 2 else (raw[13], raw[14])
        with h5py.File(path, "r") as f:
            addresses: dict = {}

            def visit(name, obj):
                if isinstance(obj, h5py.Dataset):
                    addresses[name] = h5py.h5o.get_info(obj.id).addr

            f.visititems(visit)
        for name, addr in addresses.items():
            datatype = layout = None
            for mtype, mflags, data in _messages(raw, addr, size_of_offsets, size_of_lengths):
                if mtype == _DATATYPE:
                    datatype = "shared" if mflags & _SHARED else data[0] >> 4
                elif mtype == _LAYOUT:
                    layout = data[0]
            out[name] = (datatype, layout)
    return out


def beyond_hdf5_110(path) -> list[str]:
    """Why HDF5 1.10 could not read every dataset of a file, one line per dataset; [] when it can.

    A dataset whose versions cannot be established is reported, never passed: this is a gate.

    Args:
        path: The HDF5 file.

    Returns:
        One line per dataset that carries a datatype message above version 3, a layout message
        above version 4, a shared datatype, or no datatype or layout message at all. A file that
        cannot be parsed gives one line saying so.
    """
    try:
        versions = dataset_message_versions(path)
    except (HeaderError, OSError, struct.error, IndexError) as e:
        return [f"cannot be judged: {type(e).__name__}: {e}"]
    problems = []
    for name, (datatype, layout) in sorted(versions.items()):
        if not isinstance(datatype, int) or layout is None:
            problems.append(f"/{name}: datatype message {datatype}, layout message {layout}: "
                            f"cannot be judged")
        elif datatype > DATATYPE_MAX or layout > LAYOUT_MAX:
            problems.append(f"/{name}: datatype message version {datatype}, layout message "
                            f"version {layout}; HDF5 1.10 reads up to {DATATYPE_MAX} and "
                            f"{LAYOUT_MAX}")
    return problems
