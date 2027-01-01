# PROGRESS

AMX Mod X 1.10 + Metamod for the Counter-Strike 1.6 iOS port (iPhone 13,
Sideloadly, builds on GitHub Actions, no Mac).

Rules for every session:

- Never say something works without a successful build or the user's device
  log showing it.
- Give exact test steps and where to find the logs.
- Simple English, one step at a time.
- Commit each working stage; update this file.
- Never commit CS 1.6 game files or Apple ID details.
- Fork only: `Xenova0/cs1.6-to-ios`, branch `amxx-ios`. Never push upstream
  (`eriondigital/cs1.6-to-ios`).
- When a link is dead or a feature cannot work, say so and offer another way.
- The user wants to stop after each stage and test.

Rules added by the user on 2026-12-30 (before Stage 2):

- `register_native` is **required**, not optional. Zombie Plague 4.3 and 5.0
  use it. Do NOT disable it. Use a no-JIT solution (prebuilt stubs) and test
  it in Stage 4.
- The user makes the fork `Xenova0/cs1.6-to-ios` himself. Wait for it, then
  create branch `amxx-ios` (done: fork exists, branch `amxx-ios` created).
- Push all local work to that branch so it is not lost (done 2026-12-30).
- Do NOT call a module "ready" until it loads on the user's iPhone. Say
  "builds in host test" or "not tested on phone" instead.

## Stage table

| Stage | What | Status |
|---|---|---|
| 1 | Read the repos; report what is possible, risks, mod needs, plan | DONE (report sent 2026-12-30) |
| 2 | Build the unmodified app into an IPA | in progress: `amxx-ios` IPA built in CI runs 5, 6 and 7 (2026-12-31); user tests it on the phone |
| 3 | Load Metamod; test `meta list` | in progress: Metamod and AMXX load on the phone (run 5 log); map-load crash fixed, run 7 awaiting phone test |
| 4 | Load AMXX; test `amxx version` + simple plugin + `register_native` | not started |
| 5 | Standard modules; test `amxx modules` | not started |
| 6 | hamsandwich: one spawn hook, then all hooks | not started |
| 7 | Module test plugins, then ZP 4.3 / 5.0.8 with bots | not started |
| 8 | Icon, name, final IPA, final report | in progress: user's picture is now the app icon (generated at build time); final IPA and report pending |
| 9 | Own new public repo (README, credits, licences) - only when asked | not started |

## CI build result (2026-12-31)

- Run 5: https://github.com/Xenova0/cs1.6-to-ios/actions/runs/52913510799
  (commit `66b7e39`, branch `amxx-ios`). IPA job: SUCCESS, 06:08-06:20 UTC.
- Real device build log (ci-logs branch):
  `runs/5-52913510799/device-macos-15-intel/build-device.log`.
  Key lines: Metamod, AMXX 1.10 core and 11 modules built for arm64 iOS;
  host `amxxpc` built on macOS; `Compiling amxx_smoke.sma` -> `Done.`
  (967 bytes `.amxx`); `Bundle looks good.`; ad-hoc signing OK;
  `Packaging IPA` (11,200,997 bytes); `Done: device`.
- IPA for the Stage 3 phone test (NOT tested on a phone yet): ci-logs branch
  `runs/5-52913510799/device-macos-15-intel/CS16-iOS.ipa`, size 11200997,
  sha256 e12f6f6d900a2fa06d6cc451f8d431b6333261f33fd99557c227706fd06b1125.
  IPA zip checked by hand: 1174 entries, no bad entry; `amxx_smoke.amxx`
  967 bytes; 5 configs; 11 module dylibs; `libmetamod_ios_arm64.dylib`;
  `libmm_amxmodx_ios_arm64.dylib`.
- Fixes that made run 5 pass (all pushed to `amxx-ios`):
  - host `amxxpc` on macOS: compile libpc300 with `-DOSX -D_OSX -DPOSIX`
    instead of `-DLINUX` (macOS has no `endian.h`); widen the six pointer ->
    cell casts in `compiler/amxxpc/amx.cpp` through `size_t` (64-bit clang
    rejects them); name the helper library `amxxpc32.dylib`.
  - `scripts/build.sh`: the bundle file listing piped into `head -200` caused
    SIGPIPE under `pipefail` now that gamedata adds thousands of files;
    replaced with `awk 'NR<=200'`.
