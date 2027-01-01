#!/usr/bin/env python3
"""
Applies this port's changes to the upstream sources.

Plain string replacements instead of .patch files: some upstream files are
checked out with CRLF line endings (ReGameDLL_CS .gitattributes), which breaks
`git apply` depending on the platform. Every replacement must match exactly once,
and running the script twice is harmless.

usage: apply_patches.py <xash3d-fwgs dir> <cs16-client dir> <this repo dir>
"""
import os
import shutil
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
    xash, cs16, repo = sys.argv[1:4]

    # 1. Our launcher replaces the stock "launch options" dialog. The engine's
    #    build compiles every .c/.m file in platform/ios, so the zip importer
    #    only needs to be dropped next to it.
    ios_dir = os.path.join(xash, 'engine', 'platform', 'ios')
    shutil.copyfile(os.path.join(repo, 'ios', 'launcher.m'), os.path.join(ios_dir, 'launchdialog.m'))
    for name in ('zipimport.c', 'zipimport.h'):
        shutil.copyfile(os.path.join(repo, 'ios', name), os.path.join(ios_dir, name))
    print('[ok]   engine: iOS launcher and zip importer added')

    # 1b. waf always targets arm64 for iOS; let the simulator build target the host
    #     architecture (x86_64 on Intel Macs) through IOS_TARGET_ARCH.
    patch(os.path.join(xash, 'scripts', 'waifulib', 'xcompile.py'),
          "\t\tself.target = '--target=aarch64-apple-ios'",
          "\t\tself.target = '--target=%s-apple-ios' % os.environ.get('IOS_TARGET_ARCH', 'aarch64')",
          'waf: configurable iOS target architecture')

    # 1c. waf detects the target CPU by asking the compiler for its predefined macros,
    #     without CFLAGS, so it reports the host CPU. On an Intel Mac the arm64 iPhone
    #     build was treated as x86_64 and got x86 SIMD code (opus). Putting the target
    #     triple into the compiler command makes the detection see the real target.
    patch(os.path.join(xash, 'scripts', 'waifulib', 'xcompile.py'),
          "\tdef cc(self):\n\t\treturn 'clang'\n\n\tdef cxx(self):\n\t\treturn 'clang++'",
          "\tdef cc(self):\n\t\treturn 'clang ' + self.target\n\n\tdef cxx(self):\n\t\treturn 'clang++ ' + self.target",
          'waf: detect the iOS target CPU, not the host one')

    # 1d. Engine: on iOS, load Metamod from addons/metamod/dlls at startup when
    #     the app bundle ships it (the same chain the Android port uses, see
    #     engine/common/lib_common.c in the Android reference). All addon code
    #     lives in the signed app bundle; XASH3D_ADDONS_ROOT (set by launcher.m)
    #     points to the bundle folder that contains addons/ (CS16.app/cstrike).
    lib_common = os.path.join(xash, 'engine', 'common', 'lib_common.c')
    patch(lib_common,
          '''#include <ctype.h>
''',
          '''#include <ctype.h>
#if XASH_APPLE
#include <stdlib.h>
#include <unistd.h>
extern fs_api_t g_fsapi; // engine filesystem interface (filesystem_engine.c)
#endif
''',
          'engine: lib_common.h headers')

    patch(lib_common,
          '''/*
==============
COM_GetCommonLibraryPath
''',
          '''#if XASH_APPLE
/*
=============================================================================

	AMX MOD X SUPPORT (iOS)

If <XASH3D_ADDONS_ROOT>/addons/metamod/dlls/libmetamod_ios_arm64.dylib
exists, the engine loads Metamod as the server library. Metamod then loads
AMX Mod X (addons/metamod/plugins.ini) and the original server library.

XASH3D_ADDONS_ROOT is the signed bundle folder that contains addons/
(CS16.app/cstrike). Paths are passed to Metamod and AMX Mod X through:
  MM_GAMEDLL      absolute path of the server library the engine would load
  MM_GAMELIBDIR   directory with AMX Mod X module libraries
  MM_ADDONS_ROOT  bundle folder containing addons/

=============================================================================
*/
static qboolean COM_AMXX_SetupIOS( char *out, size_t size, const char *realdll )
{
	const char *root = getenv( "XASH3D_ADDONS_ROOT" );
	const char *gamelibdir = getenv( "XASH3D_GAMELIBDIR" );
	char testpath[MAX_SYSPATH];

	if( !COM_StringEmptyOrNULL( getenv( "XASH3D_DISABLE_AMXX" )))
		return false;

	if( COM_StringEmptyOrNULL( root ))
		return false;

	Q_snprintf( testpath, sizeof( testpath ), "%s/addons/metamod/dlls/libmetamod_ios_arm64.dylib", root );

	if( access( testpath, R_OK ) != 0 )
		return false;

	if( !COM_StringEmptyOrNULL( realdll ) && !Q_stristr( realdll, "metamod" ))
	{
		char gamelib[MAX_SYSPATH];
		qboolean gamedll_set = false;

		if( !COM_StringEmptyOrNULL( gamelibdir ))
		{
			Q_snprintf( gamelib, sizeof( gamelib ), "%s/%s", gamelibdir, COM_FileWithoutPath( realdll ));

			if( access( gamelib, R_OK ) == 0 )
			{
				setenv( "MM_GAMEDLL", gamelib, 1 );
				gamedll_set = true;
			}
		}

		if( !gamedll_set && g_fsapi.GetFullDiskPath( gamelib, sizeof( gamelib ), realdll, false ))
		{
			setenv( "MM_GAMEDLL", gamelib, 1 );
			gamedll_set = true;
		}

		Con_Reportf( S_NOTE "%s: AMX Mod X chain enabled, gamedll %s\\n", __func__, gamedll_set ? gamelib : "<autodetect>" );
	}

	setenv( "MM_GAMELIBDIR", va( "%s/addons/amxmodx/modules", root ), 1 );
	setenv( "MM_ADDONS_ROOT", root, 1 );
	setenv( "XASH3D_AMXX_TRIED", "1", 1 );

	Con_Reportf( S_NOTE "%s: loading Metamod from %s\\n", __func__, testpath );
	Q_strncpy( out, testpath, size );
	return true;
}
#endif // XASH_APPLE

/*
==============
COM_GetCommonLibraryPath
''',
          'engine: Metamod/AMX Mod X loader for iOS')

    patch(lib_common,
          '''\t\telse COM_GenerateServerLibraryPath( NULL, out, size );
\t\tbreak;''',
          '''\t\telse COM_GenerateServerLibraryPath( NULL, out, size );

#if XASH_APPLE
		// load Metamod from the bundle addons instead of the server library
		{
			char mmpath[MAX_SYSPATH];

			if( COM_AMXX_SetupIOS( mmpath, sizeof( mmpath ), out ))
				Q_strncpy( out, mmpath, size );
		}
#endif
\t\tbreak;''',
          'engine: use Metamod for LIBRARY_SERVER on iOS')

    # 2. YaPB: look for the CS server library in XASH3D_GAMELIBDIR on iOS too, not
    #    only on Android. On iOS the libraries live in the signed app bundle while
    #    the current directory is Documents.
    patch(os.path.join(cs16, '3rdparty', 'yapb', 'src', 'engine.cpp'),
          '''      if (plat.android) {
         // this will be removed as soon as mod downloader will be implemented on engine side
         auto gamelibdir = plat.env ("XASH3D_GAMELIBDIR");''',
          '''      // android and ios ports keep game libraries outside of the (writable) game directory,
      // their launchers tell us where via XASH3D_GAMELIBDIR
      if (plat.android || *plat.env ("XASH3D_GAMELIBDIR") != '\\0') {
         // this will be removed as soon as mod downloader will be implemented on engine side
         auto gamelibdir = plat.env ("XASH3D_GAMELIBDIR");''',
          'yapb: XASH3D_GAMELIBDIR on every platform')

    # 3. ReGameDLL: filesystem_stdio is searched only in the current directory.
    #    On iOS that's Documents, the library is in the app bundle next to the
    #    executable, so the lookup failed, g_pFileSystem stayed NULL and the
    #    server crashed in BotPhraseManager::Initialize on every map load.
    interface_cpp = os.path.join(cs16, '3rdparty', 'ReGameDLL_CS', 'regamedll', 'public', 'interface.cpp')
    patch(interface_cpp,
          '''// Purpose: Loads a DLL/component from disk and returns a handle to it''',
          '''#if !defined(_WIN32) && !defined(__ANDROID__)
#if defined(__APPLE__)
#include <mach-o/dyld.h>
#endif

// Directory of the running executable. The engine keeps its libraries
// (filesystem_stdio among them) next to it, which isn't always the current
// directory: on iOS the code lives in the app bundle and cwd is Documents.
static bool Sys_GetExecutableDir(char *out, size_t size)
{
#if defined(__APPLE__)
	uint32_t len = (uint32_t)size;
	if (_NSGetExecutablePath(out, &len) != 0)
		return false;
#else
	ssize_t len = readlink("/proc/self/exe", out, size - 1);
	if (len <= 0)
		return false;
	out[len] = '\\0';
#endif
	char *slash = strrchr(out, '/');
	if (!slash)
		return false;
	*slash = '\\0';
	return true;
}
#endif

// Purpose: Loads a DLL/component from disk and returns a handle to it''',
          'regamedll: executable directory helper')

    patch(interface_cpp,
          '''\t\t_snprintf(str, sizeof(str), "%s.so", szAbsoluteModuleName);
\t\thDLL = dlopen(str, RTLD_NOW);
#endif
\t}

\treturn reinterpret_cast<CSysModule *>(hDLL);''',
          '''\t\t_snprintf(str, sizeof(str), "%s.so", szAbsoluteModuleName);
\t\thDLL = dlopen(str, RTLD_NOW);
#endif
\t}

#if !defined(_WIN32) && !defined(__ANDROID__)
	if (!hDLL && pModuleName[0] != '/')
	{
		char szExeDir[1024];
		if (Sys_GetExecutableDir(szExeDir, sizeof(szExeDir)))
		{
			_snprintf(szAbsoluteModuleName, sizeof(szAbsoluteModuleName), "%s/%s", szExeDir, pModuleName);
			hDLL = dlopen(szAbsoluteModuleName, RTLD_NOW);
		}
	}
#endif

	return reinterpret_cast<CSysModule *>(hDLL);''',
          'regamedll: load filesystem_stdio from the executable directory')

    # 4. iOS Quit: after the engine finished its shutdown (config saved, log
    #    closed), end the process. Returning from main() in a UIKit app leaves
    #    the app running with a black screen.
    patch(os.path.join(xash, 'engine', 'common', 'system.c'),
          '''void Sys_Quit( const char *reason )
{
\tHost_ShutdownWithReason( reason );
\tHost_ExitInMain();
}''',
          '''void Sys_Quit( const char *reason )
{
\tHost_ShutdownWithReason( reason );
#if XASH_IOS
\t// iOS: the engine runs inside the UIKit app. Returning from main() leaves
\t// the app alive with a black screen, so end the process once shutdown
\t// (config save, log close) is complete.
\texit( 0 );
#endif
\tHost_ExitInMain();
}''',
          'engine: exit(0) after shutdown on iOS (Quit game)')

    # 5. iOS debugging: log map load and every entity spawn to engine.log so a
    #    crash at map load shows the last step that ran. The logs repeat the
    #    engine messages; the crash trace itself comes from the crash handler.
    sv_game = os.path.join(xash, 'engine', 'server', 'sv_game.c')
    patch(sv_game,
          '''\t\t\tif( svgame.dllFuncs.pfnSpawn( ent ) == -1 )
\t\t\t{
\t\t\t\t// game rejected the spawn''',
          '''#if XASH_APPLE
\t\t\tCon_Printf( "[DBG] spawn %i classname '%s'\\n", NUM_FOR_EDICT( ent ), SV_GetString( ent->v.classname ));
#endif
\t\t\tif( svgame.dllFuncs.pfnSpawn( ent ) == -1 )
\t\t\t{
\t\t\t\t// game rejected the spawn''',
          'engine: log entity spawn before pfnSpawn')

    patch(sv_game,
          '''\t// spawn the rest of the entities on the map
\tSV_LoadFromFile( mapname, sv.worldmodel->entities );''',
          '''\t// spawn the rest of the entities on the map
#if XASH_APPLE
\tCon_Printf( "[DBG] SV_SpawnEntities: start %s\\n", mapname );
#endif
\tSV_LoadFromFile( mapname, sv.worldmodel->entities );
#if XASH_APPLE
\tCon_Printf( "[DBG] SV_SpawnEntities: done %s\\n", mapname );
#endif''',
          'engine: log SV_SpawnEntities start and end')

    sv_init = os.path.join(xash, 'engine', 'server', 'sv_init.c')
    patch(sv_init,
          '''qboolean SV_SpawnServer( const char *mapname, const char *startspot, qboolean background )
{
\tint\t\ti;

\tSV_SetupClients();''',
          '''qboolean SV_SpawnServer( const char *mapname, const char *startspot, qboolean background )
{
\tint\t\ti;

#if XASH_APPLE
\tCon_Printf( "[DBG] SV_SpawnServer: start %s\\n", mapname );
#endif
\tSV_SetupClients();''',
          'engine: log SV_SpawnServer start')

    patch(sv_init,
          '''\tsv.worldmodel = sv.models[WORLD_INDEX] = Mod_LoadWorld( sv.model_precache[WORLD_INDEX], true );
\tCRC32_MapFile( &sv.worldmapCRC, sv.model_precache[WORLD_INDEX], svs.maxclients > 1 );''',
          '''\tsv.worldmodel = sv.models[WORLD_INDEX] = Mod_LoadWorld( sv.model_precache[WORLD_INDEX], true );
#if XASH_APPLE
\tCon_Printf( "[DBG] SV_SpawnServer: world model loaded (%s)\\n", sv.name );
#endif
\tCRC32_MapFile( &sv.worldmapCRC, sv.model_precache[WORLD_INDEX], svs.maxclients > 1 );''',
          'engine: log world model loaded')


if __name__ == '__main__':
    main()
