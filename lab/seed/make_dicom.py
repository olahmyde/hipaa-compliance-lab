"""Build a tiny synthetic DICOM image (standard library only).

DICOM is the file format and network protocol for medical images. A file holds
the picture plus tagged metadata: the patient's name, ID, birth date, the
referring doctor, the hospital. That metadata is ePHI, which is why an open
PACS is a HIPAA problem. Everything this module writes is made up.

As a script:  python3 make_dicom.py out.dcm "Thornton^Maya" HP-1001 19840312 F
As a module:  build(...) returns the file's bytes (used by generate.py)
"""
import math
import struct
import sys
import uuid

LONG_VRS = {"OB", "OW", "SQ", "UN", "UT"}  # value types with a 4-byte length field


def uid():
    return "2.25." + str(uuid.uuid4().int)  # a valid, unique DICOM UID


def element(group, elem, vr, value):
    if isinstance(value, str):
        value = value.encode("ascii", "replace")
        value += (b"\0" if vr == "UI" else b" ") * (len(value) % 2)  # values must be even length
    head = struct.pack("<HH", group, elem) + vr.encode()
    if vr in LONG_VRS:
        return head + b"\0\0" + struct.pack("<I", len(value)) + value
    return head + struct.pack("<H", len(value)) + value


def us(n):
    return struct.pack("<H", n)


def picture(size, variant):
    """A soft grey shape that differs a little per image, so studies don't look identical."""
    cx, cy = size / 2 + (variant % 5 - 2) * 6, size / 2 + (variant % 3 - 1) * 6
    return bytes(
        max(0, min(255, int(225 - 1.5 * math.hypot(x - cx, y - cy) + 22 * math.sin((x + variant * 7) / 9))))
        for y in range(size) for x in range(size)
    )


def build(name, patient_id, birth, sex, modality="CR", description="CHEST PA SYNTHETIC",
          study_date="20261130", study_uid=None, series_uid=None, instance=1,
          accession="", referring="", body_part="", variant=0):
    sop_class = "1.2.840.10008.5.1.4.1.1.7"  # Secondary Capture Image Storage
    sop_instance = uid()
    size = 128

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
        element(0x0008, 0x0020, "DA", study_date),
        element(0x0008, 0x0050, "SH", accession),
        element(0x0008, 0x0060, "CS", modality),
        element(0x0008, 0x0080, "LO", "Harbor Point General Hospital"),
        element(0x0008, 0x0090, "PN", referring),
        element(0x0008, 0x1030, "LO", description),
        element(0x0010, 0x0010, "PN", name),
        element(0x0010, 0x0020, "LO", patient_id),
        element(0x0010, 0x0030, "DA", birth),
        element(0x0010, 0x0040, "CS", sex),
        element(0x0018, 0x0015, "CS", body_part),
        element(0x0020, 0x000D, "UI", study_uid or uid()),
        element(0x0020, 0x000E, "UI", series_uid or uid()),
        element(0x0020, 0x0010, "SH", "1"),
        element(0x0020, 0x0011, "IS", "1"),
        element(0x0020, 0x0013, "IS", str(instance)),
        element(0x0028, 0x0002, "US", us(1)),
        element(0x0028, 0x0004, "CS", "MONOCHROME2"),
        element(0x0028, 0x0010, "US", us(size)),
        element(0x0028, 0x0011, "US", us(size)),
        element(0x0028, 0x0100, "US", us(8)),
        element(0x0028, 0x0101, "US", us(8)),
        element(0x0028, 0x0102, "US", us(7)),
        element(0x0028, 0x0103, "US", us(0)),
        element(0x7FE0, 0x0010, "OB", picture(size, variant)),
    ])
    return b"\0" * 128 + b"DICM" + meta + data


if __name__ == "__main__":
    out, name, pid, birth, sex = sys.argv[1:6]
    with open(out, "wb") as f:
        f.write(build(name, pid, birth, sex))
