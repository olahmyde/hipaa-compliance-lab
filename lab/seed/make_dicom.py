"""Write a tiny synthetic DICOM image (standard library only).

usage: python3 make_dicom.py out.dcm "Thornton^Maya" HP-1001 19840312 F

DICOM is the file format and network protocol for medical images. A file holds
the picture plus tagged metadata, including the patient's name, ID and birth
date. That metadata is ePHI, which is why an open PACS is a HIPAA problem.
Everything this script writes is made up.
"""
import math
import struct
import sys
import uuid

# Value representations that use a 4-byte length field in explicit-VR encoding.
LONG_VRS = {"OB", "OW", "SQ", "UN", "UT"}


def uid():
    return "2.25." + str(uuid.uuid4().int)  # a valid, unique DICOM UID


def element(group, elem, vr, value):
    if isinstance(value, str):
        value = value.encode("ascii")
        value += (b"\0" if vr == "UI" else b" ") * (len(value) % 2)  # values must be even length
    head = struct.pack("<HH", group, elem) + vr.encode()
    if vr in LONG_VRS:
        return head + b"\0\0" + struct.pack("<I", len(value)) + value
    return head + struct.pack("<H", len(value)) + value


def us(n):
    return struct.pack("<H", n)


def main(out, name, pid, birth, sex):
    sop_class = "1.2.840.10008.5.1.4.1.1.7"  # Secondary Capture Image Storage
    sop_instance = uid()
    size = 128

    # A soft round "scan": brighter in the middle, darker at the edges.
    pixels = bytes(
        max(0, min(255, int(230 - 1.6 * math.hypot(x - size / 2, y - size / 2) + 25 * math.sin(x / 9))))
        for y in range(size) for x in range(size)
    )

    meta = b"".join([
        element(0x0002, 0x0001, "OB", b"\0\1"),
        element(0x0002, 0x0002, "UI", sop_class),
        element(0x0002, 0x0003, "UI", sop_instance),
        element(0x0002, 0x0010, "UI", "1.2.840.10008.1.2.1"),  # Explicit VR Little Endian
        element(0x0002, 0x0012, "UI", "2.25.1"),
    ])
    meta = element(0x0002, 0x0000, "UL", struct.pack("<I", len(meta))) + meta

    data = b"".join([  # tags must be in ascending order
        element(0x0008, 0x0016, "UI", sop_class),
        element(0x0008, 0x0018, "UI", sop_instance),
        element(0x0008, 0x0020, "DA", "20261130"),
        element(0x0008, 0x0060, "CS", "CR"),
        element(0x0008, 0x0080, "LO", "Harbor Point General Hospital"),
        element(0x0008, 0x1030, "LO", "CHEST PA SYNTHETIC"),
        element(0x0010, 0x0010, "PN", name),
        element(0x0010, 0x0020, "LO", pid),
        element(0x0010, 0x0030, "DA", birth),
        element(0x0010, 0x0040, "CS", sex),
        element(0x0020, 0x000D, "UI", uid()),
        element(0x0020, 0x000E, "UI", uid()),
        element(0x0020, 0x0010, "SH", "1"),
        element(0x0020, 0x0011, "IS", "1"),
        element(0x0020, 0x0013, "IS", "1"),
        element(0x0028, 0x0002, "US", us(1)),
        element(0x0028, 0x0004, "CS", "MONOCHROME2"),
        element(0x0028, 0x0010, "US", us(size)),
        element(0x0028, 0x0011, "US", us(size)),
        element(0x0028, 0x0100, "US", us(8)),
        element(0x0028, 0x0101, "US", us(8)),
        element(0x0028, 0x0102, "US", us(7)),
        element(0x0028, 0x0103, "US", us(0)),
        element(0x7FE0, 0x0010, "OB", pixels),
    ])

    with open(out, "wb") as f:
        f.write(b"\0" * 128 + b"DICM" + meta + data)


if __name__ == "__main__":
    main(*sys.argv[1:6])
