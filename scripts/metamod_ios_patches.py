#!/usr/bin/env python3
"""
iOS patches for FWGS/metamod-fwgs (master, 1.10 era).

Needed because the upstream Metamod is built for x86/arm Linux and Windows:
  * macOS/iOS has no RTLD_DEEPBIND and no /proc/<pid>/maps, and its images
    are Mach-O, not ELF (ElfW), so CSysModule::load() does not compile or
    work there.
  * On iOS the addons (plugins.ini, AMX Mod X core and modules) and the
    server library live in the signed app bundle while the game directory is
    Documents. The engine passes three variables (see apply_patches.py):
        MM_GAMEDLL      absolute path of the real server library (YaPB)
        MM_GAMELIBDIR   AMX Mod X module directory
        MM_ADDONS_ROOT  folder of the bundle that contains addons/
    Metamod must use MM_GAMEDLL instead of auto-detection and resolve
    relative addon paths against MM_ADDONS_ROOT.

The script is idempotent and exits non-zero if an upstream anchor is missing.

usage: metamod_ios_patches.py <metamod-fwgs source dir>
"""
import os
import sys


def patch(path, old, new, what):
    with open(path, 'rb') as f:
        data = f.read().decode('utf-8')

    crlf = '\r\n' in data
    if crlf:
        data = data.replace('\r\n', '\n')

    if new in data:
        print(f'[skip] {what}: already applied')
        return

    count = data.count(old)
    if count != 1:
        sys.exit(f'[fail] {what}: expected 1 match in {path}, found {count}')

    data = data.replace(old, new)
    if crlf:
        data = data.replace('\n', '\r\n')

    with open(path, 'wb') as f:
        f.write(data.encode('utf-8'))
    print(f'[ok]   {what}')


