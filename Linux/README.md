# Patched BepInEx files for native Linux

BepInEx 6.0.0-be.793 (the newest build) crashes the native Linux version of STAGE TOUR. The Linux release zip replaces two of its files, built from the sources and patches in this folder.

| File | Upstream | Change | License |
|---|---|---|---|
| `BepInEx/core/Il2CppInterop.Runtime.dll` | [Il2CppInterop](https://github.com/BepInEx/Il2CppInterop) 1.5.3, commit `dbda1cb` | [`il2cppinterop-1.5.3-elf-thunk.patch`](il2cppinterop-1.5.3-elf-thunk.patch) | LGPL-3.0, [text](licenses/Il2CppInterop-LICENSE.txt) |
| `BepInEx/core/libdobby.so` | [Dobby](https://github.com/BepInEx/Dobby) as shipped in BepInEx be.793 | [`patch-libdobby.py`](patch-libdobby.py) | Apache-2.0, [text](licenses/Dobby-LICENSE.txt) |

## Il2CppInterop: startup crash

To find `MetadataCache::GetTypeInfoFromTypeDefinitionIndex`, Il2CppInterop follows the call chain from `il2cpp_image_get_class` and skips functions that only jump onward. On GCC builds, `GetTypeInfoFromHandle` ends with two tail jumps to the same function, one per division path. Il2CppInterop counted two jumps, stopped one function early, and hooked a function that takes a handle as if it took an index. The game crashed on the first type lookup. The patch counts distinct jump targets.

Il2CppInterop 1.6.0 fixes this upstream ([#296](https://github.com/BepInEx/Il2CppInterop/pull/296)). Once a BepInEx build ships 1.6.0 or newer, you can drop the patched DLL.

To rebuild it:

```bash
git clone https://github.com/BepInEx/Il2CppInterop && cd Il2CppInterop
git checkout dbda1cb353b0f4253345dc45136d170b9e50a5a0
git apply /path/to/il2cppinterop-1.5.3-elf-thunk.patch
dotnet build Il2CppInterop.Runtime -c Release
```

## Dobby: random crash while songs load

Dobby maps the pages that hold its hook trampolines with `MAP_FIXED` at addresses near the hooked code. Its free-space search can pick an address inside memory .NET has reserved for the GC heap, and `MAP_FIXED` silently replaces that reservation. Once the heap grows into the page, the GC writes objects over the hooks' jump slots, and the next call through a hook jumps to garbage. It happens at random, most often during CSL's song scan, which allocates a lot.

`patch-libdobby.py` adds `MAP_FIXED_NOREPLACE` to that `mmap` call. The kernel then refuses an address that's taken, and Dobby moves on to the next gap. The script only patches the be.793 `libdobby.so`, checked by SHA-256, and keeps the original as `libdobby.so.orig`.
