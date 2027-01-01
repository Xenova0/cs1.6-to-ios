# Metamod + AMX Mod X 1.10 for iOS: study, changes, status

This file records what was studied in the Android reference, what changed for
the iOS port, and what is verified. **No IPA was built in this workspace**: it
is a Linux machine without Xcode, the iOS SDK, `codesign` or a device. All iOS
build, simulator and device steps below are prepared but unrun. See
"Status" at the end.

---

## 1. Android reference study (amirwolf5122/cs16-amxx-android)

### Chain

```
Xash3D FWGS (patched engine/common/lib_common.c)
  -> loads addons/metamod/dlls/libmetamod_android_<arch>.so instead of libserver
      -> Metamod (libmetamod_android_<arch>.so)
          -> AMX Mod X core libmm_amxmodx.so (from metamod plugins.ini)
              -> modules libamxx_*.so (addons/amxmodx/modules)
              -> plugins addons/amxmodx/plugins/*.amxx
```

On Android 10+ the game dir is on shared storage, where `dlopen` is blocked.
The engine copies `addons/{metamod/dlls,amxmodx/dlls,amxmodx/modules}/*.so`
into an app-private directory, strips the ABI suffix (`_arm64`), and passes
`MM_GAMEDLL`, `MM_GAMELIBDIR`, `MM_ADDONS_ROOT` to Metamod through the
environment. The reference engine patch only enters this code on `XASH_LINUX`.

### Files under `patches/` and `scripts/`

`patches/` is small; most of the work lives in the modified source trees
(`xash3d-fwgs-master/`, `amxmodx-FWGS/`, `metamod-fwgs/`, `metamod-p-velaron/`)
and in `glue/`.

| File | Target | What it does |
|---|---|---|
| `patches/xash3d/0001-device-fixes.patch` | engine Android Java app | `CompilerDialogFragment.kt` / `FullCompilerDialogFragment.kt`: report compile OK only if the `.amxx` is >= 256 bytes; delete 36-byte stubs. |
| `patches/cs16client/0001-device-fixes.patch` | cs16-client | empty (no changes). |
| `patches/filesystem/README.md` | filesystem_stdio | "identical to upstream, no patch needed". |
| `scripts/build_native.sh` | build glue | top-level driver for the native builds. |
| `scripts/battery_test.sma`, `battery_test_host.sma`, `zp_test_host.sma`, `svc29_test.sma`, `fakeplayer_driver.sma`, `lz_driver.sma`, `mod_battery_compile.sh`, `zp_test_host.amxx`, `battery_test*.amxx` | plugins / tests | test plugins and compiled `.amxx` used by CI to check the chain. |
| `scripts/fetch_upstream.sh`, `fetch_amxx_version.sh` | CI | fetch pinned upstream sources. |
| `scripts/gen_device_patches.py`, `patch_v30_motd_*.py`, `patch_zp43_64bit_offsets.py`, `make_delta_lst.py` | cs16-client / engine | regenerate device patches, MOTD Java/C, 64-bit offsets for Zombie Plague 4.3. |
| `scripts/run_host_test.sh`, `run_cstrike_host_test.sh`, `run_changelevel_test.sh`, `run_mod_gate.sh`, `zthrun.sh`, `bisect_zth.sh` | CI host chain | build and run Metamod->AMXX->modules->plugins natively on an arm64 Linux runner. |
| `scripts/make_test_content.sh`, `make_minimal_{map,models,wad}.py` | CI test content | generate minimal `cstrike` content without Valve files. |
| `scripts/dyna_tramp_test.c`, `segv_probe.c`, `segvtrace.c`, `prof_sampler.c`, `smc_repro.cpp` | arm64 debugging | trampoline (hamsandwich/dynamic natives) probes and crash tools. |
| `glue/build_amxx.sh` + `glue/Android.mk` + `glue/XASH3D_CONFIG.mk` + `glue/Application.mk` | AMXX core + modules | ndk-build driver. Includes `amxmodx` core and modules engine, fun, fakemeta, cstrike, csx, nvault, sockets, regex, geoip, sqlite, json, hamsandwich, cs_ham_bots_api. |
| `glue/build_metamod.sh` | Metamod-P | plain clang++ build for arm64 and armv7, `-static-libstdc++`, `-fvisibility=hidden`, sources listed explicitly. |
| `glue/build_amxxpc.sh`, `glue/amxxpc/` | on-device compiler | `libamxxpc.so` (NDK) using `compiler/libpc300` + `compiler/amxxpc`. |
| `glue/build_amxxpc_host.sh` | host compiler | same as above for Linux x86_64 with gcc (compiles `.sma` on the build host / CI). |
| `glue/build_host_chain.sh` | host test chain | builds core + all modules + Metamod-P + hlsdk-portable server for the host with `-D__ANDROID__` (no real Android headers). |
| `glue/compat_types.h`, `glue/FileSystem.h`, `glue/android_shim/` | headers | Sequence structs for NDK r29; `FileSystem.h` shim to `filesystem.h`; missing bionic headers. |
| `glue/trampoline/` | hamsandwich | hand-written arm64/armv7 trampoline shim replacing libffcall. |
| `glue/make_addons_zips.sh` | packaging | copies `.so` files into `stage/{cstrike,valve}/addons/...`, adds `gamedata/`, GeoIP db, then zips with the game-dir prefix (`cstrike/...`, `valve/...`). |
| `glue/hlsdk-portable-motd.patch`, `host_regamedll_stub.cpp`, `host_v33_hook_callbacks.cpp` | host tests | MOTD and ReGameDLL hacks for the Linux test chain. |

