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
- `register_native` is **required** (ZP 4.3 / 5.0 use it). Do NOT disable it;
  use a no-JIT solution (prebuilt stubs).
- Do NOT call a module "ready" until it loads on the user's iPhone.

Earlier detailed notes (stages 1-2, runs 5-9, `register_native` stubs,
amxx_smoke plugin, known problems, app icon) are in the git history of this
file (last full version in run 12, commit 4776b77).

## Stage table

| Stage | What | Status |
|---|---|---|
| 1 | Read the repos; report what is possible, risks, mod needs, plan | DONE (2026-12-30) |
| 2 | Build the IPA | DONE: CI runs 5-14 build an IPA on `amxx-ios` |
| 3 | Load Metamod; `meta list` | tested on phone (run 9): Metamod + AMXX load |
| 4 | AMXX + plugin + `register_native` | `amxx version`, `amx_smoke` OK on phone (run 9) |
| 5 | Standard modules; `amxx modules` | 11/11 modules running on phone (run 12) |
| 6 | hamsandwich: one spawn hook, then all hooks | not started (test on device later) |
| 7 | Module test plugins, then ZP 4.3 / 5.0.8 with bots | not started |
| 8 | Icon, name, final IPA, final report | icon done; final IPA and report pending |
| 9 | Own new public repo (README, credits, licences) - only when asked | not started |

## Results on the phone (short)

- Run 5/7/9: Metamod and AMX Mod X load; `meta list`, `amxx version`,
  `amx_smoke`, bots work. Map-load crash (physics interface / gamedata /
  module path in the bundle) was fixed in runs 5-7.
- Run 9: `amxx modules` showed 4 running, 7 pending. Fixed in run 10
  (`CModule::m_OpenPath`, dummy handle for Metamod, `MPlugin::resolve_dirs`).
- Run 12: map-load crash at `signal 10 code 1` fixed? Not confirmed: run 12
  crashed on some map loads; phone test of run 12 showed **11/11 modules
  running** (pending-module fix works). But Sideloadly could not install it
  (see run 13).
- Debug symbols: engine without LTO, `-g`; dSYMs written by `dsymutil`
  (run 10-12 inside the app; moved out in run 13).
- Logs: launcher shows "Send logs from the last run?" with **Share logs**
  (`engine.log` + AMX Mod X logs).

## Run 10-12 artifacts (kept for reference)

- Run 12 IPA: `runs/12-53071647860/device-macos-15-intel/CS16-iOS.ipa`,
  18,487,889 bytes, sha256 906c89639c465bdbd20fcba42fef0534892b97bc2d9786a8c8c0b4772d3d262b,
  version 1.0.12 build 12.
- Run 12 simulator: SMOKE TEST PASSED (6/6). `3-engine.log` shows
  `[DBG] SV_SpawnServer: start tr_1`, `[DBG] spawn <n> classname '<name>'`
  (279 lines), `[DBG] SV_SpawnEntities: done tr_1`.
- Run 11 failed: waf has no `--no-strip` option; reverted.

## Run 13 (2027-01-01): dSYMs moved out of the app (Sideloadly fix)

Phone test of run 12: `amxx modules` shows **11/11 modules running**. But
Sideloadly could not install run 12:

```
Sideloading failed! Install failed: Failed to process app binary (code -69):
SignBinary(Payload/CS16.app/dSYMs/cs_ios_arm64.dylib.dSYM/...): macho sign/edit
failed (-40)
```

Cause: Sideloadly / AltStore sign every Mach-O in `Payload/CS16.app`; the
DWARF files inside a `.dSYM` are Mach-O files and fail to sign.

Changes (commits a37b865, a77c6c8, 32ac7b6):

- `scripts/build.sh`: `dsymutil` writes `xash.dSYM` and the CS library dSYMs to
  `out/device/dSYMs/` (NOT in `CS16.app`). The device build zips them as
  `out/device/CS16-dSYMs.zip`. A check stops the build if a `.dSYM` is found
  inside `CS16.app`.
