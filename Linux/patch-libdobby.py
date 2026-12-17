#!/usr/bin/env python3
"""Patch BepInEx be.793's Linux libdobby.so to map hook pages with MAP_FIXED_NOREPLACE.

Dobby's OSMemory::Allocate passes MAP_FIXED whenever it asks for a page near the hooked code.
Its free-space search can pick an address that .NET has already reserved for the GC heap,
and MAP_FIXED silently replaces that reservation. Once the heap grows into the page, the GC
overwrites the hooks' jump slots and the game crashes at random, usually while CSL loads songs.

This patch sends the mmap call through a 16-byte stub in the code segment's padding that adds
MAP_FIXED_NOREPLACE (0x100000) whenever MAP_FIXED (0x10) is set. The kernel then refuses a taken
address with EEXIST, and Dobby moves on to the next free gap, which it already does when mmap fails.

Usage: python3 patch-libdobby.py BepInEx/core/libdobby.so
The original is kept as libdobby.so.orig.
"""
import hashlib
import shutil
import struct
import sys

ORIGINAL_SHA256 = "143207e7797d859dafe4d3d0b56ae2cf1a165b392968538afb7ae0af186bb8d5"  # be.793 (dbc82f0)
PATCHED_SHA256 = "97a14fbe8ec064d3876bf34b2a3f6328bf1f3127fd9512bd1c09ac08381779c6"

CALL = 0xFF11      # call mmap@plt inside OSMemory::Allocate
MMAP_PLT = 0xBE60
CAVE = 0x11600     # zero padding after the end of the R E segment (file offset == vaddr)


def main(path):
    data = bytearray(open(path, "rb").read())
    digest = hashlib.sha256(data).hexdigest()
    if digest == PATCHED_SHA256:
        print("Already patched.")
        return
    if digest != ORIGINAL_SHA256:
        sys.exit("Unknown libdobby.so (expected the one from BepInEx be.793). Not patching.")

    assert data[CALL] == 0xE8 and struct.unpack("<i", data[CALL + 1:CALL + 5])[0] + CALL + 5 == MMAP_PLT
    assert not any(data[CAVE:CAVE + 16])

    stub = bytes([
        0xF6, 0xC1, 0x10,                    # test cl, 0x10          ; MAP_FIXED requested?
        0x74, 0x06,                          # je   +6
        0x81, 0xC9, 0x00, 0x00, 0x10, 0x00,  # or   ecx, 0x100000     ; add MAP_FIXED_NOREPLACE
        0xE9,                                # jmp  mmap@plt
    ]) + struct.pack("<i", MMAP_PLT - (CAVE + 16))
    data[CAVE:CAVE + 16] = stub
    data[CALL + 1:CALL + 5] = struct.pack("<i", CAVE - (CALL + 5))

    # Grow the R E LOAD segment so the stub is part of it.
    phoff = struct.unpack("<Q", data[0x20:0x28])[0]
    phentsize, phnum = struct.unpack("<HH", data[0x36:0x3A])
    for i in range(phnum):
        o = phoff + i * phentsize
        p_type, p_flags, p_offset = struct.unpack("<IIQ", data[o:o + 16])
        if p_type == 1 and p_flags == 5:
            size = CAVE + 16 - p_offset
            data[o + 32:o + 48] = struct.pack("<QQ", size, size)

    assert hashlib.sha256(data).hexdigest() == PATCHED_SHA256
    shutil.copy2(path, path + ".orig")
    open(path, "wb").write(data)
    print("Patched. Original saved as " + path + ".orig")


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    main(sys.argv[1])