def main():
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    src = sys.argv[1]
    mm = os.path.join(src, 'metamod', 'src')

    sysmod = os.path.join(mm, 'sys_module.cpp')

    # ---- Mach-O builds: no ELF dlsize --------------------------------------
    patch(sysmod,
          '''static ElfW(Addr) dlsize(void *base)
{
\tElfW(Ehdr) *ehdr;''',
          '''#if defined(__APPLE__)
static size_t dlsize(void *base)
{
\t(void)base;
\treturn 0; // Mach-O image size is not needed for plugin hot-reload checks
}
#else
static ElfW(Addr) dlsize(void *base)
{
\tElfW(Ehdr) *ehdr;''',
          'metamod: dlsize stub on Apple')

    patch(sysmod,
          '''\t// The start (virtual) address is always zero, so just return end.
\treturn end;
}''',
          '''\t// The start (virtual) address is always zero, so just return end.
\treturn end;
}
#endif // __APPLE__''',
          'metamod: close dlsize guard on Apple')

    # ---- osconfig.h: Linux-only headers are not in the iOS SDK -------------
    osconfig = os.path.join(src, 'metamod', 'include', 'engine', 'osconfig.h')
    patch(osconfig,
          "\t#include <dlfcn.h>\n\t#include <elf.h>\n\t#include <errno.h>\n",
          "\t#include <dlfcn.h>\n\t#ifndef __APPLE__\n\t#include <elf.h>\n\t#endif\n\t#include <errno.h>\n",
          'metamod osconfig: no elf.h on Apple')
    patch(osconfig,
          "\t#include <link.h>\n",
          "\t#ifndef __APPLE__\n\t#include <link.h>\n\t#endif\n",
          'metamod osconfig: no link.h on Apple')
    patch(osconfig,
          "\t#include <sys/sysinfo.h>\n",
          "\t#ifndef __APPLE__\n\t#include <sys/sysinfo.h>\n\t#endif\n",
          'metamod osconfig: no sys/sysinfo.h on Apple')

    # ---- osdep.h / mplugin.h: iOS libc has stat() only, and .dylib plugins ---
    osdep = os.path.join(mm, 'osdep.h')
    patch(osdep,
          "// Various other windows routine differences.\n#if defined(__linux) || defined(__APPLE__)\n",
          "// iOS/macOS libc has stat() only, there is no stat64 variant.\n#if defined(__APPLE__)\n\t#include <sys/stat.h>\n\t#define stat64 stat\n#endif\n\n"
          "// Various other windows routine differences.\n#if defined(__linux) || defined(__APPLE__)\n",
          'metamod osdep: stat64 maps to stat on Apple')

    patch(os.path.join(mm, 'mplugin.h'),
          '#else\n\tconstexpr char *PLATFORM_DLEXT = ".so";\n#endif',
          '#elif defined(__APPLE__)\n\tconstexpr char *PLATFORM_DLEXT = ".dylib";\n#else\n\tconstexpr char *PLATFORM_DLEXT = ".so";\n#endif',
          'metamod mplugin: plugin extension .dylib on Apple')

    # ---- iOS: no RTLD_DEEPBIND, no /proc maps; resolve bundle addon paths --
    patch(sysmod,
          '''\tif (!m_handle) {
\t\tm_handle = dlopen(filepath, RTLD_NOW | RTLD_LOCAL | RTLD_DEEPBIND);
\t\tif (m_handle) m_free = true;

\t\tchar buf[1024], dummy[1024], path[260];''',
          '''\tif (!m_handle) {
\t\t// iOS/macOS: RTLD_DEEPBIND does not exist and /proc is not available.
\t\t// Resolve relative plugin paths (addons/...) against the bundle addons
\t\t// root the engine passes in MM_ADDONS_ROOT.
#if defined(__APPLE__)
\t\tconst char *addons_root = getenv("MM_ADDONS_ROOT");
\t\tchar resolved[MAX_PATH];
\t\tconst char *openpath = filepath;

\t\tif (addons_root && *addons_root && !is_abs_path(filepath)) {
\t\t\tQ_snprintf(resolved, sizeof(resolved), "%s/%s", addons_root, filepath);
\t\t\tif (access(resolved, R_OK) == 0)
\t\t\t\topenpath = resolved;
\t\t}

\t\tm_handle = dlopen(openpath, RTLD_NOW | RTLD_LOCAL);
\t\tif (m_handle) {
\t\t\tm_free = true;
\t\t\tDl_info info;
\t\t\tvoid *sym = dlsym(m_handle, "Meta_Query");
\t\t\tif (sym && dladdr(sym, &info) && info.dli_fbase) {
\t\t\t\tm_base = (uintptr_t)info.dli_fbase;
\t\t\t\tm_size = 0;
\t\t\t}
\t\t}
#else
\t\tm_handle = dlopen(filepath, RTLD_NOW | RTLD_LOCAL | RTLD_DEEPBIND);
\t\tif (m_handle) m_free = true;

\t\tchar buf[1024], dummy[1024], path[260];''',
          'metamod: Apple dlopen without RTLD_DEEPBIND / proc maps')

    patch(sysmod,
          '''\t\tfclose(fp);
\t}

\treturn m_handle;
}''',
          '''\t\tfclose(fp);
#endif // __APPLE__
\t}

\treturn m_handle;
}''',
          'metamod: close Apple dlopen guard')

    # ---- relative addon paths (plugins.ini, AMXX core) -> bundle -----------
    patch(os.path.join(mm, 'utils.cpp'),
          '''\t// Remove relative path components, if possible.
\tif (!realpath(buf, fullpath)) {
\t\tMETA_DEBUG(4, "Unable to get realpath for '%s': %s", buf,  strerror(errno));
\t\tQ_strlcpy(fullpath, path);
\t}''',
          '''\t// Remove relative path components, if possible.
\tif (!realpath(buf, fullpath)) {
\t\tMETA_DEBUG(4, "Unable to get realpath for '%s': %s", buf,  strerror(errno));

\t\t// iOS: addons live in the signed bundle, not in the game directory.
\t\tconst char *addons_root = getenv("MM_ADDONS_ROOT");
\t\tif (addons_root && *addons_root && !is_abs_path(path)) {
\t\t\tchar bundlepath[MAX_PATH];
\t\t\tQ_snprintf(bundlepath, sizeof(bundlepath), "%s/%s", addons_root, path);
\t\t\tif (realpath(bundlepath, fullpath)) {
\t\t\t\tnormalize_path(fullpath);
\t\t\t\treturn fullpath;
\t\t\t}
\t\t\tQ_strlcpy(fullpath, bundlepath);
\t\t} else {
\t\t\tQ_strlcpy(fullpath, path);
\t\t}
\t}''',
          'metamod: relative addon paths resolve into MM_ADDONS_ROOT')

    # ---- plugin paths: relative addon paths resolve into the bundle --------
    # MPlugin::resolve() asks resolve_dirs() for relative paths; it only looked
    # under g_GameDLL.gamedir (Documents/cstrike). AMXX passes
    # "addons/amxmodx/modules/x_amxx.dylib", so resolving failed and the module
    # never reached Meta_Attach. Try the bundle copy (MM_ADDONS_ROOT) first.
    patch(os.path.join(mm, 'mplugin.cpp'),
          '''char *MPlugin::resolve_dirs(const char *path, char *tempbuf, size_t maxlen) const
{
\t// try in gamedir''',
          '''char *MPlugin::resolve_dirs(const char *path, char *tempbuf, size_t maxlen) const
{
#if defined(__APPLE__)
\t// iOS: addons live in the signed app bundle (MM_ADDONS_ROOT), not in the
\t// writable game directory (Documents).
\tconst char *addons_root = getenv("MM_ADDONS_ROOT");
\tif (addons_root && *addons_root && !is_abs_path(path)) {
\t\tchar suite[MAX_PATH];
\t\tQ_snprintf(tempbuf, maxlen, "%s/%s", addons_root, path);
\t\tif (is_valid_path(tempbuf))
\t\t\treturn tempbuf;
\t\tQ_strlcpy(suite, tempbuf);
\t\tchar *found = resolve_suffix(suite, tempbuf, maxlen);
\t\tif (found)
\t\t\treturn found;
\t}
#endif
\t// try in gamedir''',
          'metamod: resolve relative plugin paths in MM_ADDONS_ROOT')

    # ---- use the server library chosen by the engine (MM_GAMEDLL) ----------
    patch(os.path.join(mm, 'game_support.cpp'),
          '''\tconst char *knownfn = nullptr;
\tchar libpath[MAX_PATH];

\t// First, look for a known game, based on gamedir.''',
          '''\tconst char *knownfn = nullptr;
\tchar libpath[MAX_PATH];

\t// iOS: the engine tells us which server library it would have loaded
\t// (YaPB, which then loads ReGameDLL). Trust it and skip auto-detection.
\tconst char *engine_gamedll = getenv("MM_GAMEDLL");
\tif (engine_gamedll && *engine_gamedll) {
\t\tQ_strlcpy(gamedll->pathname, engine_gamedll);
\t\tQ_strlcpy(gamedll->real_pathname, engine_gamedll);
\t\tconst char *cp = Q_strrchr(gamedll->pathname, '/');
\t\tgamedll->file = cp ? cp + 1 : gamedll->pathname;
\t\tQ_snprintf(gamedll->desc, sizeof(gamedll->desc), "%s (engine override)", gamedll->file);
\t\tMETA_LOG("Using gamedll '%s' from MM_GAMEDLL", gamedll->pathname);
\t\treturn true;
\t}

\t// First, look for a known game, based on gamedir.''',
          'metamod: MM_GAMEDLL overrides game library detection')

    # ---- Xash3D physics interface: do not replace engine functions with
    #      empty proxies when the game library does not provide them ---------
    # The server library behind Metamod (YaPB on this port) fills only
    # SV_CreateEntity and SV_PhysicsEntity. The engine has its own string pool
    # (SV_AllocString/SV_MakeString/SV_GetString) and uses it when
    # physFuncs.pfnAllocString etc. are NULL. Metamod's proxy table sets ALL
    # entries non-NULL, so the engine called mm_AllocString, which returned 0
    # because the game table slot was NULL: every server string became index 0
    # (""), entity class names were empty ("No spawn function for \"\"") and the
    # server crashed at +0x54 with g_pGameRules == NULL.
    patch(os.path.join(mm, 'physint_dllapi.cpp'),
          '''\t\t// TODO: provide physint to plugins, but for now just transparently proxy everything
\t\tQ_memcpy(pFunctionTable, &g_meta_physint, sizeof(*pFunctionTable));
\t}''',
          '''\t\t// TODO: provide physint to plugins, but for now just transparently proxy everything
\t\tQ_memcpy(pFunctionTable, &g_meta_physint, sizeof(*pFunctionTable));

#if defined(__APPLE__)
\t\t// iOS (Xash3D): the game library behind Metamod fills only a few entries
\t\t// (YaPB: SV_CreateEntity, SV_PhysicsEntity). The engine keeps its built-in
\t\t// implementation for every entry that stays NULL, such as the string pool
\t\t// (pfnAllocString / pfnMakeString / pfnGetString). The proxy wrappers return
\t\t// 0 or "" when the game library has no such function, so a non-NULL wrapper
\t\t// replaces the engine function with an empty one: every server string
\t\t// becomes "" and no entity can spawn. Leave each slot NULL when the game
\t\t// library leaves it NULL.
\t\t{
\t\t\tconst physics_interface_t *src = g_GameDLL.funcs.physint_table;

#define MM_PHYSINT_OPTIONAL(field) \\
\t\t\tif (src->field == nullptr) \\
\t\t\t\tpFunctionTable->field = nullptr
\t\t\tMM_PHYSINT_OPTIONAL(SV_CreateEntity);
\t\t\tMM_PHYSINT_OPTIONAL(SV_PhysicsEntity);
\t\t\tMM_PHYSINT_OPTIONAL(SV_LoadEntities);
\t\t\tMM_PHYSINT_OPTIONAL(SV_UpdatePlayerBaseVelocity);
\t\t\tMM_PHYSINT_OPTIONAL(SV_AllowSaveGame);
\t\t\tMM_PHYSINT_OPTIONAL(SV_TriggerTouch);
\t\t\tMM_PHYSINT_OPTIONAL(SV_CheckFeatures);
\t\t\tMM_PHYSINT_OPTIONAL(DrawDebugTriangles);
\t\t\tMM_PHYSINT_OPTIONAL(DrawNormalTriangles);
\t\t\tMM_PHYSINT_OPTIONAL(DrawOrthoTriangles);
\t\t\tMM_PHYSINT_OPTIONAL(ClipMoveToEntity);
\t\t\tMM_PHYSINT_OPTIONAL(ClipPMoveToEntity);
\t\t\tMM_PHYSINT_OPTIONAL(SV_EndFrame);
\t\t\tMM_PHYSINT_OPTIONAL(pfnPrepWorldFrame);
\t\t\tMM_PHYSINT_OPTIONAL(pfnCreateEntitiesInRestoreList);
\t\t\tMM_PHYSINT_OPTIONAL(pfnAllocString);
\t\t\tMM_PHYSINT_OPTIONAL(pfnMakeString);
\t\t\tMM_PHYSINT_OPTIONAL(pfnGetString);
\t\t\tMM_PHYSINT_OPTIONAL(pfnRestoreDecal);
\t\t\tMM_PHYSINT_OPTIONAL(PM_PlayerTouch);
\t\t\tMM_PHYSINT_OPTIONAL(Mod_ProcessUserData);
\t\t\tMM_PHYSINT_OPTIONAL(SV_HullForBsp);
\t\t\tMM_PHYSINT_OPTIONAL(SV_PlayerThink);
#undef MM_PHYSINT_OPTIONAL
\t\t}
#endif
\t}''',
          'metamod: keep engine physint functions when the game library has none')

    # ---- CMake: Apple clang flag compatibility -----------------------------
    cm = os.path.join(src, 'metamod', 'CMakeLists.txt')
    patch(cm,
          "\t\t-fcf-protection=none\n",
          "\t\t$<$<NOT:$<PLATFORM_ID:Darwin>>:-fcf-protection=none>\n",
          'metamod cmake: no -fcf-protection on Darwin')

    patch(cm,
          "    list(APPEND METAMOD_LINK_OPTIONS $<$<CONFIG:Release>:-s>)",
          "    list(APPEND METAMOD_LINK_OPTIONS $<$<AND:$<CONFIG:Release>,$<NOT:$<PLATFORM_ID:Darwin>>>:-s>)",
          'metamod cmake: no GNU -s strip flag on Darwin')

    patch(cm,
          "if (USE_STATIC_RUNTIME)\n",
          "if (USE_STATIC_RUNTIME AND NOT APPLE)\n",
          'metamod cmake: no GNU static runtime flags on Darwin')

    patch(cm,
          "if (UNIX)\n    target_link_libraries(metamod PRIVATE dl pthread)\n",
          "if (APPLE)\n    target_link_libraries(metamod PRIVATE pthread)\n    target_link_options(metamod PRIVATE -undefined dynamic_lookup) # host symbols come from the engine and AMX Mod X\nelseif (UNIX)\n    target_link_libraries(metamod PRIVATE dl pthread)\n",
          'metamod cmake: link pthread only on Darwin')

    print('Metamod iOS patches applied.')


if __name__ == '__main__':
    main()