- Runs 1-4: simulator jobs passed; IPA job failed at host `amxxpc` (runs 2-3)
  and at the bundle listing (run 4).
- Simulator check (x86_64 simulator, run 4, NOT arm64, no AMXX in that
  build): after start with placeholder game files, the app creates
  `Documents/cstrike/addons/amxmodx/{configs,data,logs,plugins}` and copies
  `amxx.cfg core.ini modules.ini plugins.ini users.ini` into `configs/`.
  `plugins/` stays empty in the x86_64 simulator because that build has no
  `amxx_smoke.amxx`; the copy of the plugin file itself must be checked on
  the phone (Files > On My iPhone > Counter-Strike > cstrike/addons/amxmodx/
  plugins). `SMOKE TEST PASSED` is the smoke test of the simulator run.
- Not tested on a phone yet: Metamod/AMXX load at startup, `meta list`,
  `amxx version`, `amxx modules`, `amx_smoke`.

## Phone test of run 5 IPA and the map crash (2026-12-31)

- The user installed the run 5 IPA, added game files to `Counter-Strike`,
  opened the app. The main menu showed. Starting a local server (cs_assault)
  crashed with the Xash Error box:
  `Crash: signal 11 errno 0 with code 2 at 0x54`, after many
  `Error: No spawn function for ""`.
- Metamod and AMXX did load from the app bundle on the phone: `engine.log`
  shows `Metamod-FWGS version 1.0.0.1+m` and
  `AMX Mod X version 1.10.0-manual`. So the load path works on the device.
- Cause 1 (the crash): when Metamod is the server library, its Xash3D
  physics interface filled every slot with a Metamod wrapper. The server
  library behind it (YaPB) provides only `SV_CreateEntity` and
  `SV_PhysicsEntity`; all other wrappers returned 0 / "". In particular the
  engine string pool (`SV_AllocString` -> `pfnAllocString`) was replaced:
  every server string became index 0 (""), entity class names were empty
  ("No spawn function for \"\""), g_pGameRules stayed NULL and the server
  crashed at +0x54. The Android reference (`ref/metamod-p-velaron`,
  `metamod/xash_exports.cpp`) describes the same failure.
- Cause 2 (missing gamedata): `engine.log` had
  `Error parsing gameconfig file "cstrike/addons/amxmodx/data/gamedata/common.games.txt": Stream failed to open`
  and "client_disconnected ... forwards have been disabled". AMXX reads
  gamedata from `Documents/cstrike/addons/amxmodx/data/gamedata`, but the
  bundle had it in `.../amxmodx/gamedata` (wrong folder) and nothing was
  copied to Documents.
- Fixes (pushed to `amxx-ios`):
  - `scripts/metamod_ios_patches.py`: in `Server_GetPhysicsInterface`, on
    Apple, each slot that the server library leaves NULL stays NULL, so the
    engine uses its own function (string pool etc.).
  - `scripts/build.sh`: gamedata is copied into
    `CS16.app/cstrike/addons/amxmodx/data/gamedata` (AMXX reads it from
    `data/`).
  - `ios/launcher.m`: `PrepareAMXXData` also copies the bundle's
    `addons/amxmodx/data` (gamedata, 1072 files, 2.6 MB) into Documents when
    not there yet.
  - `scripts/amxx_ios_patches.py`: `CModule::queryModule` on Apple opens
    module dylibs from `<MM_ADDONS_ROOT>/addons/amxmodx/modules/...` (the
    signed bundle) when the relative path has no file in Documents.