- `scripts/verify_bundle.py`: error if a `.dSYM` is inside the app bundle.
- `.github/workflows/build.yml`: publishes `CS16-dSYMs.zip` with the build files.
- Run 13 (commit 32ac7b6, run 53122132727): IPA job SUCCESS, simulator job
  SUCCESS; IPA has no dSYM inside. Not tested on the phone (run 14 replaces it).

## Run 14 (2027-01-01): Quit crash, join crash lead, crash frames

Phone test of run 12 with 11/11 modules running:

1. **"Quit game" crash**: signal 11 at 0x0. `engine.log` shows the shutdown
   ("menu dialog", `Host_WriteConfig`, `FS_SaveVFSConfig`), then the crash.
   `exit(0)` runs atexit handlers and C++ static destructors of the engine and
   the addon libraries after their memory was freed.
   - `scripts/apply_patches.py`: `Sys_Quit()` on iOS now calls `_exit(0)`
     after `Host_ShutdownWithReason()` (config saved, log closed). `_exit()`
     skips the exit handlers.
   - `Host_ShutdownWithReason()` logs one `[SHUTDOWN] <step>` line before each
     step (`Host_WriteConfig`, `SV_Shutdown`, `SV_UnloadProgs`,
     `SV_ShutdownFilter`, `CL_Shutdown`, `SoundList_Shutdown`, `Mod_Shutdown`,
     `XRcon_Shutdown`, `NET_Shutdown`, `HTTP_Shutdown`, `Host_FreeCommon`,
     `Platform_Shutdown`, `BaseCmd_Shutdown`, `Cmd_Shutdown`, `Cvar_Shutdown`,
     `Mem_FreePool`, `Sys_CloseLog`) and `[SHUTDOWN] Sys_Quit` first. The next
     phone log shows the exact step if the crash is inside shutdown.
2. **Random crash at join** (signal 10 at 0x202d396c0, signal 11 at 0x24d) and
   garbage map names in old `Mapchange to ...` lines: this was a lead, not a
   proven cause. Code check of `mapname` / `STRING()` on 64-bit:
   - Xash3D 64-bit returns signed 32-bit offsets into its string pool
     (`SV_MakeString`: `(int)(ptr - pStringBase)` when it fits in int, else
     `SV_AllocString`; `string_t` is `int`). The simulator log shows a negative
     offset: `mapname offset=-105425244 (0xf9b756a4)`, text `tr_1`.
   - Metamod `STRING(offset)` casts the offset to `(int)` before adding it to
     `gpGlobals->pStringBase`; AMX Mod X core and modules use that macro.
   - ReGameDLL's `QString` uses `int` when `XASH_64BIT` is defined;
     cs16-client builds it with `-DXASH_COMPAT=ON` and ReGameDLL adds
     `-DXASH_64BIT` for 64-bit targets.
   - `globalvars_t` layout matches in Xash `progdefs.h`, metamod-fwgs and the
     HLSDK / metamod-hl1 headers (same fields, `pStringBase` after
     `maxEntities`).
   - This note was WRONG (corrected in run 15): the AMXX build uses
     alliedmodders/hlsdk, whose `dlls/util.h` STRING() casts with
     `(unsigned int)`, so negative offsets become huge positive ones. See run
     15 below. Diagnostics added here:
     `scripts/apply_patches.py` logs `[DBG] mapname offset=<n> (0x<n>) base=<p>
     text '<map>'` in `SV_SpawnEntities`; `scripts/amxx_join_patches.py` logs
     `[AMXX-DBG] MapChange: gpGlobals=<p> pStringBase=<p> mapname=<n>
     (0x<n>) ptr=<p> text '<map>'` and the join steps (`ClientConnect`,
     `ClientPutInServer`, bot join in `ClientUserInfoChanged`).