### Engine patch (metamod loading)

`ref/xash3d-fwgs-master/engine/common/lib_common.c` adds `COM_AMXX_MkDirP`,
`COM_AMXX_CopyFile`, `COM_AMXX_CopyTree`, `COM_AMXX_Setup`. In the
`LIBRARY_SERVER` case of `COM_GetCommonLibraryPath` it calls `COM_AMXX_Setup`
and, if that returns true, overwrites `out` with the Metamod `.so` path.
`COM_AMXX_Setup`:

1. returns false when `XASH3D_DISABLE_AMXX` is set;
2. copies `addons/metamod/dlls`, `addons/amxmodx/dlls`,
   `addons/amxmodx/modules` `*.so` files into a private root, skipping other
   ABIs and renaming `libX_arm64.so` -> `libX.so` for AMXX files;
3. picks the Metamod `.so` for `Q_buildarch()`;
4. sets `MM_GAMEDLL` (engine's real server lib, resolved absolute; never a
   path containing "metamod", to avoid recursion), `MM_GAMELIBDIR`,
   `MM_ADDONS_ROOT`, `XASH3D_AMXX_TRIED`;
5. prints `AMX Mod X support enabled, metamod at ..., gamedll ...`.

### Pointer side table (32-bit cells on 64-bit)

`ref/amxmodx-FWGS/amxmodx/amx.h` defines `AMX_CELL_TOO_SMALL` when
`__SIZEOF_POINTER__ > (PAWN_CELL_SIZE/8)` (or LP64/arm64). `amx.cpp` then:

* `RELOC_ABS`/`RELOC_VALUE` become no-ops and `JUMPABS` stays "offset from
  code base" (`PAWN_CELL_SIZE==16 || AMX_CELL_TOO_SMALL`);
* the GNU "labels as values" threaded interpreter is not compiled; the ANSI
  switch interpreter runs instead (code cells cannot hold label addresses);
* the `amx_BrowseRelocate` opcode-list scan and opcode pointer rewrite are
  skipped;
* `amx_nativeptr_table` (append-only vector) stores `AMX_NATIVE` pointers;
  `amx_Register` / `amx_Reregister` / `amx_InitNative` store a 1-based id in
  the 4-byte `AMX_FUNCSTUB.address` cell and `amx_Callback` looks it up;
* a NULL native returns `AMX_ERR_NOTFOUND` instead of calling NULL.

`optimizer.cpp` skips the native-call-to-float-opcode rewrite. Other files get
small crash fixes for 64-bit hosts with 32-bit cells (e.g. `file.cpp` hands
out small integer file handles instead of `FileObject*`).

### Modules and on-device compiler

Module list: amxmodx (core), engine, fun, fakemeta, cstrike, csx, nvault,
sockets, regex, geoip, sqlite, json, hamsandwich, cs_ham_bots_api. The last one
is a library anchor; its natives come from a `.amxx` plugin. `amxxpc` is built
from `compiler/libpc300` (static lib `libpc300`, AMX_ANSIONLY) plus the
`compiler/amxxpc` driver; on Android it is a shared library with a Java/CLI
shim, in the `stage/.../scripting` tree `.sma` sources and `amxxpc` binaries
are shipped too.