- CI run 6 (commit `e2b2328`): IPA job SUCCESS. Real log:
  `runs/6-52982186166/device-macos-15-intel/build-device.log`; it shows
  `[ok] CModule.cpp: load modules from the app bundle on iOS`,
  `[ok] metamod: keep engine physint functions when the game library has none`,
  `Compiling amxx_smoke.sma` -> `Done.` (1081 bytes), `Bundle looks good.`,
  `valid on disk`, `Packaging IPA` (11,201,600 bytes), `Done: device`.
  The IPA from run 6 still had gamedata in the wrong folder
  (`.../amxmodx/gamedata/...`), found when checking its zip contents, so it
  is not the test IPA.
- CI run 7 (commit `d0fb30e`): IPA job SUCCESS. Real log:
  `runs/7-52985341855/device-macos-15-intel/build-device.log`; it shows the
  same patch lines and `Compiling amxx_smoke.sma` -> `Done.` (1081 bytes),
  `Bundle looks good.`, `valid on disk`, `satisfies its Designated Requirement`,
  `Packaging IPA` (11,212,605 bytes), `Done: device`. IPA for the phone test
  (NOT tested on a phone yet): ci-logs branch
  `runs/7-52985341855/device-macos-15-intel/CS16-iOS.ipa`, size 11212605,
  sha256 76c3f764a1f7454e5ba6fef730a8aa1a755a0bba3624d7569e984897bb2c5b9f.
  Zip checked by hand: 1105 entries under
  `Payload/CS16.app/cstrike/addons/amxmodx/data/gamedata/` (e.g.
  `common.games/master.games.txt`), no old `addons/amxmodx/gamedata` folder,
  `amxx_smoke.amxx` 1081 bytes, no bad entry.
- Simulator run 6 Documents listing: `addons/amxmodx/data` stays empty in the
  x86_64 simulator because that build has no gamedata (AMXX is not built
  there); the gamedata copy must be checked on the phone.
- Not tested on a phone yet (run 7): server starts a map and does not crash,
  `meta list`, `amxx version`, `amxx modules`, `amx_smoke`, module dylibs
  load from the bundle, gamedata found in Documents.

## App icon (2026-12-31)

- The user uploaded the icon to the fork: `ios/icons/source.png` (and a copy
  `ios/icons/IMG_0021_1024.png`, same file, sha256 2e804efc...c75e) in two
  commits on branch `main` (2026-12-30). It is a 1024x1024 PNG.
- It was not on branch `amxx-ios`, so the builds up to run 7 used the old
  icon.
- `scripts/build.sh`: if `ios/icons/source.png` is not next to the repo, the
  build downloads it from
  `https://raw.githubusercontent.com/Xenova0/cs1.6-to-ios/main/ios/icons/source.png`
  and runs `scripts/make_app_icons.py` to make the five icons
  (`Assets.xcassets/AppIcon.appiconset/AppIcon-1024.png` and the four
  `ios/icons/AppIcon*.png`). If the download fails it prints a warning and
  uses the icons in `ios/icons`.
- Local check: `scripts/make_app_icons.py` on the user's PNG gives RGB images
  of 1024, 120, 180, 152 and 167 pixels (correct sizes, no alpha). The build
  step was run here as a shell test (download + regenerate OK).
- CI run 8 (commit `f7c3552`): IPA job SUCCESS, but the IPA still had the
  old icons. The log had `can't open file .../scripts/make_app_icons.py` and
  `warning: could not get the icon source; using the icons in ios/icons`:
  the script had never been pushed to `amxx-ios`.
- Fix: added `scripts/make_app_icons.py` to `amxx-ios` (commit `d4c1b2d`).
- CI run 9 (commit `d4c1b2d`): IPA job SUCCESS. Log
  `runs/9-53007599958/device-macos-15-intel/build-device.log` shows
  `[ok] ios/Assets.xcassets/AppIcon.appiconset/AppIcon-1024.png (1024x1024)`,
  the four `[ok] ios/icons/AppIcon...` lines and
  `App icons updated. Rebuild with scripts/build.sh device.`, then
  `Compiling amxx_smoke.sma` -> `Done.` (967 bytes), `Bundle looks good.`,
  `satisfies its Designated Requirement`, `Packaging IPA`, `Done: device`.
  IPA `runs/9-53007599958/device-macos-15-intel/CS16-iOS.ipa`, 13648996
  bytes, sha256 af8f8e099b3b4de4e338b234819e834141dd6f2262c75d43574dfbeb3c01e05a;
  zip OK. I extracted `Payload/CS16.app/AppIcon60x60@3x.png` (180x180) from
  the IPA and looked at it: it is the user's picture. `Assets.car` grew from
  473887 to 2791807 bytes (the new 1024 icon). Not yet installed on a phone..