3. **Crash handler without dSYMs**: `scripts/apply_patches.py` patches
   `crash_libbacktrace.c`: every frame now prints the library base name and the
   offset from the library base (`dladdr`), e.g. `xash+0x1a2b3` or
   `libmm_amxmodx_ios_arm64.dylib+0x9c40`; frames with debug info print
   `function (file:line) (library+0xoffset)`.
4. **dSYMs as CI artifact**: the device job uploads `CS16-iOS-dSYMs-<runner>`
   (the `CS16-dSYMs.zip` file, not inside the IPA) and publishes it to
   `ci-logs` next to the IPA. `scripts/build.sh` now also writes dSYMs for
   Metamod, AMX Mod X core and the AMX Mod X modules; `scripts/build_amxx.sh`
   compiles them with `-g`.
5. **Open for later**: FAKEMETA prints `g_pGameRules address not found`, so the
   gamerules natives are off. hamsandwich and mysql are not built.

Run 14 build (run 53128101705, commit 61f2966): IPA job SUCCESS, simulator
job SUCCESS (SMOKE TEST PASSED, 6/6 checks). Build log
`runs/14-53128101705/device-macos-15-intel/build-device.log` shows all patch
lines (`engine: _exit(0) after shutdown on iOS (Quit game)`, `engine: log each
Host_Shutdown step on iOS`, `engine: log mapname string offset, base and text`,
`crash handler: library+offset in syminfo frames`, `crash handler:
library+offset in full frames`, `amxxlog.cpp: log mapname string pool data on
MapChange`, the 3 `meta_api.cpp: log ...` lines), `Bundle looks good.`, `valid
on disk`. The x86_64 simulator `3-engine.log` has
`[DBG] mapname offset=-105425244 (0xf9b756a4) base=0x10aeee028 text 'tr_1'`:
the map name uses a NEGATIVE 32-bit offset on 64-bit and `SV_GetString` reads
it correctly (the x86_64 simulator does not run AMX Mod X).

- Run 14 IPA for the phone test (NOT tested on a phone yet):
  `runs/14-53128101705/device-macos-15-intel/CS16-iOS.ipa`, size 13,930,007,
  sha256 e871bc55bc59cbef8d236e8a0ac5d6bcb81795d0856757af09a77c074a28ce00,
  version 1.0.14 build 14. Zip checked: 1174 entries, NO `.dSYM` entry inside
  `Payload/CS16.app` (this is the Sideloadly fix).
- Run 14 dSYMs file (CI artifact `CS16-iOS-dSYMs-macos-15-intel`, also on
  ci-logs next to the IPA): `CS16-dSYMs.zip`, 8,413,504 bytes, sha256
  0126148939d6298649d00c2f2dfc584ff050af7f14c267f256cb7850d4598c30, 19
  dSYMs: `xash`, `cs_ios_arm64`, `client_ios_arm64`, `menu_ios_arm64`,
  `yapb_ios_arm64`, `libmetamod_ios_arm64`, `libmm_amxmodx_ios_arm64` and the
  11 `*_amxx` modules. The build log still has 2 `no debug symbols in
  executable` warnings for CS libraries (LTO objects gone when dsymutil runs),
  so symbols for those two libraries may be missing.
- Not tested on the phone yet (run 14 IPA): Sideloadly installs it, "Quit
  game" closes the app without a crash (check `[SHUTDOWN]` lines in
  `engine.log`), crash frames show `library+0xoffset`, `[AMXX-DBG] MapChange`
  and join lines appear, random join crash still needs the new crash trace.

## Run 15 (2027-01-02): signed STRING() fix, adminslots cvar, crash exit

Run 14 device log proved the join crash root cause:

```
[DBG] mapname offset=-690415964 (0xd6d916a4) base=0x12eb9c028 text 'cs_assault'
[AMXX-DBG] MapChange: gpGlobals=0x105783470 pStringBase=0x12eb9c028
  mapname=-690415964 (0xd6d916a4) ptr=0x20592d6cc text '?ki?)%????'
```