### Android signing and bundling

Engine APK: auto debug keystore. Game APK: `cs16client.keystore`
(`xash3damxx`, alias `cs16client`). Native `.so` files are packed inside the
APKs/assets and, for addons, in `out/cstrike-addons.zip` and
`out/valve-addons.zip` with the game directory prefix; the apps extract them
into the Xash directory. On Android the libraries are signed as part of the
APK, not separately.

### iOS differences that matter

* iOS can `dlopen` only code inside the **signed app bundle**; the game dir is
  `Documents`. So addons and Metamod/AMXX dylibs must live in the bundle
  (`CS16.app/cstrike/addons/...`); the private-copy step is not needed and not
  possible.
* No `RTLD_DEEPBIND`, no `/proc`, Mach-O not ELF.
* No executable memory for arbitrary code: hamsandwich trampolines and
  AMXX dynamic natives (`register_native`) need RWX pages. `register_native`
  is stubbed to fail cleanly; hamsandwich is not ported.
* The port signs everything ad-hoc (`codesign --force --sign -`); Sideloadly,
  AltStore or TrollStore re-sign the app and every nested dylib with the
  user's identity on install. A development-team build in Xcode embeds the
  team profile into all bundle Mach-O files automatically.

---

## 2. Sources and decisions

* `alliedmodders/amxmodx` master @ `b15db38` = 1.10.0.5491 (submodule
  `public/amtl` initialised).
* `FWGS/metamod-fwgs` master @ `7cb9a6c` (adds Xash3D extended cvars).
* Build-time headers: `alliedmodders/metamod-hl1` and `alliedmodders/hlsdk`
  (same as AMXX 1.10 CI).

### Cell size: 32-bit cells + pointer side table (Option Y)

Chosen instead of 64-bit cells (Option X):

* AMXX 1.10's build is 32-bit-cell only (`PAWN_CELL_SIZE=32`, `-m32` in
  `AMBuildScript`); 64-bit cells are not a tested upstream configuration.
* Every existing `.amxx` plugin and the stock `amxxpc` use 32-bit cells.
  64-bit cells would need a 64-bit compiler and would not run existing
  plugins, which defeats the purpose.
* The side table in `amx.cpp` is small and self-contained and was verified on
  the 64-bit host (below).

---

## 3. AMX Mod X 1.10 patches (`scripts/amxx_ios_patches.py`)

Applied to the 1.10 tree (idempotent; fails loudly if an anchor is missing):

| File | Change |
|---|---|
| `amxmodx/amx.h` | `AMX_CELL_TOO_SMALL` detection. |
| `amxmodx/amx.cpp` | native pointer side table; relative jumps; ANSI interpreter; skip opcode-list scan/rewrite and hook opcode-list path; side table in `amx_Register`, `amx_Reregister`, `amx_InitNative`; NULL native guard; `(size_t)` cast in a tags index check. |
| `amxmodx/optimizer.cpp` | no native-call-to-float rewrite under `AMX_CELL_TOO_SMALL`. |
| `amxmodx/natives.cpp` + `dynastubs.cpp` (generated) | No-JIT dynamic natives: `register_native()` (needed by ZP 4.3/5.0) gets one of 128 prebuilt stub functions compiled into the core instead of an RWX trampoline. Each stub calls `amxx_DynaCallback(id, amx, params)`. `amxx_DynaInit/Codesize/Make/CpuSupport` are stubs. Limit: 128 dynamic natives per server. **Not yet built or tested** (Stage 4). |

Not ported from the Android 1.8.3 tree (needs more work, not done here):
`file.cpp` file-handle registry, cvar/menu/datapack handle fixes, the
Xash/ReGameDLL API shims in `meta_api.cpp`, and every optional module
(engine, fun, fakemeta, cstrike, csx, nvault, sockets, regex, geoip, sqlite,
json, hamsandwich). No 1.8.3 patch applied to 1.10 as-is; all changes above
are written against the 1.10 sources by hand.

## 4. Metamod patches (`scripts/metamod_ios_patches.py`)

Written against FWGS/metamod-fwgs master; applied cleanly, **not compiled**:

