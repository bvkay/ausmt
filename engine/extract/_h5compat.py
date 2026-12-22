#!/usr/bin/env python3
"""Whether HDF5 1.10 can read a file, judged from the versions the file stores.

A reader refuses a datatype or layout version newer than it knows, so a build host on a newer
HDF5 than its readers can write a file whose arrays, tables or attributes they cannot read. This
module reads the stored versions, so a build can prove what it wrote without an old library to
read it back with. It judges format versions only: it does not read array contents, and damage
that crashes the HDF5 library itself ends the process.
"""
from __future__ import annotations

import mmap
import struct
from pathlib import Path

# The versions a file written under the HDF5 1.10 format bound carries. HDF5 1.14 reads both and
# refuses version 5 of either, which HDF5 2 writes for compound, enumerated and array datatypes and
# for tables when asked for its newest format.
DATATYPE_MAX = 3
LAYOUT_MAX = 4

_SIGNATURE = b"\x89HDF\r\n\x1a\n"
_DATATYPE, _LAYOUT, _CONTINUATION = 0x03, 0x08, 0x10
_SHARED = 0x02
_VIRTUAL = 3
_ENCODED_DATATYPE = b"\x03\x00"
_UNREADABLE = (OSError, ValueError, RuntimeError, KeyError, IndexError, TypeError, struct.error)


class HeaderError(ValueError):
    """The file holds an object header or a datatype this module cannot read."""


def _text(name) -> str:
    """A name as a finding prints it; h5py gives a name that is not UTF-8 as bytes.

    For printing only. Two names can print alike, so nothing is keyed by this text."""
    return name.decode("utf-8", "replace") if isinstance(name, bytes) else name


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
    """Yield (type, flags, data) for each message of the object header at `addr`."""
    if raw[addr:addr + 4] == b"OHDR":
        if raw[addr + 4] != 2:
            raise HeaderError(f"object header version {raw[addr + 4]} at {addr}")
        return _messages_v2(raw, addr, size_of_offsets, size_of_lengths)
    if raw[addr] == 1:
        return _messages_v1(raw, addr, size_of_offsets, size_of_lengths)
    raise HeaderError(f"no object header at {addr}")


def dataset_message_versions(path) -> dict:
    """The datatype and layout message versions of every dataset in an HDF5 file.

    Read from the bytes of each object header (version 1 and 2 headers of the HDF5 file format
    specification), because the layout version has no API. Returns {dataset name as h5py gives
    it: (datatype version, layout version)}. A version is None where the header has no such
    message; the datatype is "shared" where it is stored elsewhere, and the layout is "virtual"
    for a virtual dataset, whose mapping lies outside the header. Raises HeaderError where the
    file is not HDF5 or a header cannot be parsed."""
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
                    layout = "virtual" if data[0] >= 3 and data[1] == _VIRTUAL else data[0]
            out[name] = (datatype, layout)
    return out


def _stored_version(type_id) -> int:
    """The version a datatype was stored under, read from its H5Tencode form."""
    encoded = type_id.encode()
    if encoded[:2] != _ENCODED_DATATYPE:
        raise HeaderError(f"encoded datatype starts {encoded[:2].hex()}")
    return encoded[2] >> 4


def attribute_datatype_versions(path) -> list:
    """The stored datatype version of each attribute and committed datatype in a file.

    H5Tencode writes a datatype back with the version it was stored under, so no attribute
    storage is parsed. Returns one (object name, attribute name, version) for each attribute of
    the root, a group, a dataset or a committed datatype, and one (name, None, version) for each
    committed datatype, with names as h5py gives them. Raises HeaderError where a datatype does
    not encode in the form this module reads."""
    import h5py  # noqa: PLC0415  (the module stays importable where h5py is absent)
    out: list = []
    with h5py.File(path, "r") as f:

        def visit(name, obj):
            if isinstance(obj, h5py.Datatype):
                out.append((name, None, _stored_version(obj.id)))
            for index in range(h5py.h5a.get_num_attrs(obj.id)):
                attribute = h5py.h5a.open(obj.id, index=index)
                out.append((name, attribute.name, _stored_version(attribute.get_type())))

        visit("", f)
        f.visititems(visit)
    return out


def beyond_hdf5_110(path) -> list[str]:
    """Why HDF5 1.10 cannot read a file's stored formats, one line each; else [].

    Anything whose version cannot be established is reported, never passed: this is a gate. It
    judges format versions, not whether the contents of an array are intact.

    Args:
        path: The HDF5 file.

    Returns:
        One line per dataset that carries a datatype message above version 3, a layout message
        above version 4, a shared datatype, a virtual layout, or no datatype or layout message;
        and one per attribute or committed datatype stored above datatype version 3. A file that
        cannot be read gives one line saying so.
    """
    try:
        datasets = dataset_message_versions(path)
        others = attribute_datatype_versions(path)
    except _UNREADABLE as e:
        return [f"cannot be judged: {type(e).__name__}: {e}"]
    problems = []
    for name, (datatype, layout) in datasets.items():
        if not isinstance(datatype, int) or not isinstance(layout, int):
            problems.append(f"/{_text(name)}: datatype message {datatype}, layout message "
                            f"{layout}: cannot be judged")
        elif datatype > DATATYPE_MAX or layout > LAYOUT_MAX:
            problems.append(f"/{_text(name)}: datatype message version {datatype}, layout "
                            f"message version {layout}; HDF5 1.10 reads up to {DATATYPE_MAX} "
                            f"and {LAYOUT_MAX}")
    problems.sort()
    found = []
    for name, attribute, datatype in others:
        if datatype > DATATYPE_MAX:
            where = "/" + _text(name) + ("" if attribute is None else "@" + _text(attribute))
            found.append(f"{where}: datatype version {datatype}; HDF5 1.10 reads up to "
                         f"{DATATYPE_MAX}")
    return problems + sorted(found)