Correct pointer: `0x12eb9c028 + (int)0xd6d916a4 = 0x10592d6cc`; AMXX computed
`0x12eb9c028 + 0xd6d916a4 = 0x20592d6cc` (garbage) because the AMXX build
uses alliedmodders/hlsdk `dlls/util.h`:

```
#define STRING(offset) ((const char *)(gpGlobals->pStringBase + (unsigned int)(offset)))
```

string_t is unsigned in the HLSDK, but Xash3D 64-bit string pool offsets are
signed 32-bit and can be negative (SV_MakeString returns `(int)(ptr - base)`).

Changes:

- NEW `scripts/amxx_string_patch.py`: changes the HLSDK `STRING()` macro to
  `(int)(offset)` (used by AMXX core and ALL modules via meta_api.h ->
  sdk_util.h -> util.h), patches the other HLSDK util.h copies and
  `animation.cpp` `pStringBase + ALLOC_STRING(...)`, scans AMXX + HLSDK and
  FAILS the build if the macro is not found or an unsigned `pStringBase +` use
  remains. `scripts/build_amxx.sh` runs it before compiling core/modules.
- `scripts/apply_patches.py`: cs16-client `dlls/util.h` `(uintp)offset` ->
  `(int)offset` (header not built for CS, kept consistent).
- Corrected the wrong "no wrong cast found" note in
  `scripts/amxx_join_patches.py`.
- Other device errors: added the HLDS-compatible `sv_visiblemaxplayers` cvar
  in Xash `sv_main.c` (adminslots.amxx called get_pcvar_num(0) and logged
  "Invalid CVAR pointer" because the cvar did not exist).
- Crash path: on iOS `Sys_Crash` now saves configs (CL_Crashed), closes the
  log and calls `_exit(128 + signal)` instead of running full shutdown on the
  corrupt state (the second crash, signal 11 at 0x24d, happened inside
  SV_Shutdown after a crash).
- Quit crash (signal 11 at 0x0): the attached run 14 `engine.log` shows a
  CLEAN Quit (`[SHUTDOWN]` through `Sys_CloseLog`, then `Stopped with reason
  "menu dialog"`), so that log does not contain the 0x0 crash. Added finer
  `[SHUTDOWN]` sub-step logs in Host_WriteConfig and SV_Shutdown; the next
  device log will show the exact step. NOT proven fixed.
Run 15 build (run 53259357204, commit ab4ddfe0): IPA job SUCCESS, simulator
job SUCCESS (SMOKE TEST PASSED, 6/6 checks: launcher, zip import, OpenGL ES,
CS client library, YaPB bots, map started).

- `build-device.log` has all new patch lines:
  `cs16-client util.h: signed STRING() offset on 64-bit`,
  `engine: sv_visiblemaxplayers cvar for AMXX standard plugins`,
  `engine: register sv_visiblemaxplayers`,
  `crash handler: exit directly on iOS after a crash (no second shutdown crash)`,
  `engine: log Host_WriteConfig sub-steps on iOS`,
  `engine: log SV_DeactivateServer and CL_Drop steps on iOS`.
- HLSDK patch ran before AMXX compile and logged:
  `deps/hlsdk/dlls/util.h: STRING() now casts the offset with (int)`,
  the dmc/ricochet copies and `animation.cpp` `ALLOC_STRING()` uses,
  `AMXX: no unsigned pStringBase additions left`,
  `HLSDK dlls: no unsigned pStringBase additions left`,
  `HLSDK engine: no unsigned pStringBase additions left`,
  `HLSDK STRING() 64-bit patch done.`
  Bundle check: `Bundle looks good.`, `valid on disk`.