## Requirements (user, 2026-12-30)

- AMXX 1.10, not 1.8.3.
- Metamod and AMXX load at startup; no jailbreak, no JIT.
- Full 1.10 modules: cstrike, csx, engine, fakemeta, fun, hamsandwich, geoip,
  json, mysql, nvault, regex, sockets, sqlite.
- Any mod using standard AMXX 1.10 should work; list every function that cannot
  work on iOS.
- hamsandwich must work with the ReGameDLL_CS build. No Orpheu, no ReAPI.
- No compiler on iOS; compile `.sma` in GitHub Actions.
- Keep 32-bit cells; test whether existing `.amxx` files load.
- Add plugins and configs without rebuilding, if possible.
- Test mods: Zombie Plague 4.3 and 5.0.8.
- App icon = user's picture; app name = "Counter-Strike".

## Links checked (2026-12-30)

| Link | Result |
|---|---|
| eriondigital/cs1.6-to-ios | alive (200) |
| alliedmodders/amxmodx | alive (200); local tree `amx/` = 1.10.0.5491 (`b15db38`) |
| amirwolf5122/cs16-amxx-android | alive (200); local copy in `ref/` (AMXX 1.8.3 + arm64) |
| venomxtreme-cs/cs16fresh | **404 - dead** (not used) |
| FWGS/xash3d-fwgs, FWGS/metamod-fwgs | alive (200) |
| Xenova0/cs1.6-to-ios (fork) | **alive** since 2026-12-30 14:18 UTC (fork of eriondigital, default branch `main`) |
| branch `amxx-ios` on the fork | created 2026-12-30; all local work pushed |

## Materials not yet available

- **Icon picture**: done 2026-12-31. The user uploaded it to the fork's
  `main` branch as `ios/icons/source.png` (1024x1024 PNG). The build
  downloads it and makes the 5 icon sizes with `scripts/make_app_icons.py`
  (see the 2026-12-31 icon section).
- **cs16fresh** reference is dead; the Android 1.8.3 reference already has the
  arm64 offset data and the trampoline code.

## Work state at end of stage 1 (local `base/`, pushed to fork `amxx-ios`)

Keep:
- Engine patch: Xash3D loads Metamod on iOS (`XASH3D_ADDONS_ROOT`,
  `XASH3D_GAMELIBDIR`, `XASH3D_DISABLE_AMXX`).
- Metamod-FWGS iOS patches + CMake build (`scripts/build_amxx.sh ios`).
- AMXX 1.10 core patches: 32-bit cells on 64-bit pointers (`AMX_CELL_TOO_SMALL`,
  ANSI interpreter, native pointer table) + no-JIT `register_native` stubs
  (see below).
- Pointer handle layer for byref/pointer cells (`amxx_ptr_handles.py`,
  `amxx_ios_memutils.py`).
- Module patch script for 11 modules (`amxx_modules_patch.py`); host g++
  compile test of the 11 modules passed (x86_64, 64-bit pointers). This is a
  **compile test only** - no module has loaded on the iPhone.
- App name already "Counter-Strike" in `ios/Info.plist` and `ios/launcher.m`.
- `scripts/make_app_icons.py`.
- Workflow fetches amxmodx, metamod-fwgs, metamod-hl1, hlsdk.