| File | Change |
|---|---|
| `metamod/src/sys_module.cpp` | Apple: `dlsize()` stub, `dlopen` without `RTLD_DEEPBIND`, no `/proc/<pid>/maps`, base from `dladdr`; resolve relative paths against `MM_ADDONS_ROOT`. |
| `metamod/src/utils.cpp` | `full_gamedir_path`: fall back to `MM_ADDONS_ROOT/<path>` when the game-dir path does not exist (covers `plugins.ini`, AMXX core path). |
| `metamod/src/game_support.cpp` | `setup_gamedll`: use `MM_GAMEDLL` when set (YaPB path from the engine). |
| `metamod/CMakeLists.txt` | Darwin: no `-fcf-protection=none`, no `-static-libstdc++`/`-static-libgcc`, link `pthread` only. |

## 5. iOS port changes (base repo)

| File | Change |
|---|---|
| `scripts/apply_patches.py` | New engine patch: `COM_AMXX_SetupIOS` in `engine/common/lib_common.c`, called from `LIBRARY_SERVER` under `XASH_APPLE`. Reads `XASH3D_ADDONS_ROOT`, checks `<root>/addons/metamod/dlls/libmetamod_ios_arm64.dylib`, sets `MM_GAMEDLL` (from `XASH3D_GAMELIBDIR` or game dir), `MM_GAMELIBDIR`, `MM_ADDONS_ROOT`, `XASH3D_AMXX_TRIED`. `XASH3D_DISABLE_AMXX` turns it off. |
| `ios/launcher.m` | Sets `XASH3D_ADDONS_ROOT` to `CS16.app/cstrike`. `PrepareAMXXData()` runs after game data is found: makes `Documents/cstrike/addons/amxmodx/{configs,plugins,data,logs}` and copies the bundle's `configs/*` and `plugins/*` there when missing (no overwrite), so configs and plugins are in Documents and can be edited or added with the Files app. |
| `ios/addons/cstrike/addons/...` | `metamod/plugins.ini` (loads `libmm_amxmodx_ios_arm64.dylib`), `amxmodx/configs/*` (1.10 defaults, `plugins.ini` = `amxx_smoke.amxx`, `modules.ini` = 11 modules on, `;hamsandwich`), `amxmodx/scripting/amxx_smoke.sma` (compiled at build time into `plugins/amxx_smoke.amxx`; the binary is not tracked). |
| `scripts/build_amxx.sh` | New: applies both patch scripts, builds Metamod via CMake (`CMAKE_SYSTEM_NAME=iOS`, arm64) and AMXX core via `clang -target arm64-apple-ios14.0` (32-bit cells, static zlib/hashing/utf8rewind, no JIT flags), builds host `amxxpc` (`amxxpc32.dylib` on macOS, `amxxpc32.so` on Linux; failure stops the build). `host` mode exists for CI smoke builds. |
| `scripts/build.sh` | Calls `build_amxx.sh ios` and copies the addons tree and both dylibs into `CS16.app/cstrike/addons/...`; compiles `ios/addons/cstrike/addons/amxmodx/scripting/amxx_smoke.sma` with the host `amxxpc` into `CS16.app/cstrike/addons/amxmodx/plugins/amxx_smoke.amxx` (fails if the compiler or output is missing); ad-hoc signing loop signs every `.dylib` in the bundle (Metamod, AMXX core, modules, game libs) and then the app. |
| `scripts/verify_bundle.py` | Checks the addon configs/plugins; requires Metamod and AMXX core dylibs (warning only if missing); generic Mach-O checks already verify arm64 + platform + that `@rpath`/`@loader_path` deps resolve in the bundle. |
| `.github/workflows/build.yml` | Fetches `amxmodx` (pinned `b15db38`), `metamod-fwgs` (pinned `7cb9a6c`), `metamod-hl1` and `hlsdk`; passes `METAMOD_HEADERS`/`HLSDK_DIR`. |
| `scripts/make_app_icons.py` | New: resizes one 1024x1024 PNG to all five bundle icons (asset catalog 1024 + four loose PNGs), keeps names; uses `sips` on macOS or Pillow. |

## 6. Status

Verified in this Linux workspace:

* `amxx_ios_patches.py` applies to AMX Mod X 1.10.0.5491. The patched core
  compiles with g++ on x86_64 (32-bit cells, `AMX_CELL_TOO_SMALL` active) and
  links to a shared library.