- Simulator `3-engine.log`: `[DBG] mapname offset=-70469932 (0xfbccb6d4)
  base=0x10bc6a028 text 'tr_1'` and `[DBG] SV_SpawnEntities: done tr_1`.
- Run 15 IPA (NOT tested on a phone yet):
  `runs/15-53259357204/device-macos-15-intel/CS16-iOS.ipa`,
  https://raw.githubusercontent.com/Xenova0/cs1.6-to-ios/ci-logs/runs/15-53259357204/device-macos-15-intel/CS16-iOS.ipa
  size 13,930,234 bytes, sha256
  f6e40bb819721cd27c3917d07adf90701ad7bf4b9288de5b147e9b9f1dbbe69f.
  Zip checked: 1174 entries, NO `.dSYM` entry inside `Payload/CS16.app`.
- Run 15 dSYMs: `CS16-dSYMs.zip`, 8,413,461 bytes, sha256
  8eb2e2c20d765ee3bda1d4be242869932370328efeb9984b7a9627859001f04f,
  18 dSYMs (engine, CS libraries, Metamod, AMXX core and 11 modules).
- Device test pending: join a map/server (no signal 10, log has
  `[AMXX-DBG] MapChange ... text 'cs_assault'` and `Mapchange to cs_assault`),
  adminslots `Invalid CVAR pointer` gone, quit (no crash; `[SHUTDOWN]` lines),
  and if Quit crashes at 0x0, the last `[SHUTDOWN]` line shows the step.

## Run 16 (2027-01-02): Quit crash located inside SV_UnloadProgs, crash trace with addresses

Device test of the run 15 IPA (user report):

- Join a map/server: NO crash, the game works. The signed `STRING()` fix and
  the `sv_visiblemaxplayers` cvar work on the phone.
- Quit game still shows a crash message (signal 11 at 0x0). Sometimes Quit
  only delays 4-5 s and then closes. Disconnect from a game also delays 4-5 s.

The attached run 15 `engine.log` (started 08:41.46, stopped 08:41.51):

```
[SHUTDOWN] Sys_Quit
Note: Issuing host shutdown due to reason "menu dialog"
[SHUTDOWN] Host_WriteConfig
... all Host_WriteConfig sub-steps ...
[SHUTDOWN] SV_Shutdown
[SHUTDOWN] SV_UnloadProgs
Ver: Xash3D FWGS 0.21 ...
Crash: signal 11 errno 0 with code 2 at 0x0
 0..8: error: no debug info in Mach-O executable (make sure to compile with
       -g; may need to run dsymutil) (-1)
Stopped with reason "crashed"
```

This proves the crash is INSIDE `SV_UnloadProgs`: the next step line
`[SHUTDOWN] SV_ShutdownFilter` never printed. The log has no map load
(`SV_Initialized()` is false), so `SV_Shutdown` returns early and the crash
is one of the calls in `SV_UnloadProgs` itself or in the Metamod/AMXX/game
dll `pfnGameShutdown` call it makes. The crash trace had no addresses:
libbacktrace `backtrace_full` needs debug info (DWARF/dSYM), it is not in
the IPA, so it printed an error line per frame.

Changes (run 16):

- NEW `scripts/shutdown_diag_patches.py` (called by `scripts/build.sh` after
  `apply_patches.py`): `[SHUTDOWN] SV_UnloadProgs: <step>` line before
  every call in `SV_UnloadProgs` (SV_DeactivateServer, Delta_Shutdown,
  Cvar_PrepareToUnlink, pfnGameShutdown + after it, SV_KillOperatorCommands,
  Cvar_UnlinkPendingCvars, Cmd_Unlink, SV_FreeStringPool, Mod_ResetStudioAPI,
  COM_FreeLibrary, Mem_FreePool, done) and
  `[SHUTDOWN] SV_DeactivateServer: <step>` lines (enter, not active,
  pfnServerDeactivate, after it). The next device log shows the exact call
  that crashes. This is a diagnostic change, NOT a fix.