Not built at the end of stage 1 (fixed since: arm64 Metamod/AMXX/11 modules
and the IPA built in CI run 5, see the 2026-12-31 section above):
- No arm64 iOS build of Metamod/AMXX/modules had completed.
- `out/CS16-iOS.ipa` was the old baseline IPA (run #22), no AMXX dylibs.
- hamsandwich and mysql are not built.

## `register_native` without JIT (required by ZP 4.3 / 5.0)

Upstream AMXX 1.10 writes a small x86/AMD64 trampoline at runtime in an RWX
page. iOS blocks new executable memory without a JIT entitlement. Old plan
(disabled, returns an error) is replaced because ZP uses `register_native`.

Solution in `scripts/amxx_ios_patches.py` (done, host-tested only):
- The patch script generates `amxmodx/dynastubs.cpp` (added to the core build
  list in `scripts/build_amxx.sh`). It holds **128 prebuilt stub functions**
  compiled into `libmm_amxmodx_ios_arm64.dylib`, plus `amxx_DynaStub(id)`.
- `register_native()` in `natives.cpp` asks `amxx_DynaStub(id)` for the next
  free stub instead of calling `mmap`/`mprotect`/`amxx_DynaMake`.
- Each stub calls `amxx_DynaCallback(id, amx, params)`, which already handles
  calling the plugin's public function, params, by-ref and `log_error`.
- `ClearPluginLibraries()` does not free the static stubs.
- Limit: 128 dynamic natives at the same time (error is logged past that).
- Host check (x86_64, g++, mock callback): all 128 stubs dispatch with the
  right id and return values; id -1 and 128 give NULL. **Not yet built for
  arm64/iOS and not tested on the phone.**
- Stage 4 test: a small `.sma` that calls `register_native`, registers a
  handler, calls the native and prints the result; check `amxx` log and
  `engine.log`. Then ZP 4.3 in Stage 7.

## Known problems to solve (from stage 1 study)

1. **arm64 offsets.** ReGameDLL_CS on arm64 has different class field offsets
   than x86 (pointers are 8 bytes). AMXX cstrike reads offsets from gamedata
   (`common.games/.../cstrike/offsets-*.txt`, columns windows/linux/mac) and
   fakemeta maps legacy plugin offsets in `pdata.cpp`. The Android reference
   has `gamedata/common.games/custom/offsets-cstrike-replugged.arm64.txt`
   (561 lines, "linux" column only) and arm64 retargeting in
   `fakemeta/pdata.cpp`. We must generate the same data from OUR ReGameDLL
   build and ship it as `gamedata/common.games/custom/`.
2. **cstrike module disabled too much.** `amxx_modules_patch.py` sets
   `HasReGameDll=false` on arm64. ReGameDLL_CS hooks go through the ReGameAPI
   hookchains (function pointers, arm64-safe) and are needed for CS_* forwards,
   `cs_get_weapon_info`, `cs_create_entity`, `cs_find_ent_by_class`,
   `cs_set_ent_class`, `cs_set_no_knives`. On arm64 we should keep
   `RegamedllApi_Init()` and disable only the x86 CDetour fallbacks.
3. **hamsandwich.** 1.10 `Trampolines.h` writes x86 code. The Android reference
   replaces it with an arm64 libffcall-like trampoline that needs executable
   memory (`mmap` RWX or memfd + mprotect RX) - Android only. iOS without JIT
   likely refuses new executable pages. Test on device in stage 6. Fallback:
   build-time static thunks for the fixed hook callback list (big work) or hook
   from ReGameDLL directly.
4. **mysql.** AMXX 1.10 module name is `mysql` (source `modules/mysqlx`), built
   only when `AMXX.mysql_path` is set; needs `libmysqlclient_r.a` + headers.
   No arm64 iOS client library exists here. Plan: build MariaDB Connector/C
   (or MySQL client) for iOS static in CI, without TLS first.
5. **Paths on iOS.** App cwd is `Documents`; AMXX builds all paths as
   `cstrike/addons/amxmodx/...` relative to cwd. dylibs can only be `dlopen`ed
   from the signed bundle. Done for configs/plugins: `PrepareAMXXData()` in
   `ios/launcher.m` runs after game data is found and creates
   `Documents/cstrike/addons/amxmodx/{configs,plugins,data,logs}`; it copies
   the bundle's `configs/*`, `plugins/*` and `data/*` (gamedata) there when
   the file does not exist yet, so user edits and added plugins stay. Not yet
   tested on the phone. Module libraries stay in the bundle
   (`CS16.app/cstrike/addons/amxmodx/modules`) and `CModule::queryModule` on
   Apple opens them from there (`MM_ADDONS_ROOT`, patched in
   `scripts/amxx_ios_patches.py`); built in CI run 6/7, not yet tested on the
   phone.
6. **ZP 4.3 hardcoded x86 pdata offsets.** Stock ZP 4.3 `.amxx` will load but
   reads wrong memory on arm64; the Android reference patches ZP 4.3 `.sma`
   with self-calibrating offsets (`ref/scripts/patch_zp43_64bit_offsets.py`)
   and recompiles. Plan: compile patched ZP 4.3 with amxxpc in GitHub Actions.
   ZP 5.0.8 to be checked in stage 7.
7. **CI runners.** `macos-15-intel` jobs were queued/cancelled before. Keep the
   build log publishing; avoid cancelling; if needed run only the `ipa` job.
   Fixed 2026-12-31: run 5 IPA job passed on `macos-15-intel` (see the
   2026-12-31 section); a fresh workflow dispatch starts runners in ~1 min.
8. **Functions that cannot work (current list, to complete in stage 8).**
   - AMXX core: no known function is removed now. `register_native` works
     through prebuilt stubs (Stage 4 test); limit 128 dynamic natives.
   - hamsandwich: all hooks (at risk until stage 6 proves a way).
   - cstrike x86 code-patch fallbacks (not the ReGameDLL API path): CS_*
     forwards without ReGameDLL, `cs_set_no_knives`, `cs_get_weapon_info`,
     `cs_create_entity`, `cs_find_ent_by_class`, `cs_set_ent_class`.
   - engine module `set_lights` detour is off on arm64 (native still works).
   - Orpheu / ReAPI: out of scope (user excluded).
   - `geoip`: needs a GeoLite2 `.mmdb` data file (user adds it).

## amxx_smoke plugin (fixed 2026-12-30)

- `plugins.ini` needs `amxx_smoke.amxx`, but the repo only held the compiled
  binary and no source or compile step.
- Source added: `ios/addons/cstrike/addons/amxmodx/scripting/amxx_smoke.sma`
  (same behaviour as the old binary: plugin "AMXX iOS smoke test" 1.0 by
  cs16-ios, console command `amx_smoke`, prints
  `[AMXX] core plugin is running on iOS`).
- The old tracked `plugins/amxx_smoke.amxx` binary is removed from the repo.
- `scripts/build.sh` now compiles the `.sma` with the host `amxxpc` (built by
  `scripts/build_amxx.sh`, never put in the app) into
  `CS16.app/cstrike/addons/amxmodx/plugins/amxx_smoke.amxx`, and stops the
  build if the compiler or the `.amxx` is missing.
- `scripts/verify_bundle.py` requires `plugins/amxx_smoke.amxx` on the arm64
  device build only (the x86_64 simulator build has no AMXX source or
  compiler and does not load AMXX).
- `scripts/build_amxx.sh`: host `amxxpc` helper library is named
  `amxxpc32.dylib` on macOS (the driver loads that name) and `amxxpc32.so` on
  Linux; a failed host `amxxpc` build now fails the build.
- Host check (Linux g++, 1.10 source): `amxx_smoke.sma` compiles to
  `smoke.amxx` (1078 bytes) and the header and strings are the expected ones.
  CI run 5 (macOS, host `amxxpc`): `Compiling amxx_smoke.sma` -> `Done.`,
  967 bytes `.amxx` in the bundle (see the 2026-12-31 section). Not yet
  tested on the phone.

## Next step (stage 2)

1. Fork exists and branch `amxx-ios` holds all local work.
2. User tests the original eriondigital build 12 IPA with Sideloadly (Stage 2).
3. Run 5 of the workflow on branch `amxx-ios` succeeded (2026-12-31): it
   compiles Metamod, AMXX core, 11 modules, host `amxxpc` and
   `amxx_smoke.sma`, and makes the IPA. See the 2026-12-31 section.
4. Stage 3: install the `amxx-ios` IPA from CI run 9 (ci-logs branch
   `runs/9-53007599958/device-macos-15-intel/CS16-iOS.ipa`, sha256
   af8f8e09...e05a; same game code as run 7 plus the new app icon),
   start a local server with bots, test `meta list`,
   `amxx version`, `amxx modules`, `amx_smoke`, send `engine.log` and
   `cstrike/addons/amxmodx/logs/L20261231.log` (Files app > On My iPhone >
   Counter-Strike) and check that `Documents/cstrike/addons/amxmodx/data/
   gamedata` exists.

## 2027-01-01 run 10: pending modules, crash debug symbols, Quit game

Phone test of run 9 (user report + 3 screenshots):

- Works on the iPhone: `meta list` (AMX Mod X 1.10.0 RUN), `amxx version`,
  `amx_smoke`, bots.
- `amxx modules`: 11 modules loaded, 4 running (nvault, sockets, regex,
  json); fun, engine, fakemeta, cstrike, csx, geoip, sqlite pending.
- Crash at map load: signal 10 code 1 at 0x203768290 / 0x2054d0290, right
  after "Wad files required". Crash dialog had no function names (no debug
  info). Sometimes the first join crashed, a second app start worked.
- "Quit game" in the main menu leaves a black screen; the app must be
  closed by hand.

Changes for run 10 (not yet built or tested on the phone):

1. Module attach to Metamod (the 7 pending modules).
   - Cause in code: `CModule::queryModule()` on iOS dlopens the module from
     the app bundle (`<MM_ADDONS_ROOT>/addons/amxmodx/modules/...`), but
     `LoadModule()` gave `attachMetamod()` the Documents-relative path
     (`addons/amxmodx/modules/x_amxx.dylib`). Metamod's `MPlugin::resolve()`
     / `resolve_dirs()` only looked under the game directory, so
     `LOAD_PLUGIN` failed. The failure path also wrote NULL through
     `&m_Handle` (`mutil_LoadMetaPlugin`), so `attachModule()` returned
     early ("pending").
   - `scripts/amxx_ios_patches.py`: `CModule` stores `m_OpenPath` (the real
     opened path). `attachMetamod()` uses that path, always passes a dummy
     handle (never `&m_Handle`), and logs the path and result to
     `engine.log` and the AMXX log. `attachModule()` logs a skipped attach.
     `modules.cpp` logs each module step (`[AMXX-DBG] ...`).
   - `scripts/metamod_ios_patches.py`: `MPlugin::resolve_dirs()` also tries
     `<MM_ADDONS_ROOT>/<path>` for relative plugin paths on Apple.
   - Not tested on the phone yet. If a module still stays pending,
     `engine.log` now has `[AMXX-DBG] module ...` lines with the path,
     Metamod result and attach status.
2. Crash at map load: debug symbols + log lines (no cause guessed).
   - `scripts/build.sh`: engine built without LTO (keeps `-g`), then `dsymutil`
     puts `xash.dSYM` next to the executable inside the app (7.2 MB of DWARF,
     has `sv_game.c`, `sv_init.c`, `system.c`), so the crash handler
     (libbacktrace) can print file and line. The run 10 build log shows the
     install step does not strip `xash`. The game libraries (cs, client, menu,
     yapb) are compiled with `-g`; their dSYMs go to `CS16.app/dSYMs/`. Note:
     the build log has "no debug symbols in executable" warnings for the CS
     dylibs (their LTO objects are gone when dsymutil runs), so frames inside
     a CS dylib may still show addresses only; the `[DBG]` lines cover that.
   - `scripts/apply_patches.py`: `[DBG]` log lines in `engine.log` around map
     load and entity spawn: `SV_SpawnServer: start`, `world model loaded`,
     `SV_SpawnEntities: start`, `spawn <n> classname '<name>'` before each
     `pfnSpawn`, `SV_SpawnEntities: done`.
   - Module loading lines: `[AMXX-DBG] ...` (see item 1).
3. "Quit game" leaves a black screen.
   - `scripts/apply_patches.py`: on iOS `Sys_Quit()` now calls `exit(0)`
     after `Host_ShutdownWithReason()` (config saved, log closed) instead of
     returning from `main()` (the UIKit app stayed alive with a black
     screen). Not tested on the phone yet.
4. Logs without the Files app.
   - `ios/launcher.m`: on the next launch, if `engine.log` or AMX Mod X logs
     exist, an alert "Send logs from the last run?" offers **Share logs**
     (iOS share sheet with `engine.log` and `addons/amxmodx/logs/*.log`).
     **Start game** continues as before.

CI builds of run 10 (2027-01-01):

- Run 10 (commit 3e3d49c, run 53066954813, log
  `runs/10-53066954813/device-macos-15-intel/build-device.log`): IPA job
  SUCCESS (build 10, version 1.0.10, 18,487,914 bytes, sha256
  35aa996384e9b316f048e29d4ea93b8df9d3f5dfe2ec4bc51fa8c66114cbcead).
  Log shows all patch lines (`engine: exit(0) after shutdown on iOS (Quit
  game)`, `engine: log entity spawn before pfnSpawn`, `SV_SpawnEntities
  start and end`, `SV_SpawnServer start`, `world model loaded`, Metamod
  `resolve_dirs`, AMXX `attachMetamod`), `Bundle looks good.`, `valid on
  disk`. `xash.dSYM` is in the bundle (7,245,015 bytes; strings show
  `sv_game.c`, `sv_init.c`, `system.c`). The waf install step did not strip
  `xash`. Simulator job FAILED: "map started on the server". Reason: the new
  "Send logs from the last run?" alert waits for a tap when `engine.log`
  exists, so step 3 of `sim_test.sh` never started the engine (its engine.log
  was identical to step 2's). Not a game bug.
- Run 11 (commit 71a37b5, run 53070068826): FAILED at once. `scripts/build.sh`
  tried `./waf install --no-strip`, but this waf tree has no such option
  ("Unknown option: '--no-strip'"); the plain `./waf install` already keeps
  the debug info (see run 10 log). `71a37b5` also changed `scripts/sim_test.sh`
  to delete the old `engine.log` before the map step (after saving it as
  `2-engine.log`).
- Run 12 (commit 28b5513, run 53071647860): `--no-strip` removed again; IPA
  job SUCCESS, simulator job SMOKE TEST PASSED (all 6 checks, including
  "map started on the server"). Log
  `runs/12-53071647860/device-macos-15-intel/build-device.log`; simulator
  `runs/12-53071647860/simulator-macos-15-intel/sim_test.sh` output
  `sim-test.log`. The x86_64 simulator `3-engine.log` has the new debug lines:
  `[DBG] SV_SpawnServer: start tr_1`, `[DBG] SV_SpawnServer: world model
  loaded (tr_1)`, `[DBG] SV_SpawnEntities: start tr_1`, 279 lines
  `[DBG] spawn <n> classname '<name>'`, `[DBG] SV_SpawnEntities: done tr_1`.
  IPA for the phone test (NOT tested on a phone yet):
  `runs/12-53071647860/device-macos-15-intel/CS16-iOS.ipa`, 18,487,889 bytes,
  sha256 906c89639c465bdbd20fcba42fef0534892b97bc2d9786a8c8c0b4772d3d262b,
  version 1.0.12 build 12, `xash.dSYM` inside. Note: the build log has
  "no debug symbols in executable" warnings for 2 of the CS dylibs (their LTO
  objects are gone when dsymutil runs); frames inside cs/client/menu/yapb
  dylibs may still show addresses only, frames in `xash` should show file and
  line, and the `[DBG]` lines cover the last step.
- Open: one harmless extra line from the run 12 commit
  (`find "$APP" -maxdepth 1 ... >/dev/null`) is still in `scripts/build.sh`
  on the branch; it does nothing.
- Not tested on the phone yet (run 12 IPA): the 7 pending modules load
  (`amxx modules` 11 running), crash at map load gives names/lines and the
  last `[DBG]` line, "Quit game" closes the app, "Share logs" alert.