* **AMX VM test passes**: a 1.10 `amxxpc`-compiled plugin (`test_native` calls
  native `test_add(7, 35)`) loads through `CAmxxReader`, `amx_Init`,
  `amx_Register` (side table) and `amx_Exec` (ANSI interpreter), the native is
  called and the result is 42. This exercises the side table and relative
  jumps end to end on a 64-bit host.
* `amxxpc` 1.10 built for the host compiles `admin.sma` -> `admin.amxx`
  (9913 bytes) and the new `amxx_smoke.sma` -> `amxx_smoke.amxx`
  (1078 bytes, Linux g++ host check; the same `.sma` is compiled in CI).
* `metamod_ios_patches.py`, `apply_patches.py` (new engine step) apply and are
  idempotent. `build.sh`, `build_amxx.sh`, `verify_bundle.py`, workflow YAML
  pass syntax/YAML checks.
* `make_app_icons.py` tested on a synthetic 1024 PNG: all five outputs have the
  right dimensions.

Not done / not verifiable here:

* **No IPA, no simulator run, no device test.** This machine is Linux without
  Xcode/iOS SDK/codesign. Metamod (patched), AMXX core and the engine patch
  were never compiled for iOS; the first `scripts/build.sh device` on macOS
  must be expected to find compile warnings/errors, especially in the
  Metamod Apple `#if` branches (`getenv`/`access`/`is_abs_path` includes).
* **No optional modules** (engine, fun, fakemeta, cstrike, csx, nvault,
  sockets, regex, geoip, sqlite, json, hamsandwich). A chain with core only
  runs `admin.amxx` and plugins that use core natives.
* **New app icon not applied**: the image in the chat is not available as a
  file in this workspace. Put the 1024x1024 PNG at `ios/icon-source.png` (or
  any path) and run `python3 scripts/make_app_icons.py <png>`, then rebuild.
* Sideloading, `codesign -vv`/`spctl` and FPS measurements were not run.

Next steps on a Mac (or GitHub Actions):

1. `scripts/make_app_icons.py <icon.png>`.
2. `bash scripts/build.sh device` with the dep checkouts (see workflow).
3. `bash scripts/build.sh simulator && bash scripts/sim_test.sh`; check
   `engine.log` for `AMX Mod X support`/`loading Metamod` and AMXX for
   `admin.amxx` / `amxx_smoke.amxx` loaded.
4. Install the IPA, run `amxx_smoke` in the console; set
   `XASH3D_DISABLE_AMXX=1` in `commandline.txt` to compare (the launcher reads
   extra args, not env vars, so for a quick A/B use `-dll dlls/yapb_ios_arm64.dylib`
   with a build that has no Metamod dylib, or extend the launcher to read an
   env toggle).
5. Port modules one at a time and enable them in `addons/amxmodx/configs/modules.ini`.

## Run 10 (2027-01-01): module attach, debug symbols, Quit game

| File (patch script) | Change |
|---|---|
| `scripts/amxx_ios_patches.py` | `CModule` keeps `m_OpenPath` (the path `queryModule()` loaded: the bundle copy on iOS). `attachMetamod()` uses it, never passes `&m_Handle` (Metamod wrote NULL on failure), logs `[AMXX-DBG]` lines to `engine.log` and the AMXX log. `attachModule()` logs a skipped attach; `modules.cpp` logs each module step. |
| `scripts/metamod_ios_patches.py` | `MPlugin::resolve_dirs()` also resolves relative plugin paths under `MM_ADDONS_ROOT` on Apple. |
| `scripts/apply_patches.py` | iOS `Sys_Quit()`: `exit(0)` after `Host_ShutdownWithReason()` so Quit game ends the app. Debug `[DBG]` lines in `sv_init.c` / `sv_game.c` for `SV_SpawnServer`, `SV_SpawnEntities` and each entity spawn. |
| `scripts/build.sh` | Engine waf build without LTO; `dsymutil` writes `CS16.app/xash.dSYM` (read by the crash handler). CS libraries built with `-g`; dSYMs in `CS16.app/dSYMs/`. |
| `ios/launcher.m` | "Send logs from the last run?" alert with a **Share logs** button (iOS share sheet for `engine.log` and AMXX logs). |