- `scripts/shutdown_diag_patches.py`: iOS crash trace now uses libbacktrace
  `backtrace_simple` (stack walk only, no allocation, no debug info needed)
  and `dladdr` for every PC: `<pc> (<library>+0x<offset>)`. This works
  without dSYMs: offsets are resolved with `CS16-dSYMs.zip` on a Mac. It
  also prints the fault PC and LR from the signal context:
  `Crash address: pc=<p> (<lib>+0x<off>) lr=<p> (<lib>+0x<off>)`. When the
  CPU jumps to 0, the LR is the call site. `backtrace_full` also can take
  seconds in the signal handler, so this may also shorten the crash delay.
- The 4-5 s delay on disconnect / clean quit is not located yet. The new
  shutdown step lines show where shutdown stops; if there is no crash, send
  the log after a disconnect and after a quit.

Run 16 build attempt 1 (run 53276007725): all 5 new patch lines applied, but
engine compile failed at `crash_posix.c`: `<ucontext.h>` on iOS needs
`_XOPEN_SOURCE`. Fixed: the script defines `_XOPEN_SOURCE 700` before
`<ucontext.h>`. Rebuilt as run 17.

Run 16 build attempt 2 (run 53276715790, commit ba5a2c7): IPA job SUCCESS,
simulator job SUCCESS. `build-device.log` has all 5 new patch lines and
`Bundle looks good.`, `valid on disk`.

- Run 16 IPA (NOT tested on a phone yet):
  `runs/17-53276715790/device-macos-15-intel/CS16-iOS.ipa`,
  https://raw.githubusercontent.com/Xenova0/cs1.6-to-ios/ci-logs/runs/17-53276715790/device-macos-15-intel/CS16-iOS.ipa
  size 13,908,649 bytes, sha256
  0f4a6a94cdf1756c0ca996f56d2b81a9a84245afab081c45ff8b438b104c1b7d.
  Zip checked: 1174 entries, NO `.dSYM` entry inside `Payload/CS16.app`.
- Run 16 dSYMs: `CS16-dSYMs.zip`, 8,353,090 bytes, sha256
  592d1a54e34a5dcf5d565ada062997a2e8e2e199710eb4ff5ab41ee9d00d4acf,
  18 dSYMs.
- Device test pending: Quit game (crash trace with addresses + last
  `[SHUTDOWN] SV_UnloadProgs: <step>` line), Disconnect (log for the 4-5 s
  delay), join a map/server (still works).

Known limits (unchanged)

- hamsandwich and mysql are not built (hamsandwich needs executable memory; iOS
  does not allow it without JIT).
- arm64 gamedata offsets, cstrike ReGameDLL hooks (`HasReGameDll=false`) and
  the `geoip` `.mmdb` data file are still for later stages.
- FAKEMETA: `g_pGameRules` address not found, gamerules natives off.
- ZP 4.3 hardcoded x86 pdata offsets need the Android-reference recompiled
  patch (stage 7).
- `register_native` uses 128 prebuilt stubs (no JIT); limit 128 at once.
- `cstrike` x86 code-patch fallbacks and engine `set_lights` detour are off on
  arm64.

## Next step

1. User tests the run 16 IPA (CI run 17, URL above) on the iPhone.
2. Read `engine.log` from **Share logs**:
   - Quit game: the last `[SHUTDOWN] SV_UnloadProgs: <step>` line names the
     call that crashes; `Crash address: pc=... lr=...` and the
     `library+0xoffset` frames are resolved with `CS16-dSYMs.zip`.
   - Disconnect from a game and Quit when there is no crash: keep the log to
     find the 4-5 s delay (last shutdown step, or before `[SHUTDOWN]
     Sys_Quit`).
   - Join a map/server to confirm it still works.
3. Fix the call named by the log (do not guess). Then stage 6/7
   (hamsandwich, ZP).
