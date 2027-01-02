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

    # 2b. cs16-client's HLSDK util.h (not built for CS, kept consistent with
    #     the AMXX HLSDK header): the 64-bit string pool offset is signed, so
    #     the (uintp) cast must be (int).
    patch(os.path.join(cs16, 'dlls', 'util.h'),
          '#define STRING(offset) reinterpret_cast<const char *>(gpGlobals->pStringBase + (uintp)offset)',
          '#define STRING(offset) reinterpret_cast<const char *>(gpGlobals->pStringBase + (int)offset)',
          'cs16-client util.h: signed STRING() offset on 64-bit')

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

    # 3b. AMX Mod X standard plugins (adminslots.amxx) call get_cvar_pointer(
    #     "sv_visiblemaxplayers"). HLDS has this cvar, Xash3D has no server-side
    #     visible-maxplayers cvar, so get_cvar_pointer returned 0 and
    #     get_pcvar_num(0) logged "Invalid CVAR pointer". Register it on the
    #     server so the standard plugin works.
    sv_main = os.path.join(xash, 'engine', 'server', 'sv_main.c')
    patch(sv_main,
          'CVAR_DEFINE( sv_maxclients, "maxplayers", "1", FCVAR_LATCH, "server max capacity" );',
          'CVAR_DEFINE( sv_maxclients, "maxplayers", "1", FCVAR_LATCH, "server max capacity" );\n// compatibility cvar required by AMX Mod X standard plugins (adminslots)\nCVAR_DEFINE_AUTO( sv_visiblemaxplayers, "-1", FCVAR_SERVER, "maximum number of players visible to clients (-1 = maxplayers)" );',
          'engine: sv_visiblemaxplayers cvar for AMXX standard plugins')
    patch(sv_main,
          '\tCvar_RegisterVariable( &sv_maxclients );',
          '\tCvar_RegisterVariable( &sv_maxclients );\n\tCvar_RegisterVariable( &sv_visiblemaxplayers );',
          'engine: register sv_visiblemaxplayers')

    # 4. iOS Quit: the phone crashed (signal 11 at 0x0) after Host_WriteConfig /
    #    FS_SaveVFSConfig. exit() runs atexit handlers and C++ static
    #    destructors of the engine and addon libraries after their memory is
    #    freed. _exit() skips them: config and logs are saved and closed by
    #    then. Each shutdown step logs a [SHUTDOWN] line so a crash inside
    #    Host_ShutdownWithReason shows the exact step.
    patch(os.path.join(xash, 'engine', 'common', 'system.c'),
          '''void Sys_Quit( const char *reason )
{
\tHost_ShutdownWithReason( reason );
\tHost_ExitInMain();
}''',
          '''void Sys_Quit( const char *reason )
{
#if XASH_IOS
\tSys_PrintLog( "[SHUTDOWN] Sys_Quit\\n" );
#endif
\tHost_ShutdownWithReason( reason );
#if XASH_IOS
\t// iOS: the engine runs inside the UIKit app. Returning from main() leaves
\t// the app alive with a black screen. exit() runs atexit handlers and the
\t// C++ static destructors of the engine and the addon libraries after
\t// their memory was freed, which crashed at address 0. _exit() ends the
\t// process at once: the config and the log are saved and closed by now.
\t_exit( 0 );
#endif
\tHost_ExitInMain();
}''',
          'engine: _exit(0) after shutdown on iOS (Quit game)')

    patch(os.path.join(xash, 'engine', 'common', 'host.c'),
          '''\tif( host.status != HOST_ERR_FATAL )
\t\thost.status = HOST_SHUTDOWN; // prepare host to normal shutdown

#if !XASH_DEDICATED
\tif( host.type == HOST_NORMAL && !error )
\t\tHost_WriteConfig();
#endif

\tSV_Shutdown( "Server shutdown\\n" );
\tSV_UnloadProgs();
\tSV_ShutdownFilter();
\tCL_Shutdown();

\tSoundList_Shutdown();
\tMod_Shutdown();
\tXRcon_Shutdown();
\tNET_Shutdown();
\tHTTP_Shutdown();
\tHost_FreeCommon();
\tPlatform_Shutdown();

\tBaseCmd_Shutdown();
\tCmd_Shutdown();
\tCvar_Shutdown();

\t// must be last, console uses this
\tMem_FreePool( &host.mempool );

\t// restore filter
\tSys_RestoreCrashHandler();
\tSys_CloseLog( reason != NULL ? reasoncopy : NULL );
}''',
          '''\tif( host.status != HOST_ERR_FATAL )
\t\thost.status = HOST_SHUTDOWN; // prepare host to normal shutdown

#if XASH_APPLE
\tSys_PrintLog( "[SHUTDOWN] Host_WriteConfig\\n" );
#endif
#if !XASH_DEDICATED
\tif( host.type == HOST_NORMAL && !error )
\t\tHost_WriteConfig();
#endif

#if XASH_APPLE
\tSys_PrintLog( "[SHUTDOWN] SV_Shutdown\\n" );
#endif
\tSV_Shutdown( "Server shutdown\\n" );
#if XASH_APPLE
\tSys_PrintLog( "[SHUTDOWN] SV_UnloadProgs\\n" );
#endif
\tSV_UnloadProgs();
#if XASH_APPLE
\tSys_PrintLog( "[SHUTDOWN] SV_ShutdownFilter\\n" );
#endif
\tSV_ShutdownFilter();
#if XASH_APPLE
\tSys_PrintLog( "[SHUTDOWN] CL_Shutdown\\n" );
#endif
\tCL_Shutdown();

#if XASH_APPLE
\tSys_PrintLog( "[SHUTDOWN] SoundList_Shutdown\\n" );
#endif
\tSoundList_Shutdown();
#if XASH_APPLE
\tSys_PrintLog( "[SHUTDOWN] Mod_Shutdown\\n" );
#endif
\tMod_Shutdown();
#if XASH_APPLE
\tSys_PrintLog( "[SHUTDOWN] XRcon_Shutdown\\n" );
#endif
\tXRcon_Shutdown();
#if XASH_APPLE
\tSys_PrintLog( "[SHUTDOWN] NET_Shutdown\\n" );
#endif
\tNET_Shutdown();
#if XASH_APPLE
\tSys_PrintLog( "[SHUTDOWN] HTTP_Shutdown\\n" );
#endif
\tHTTP_Shutdown();
#if XASH_APPLE
\tSys_PrintLog( "[SHUTDOWN] Host_FreeCommon\\n" );
#endif
\tHost_FreeCommon();
#if XASH_APPLE
\tSys_PrintLog( "[SHUTDOWN] Platform_Shutdown\\n" );
#endif
\tPlatform_Shutdown();

#if XASH_APPLE
\tSys_PrintLog( "[SHUTDOWN] BaseCmd_Shutdown\\n" );
#endif
\tBaseCmd_Shutdown();
#if XASH_APPLE
\tSys_PrintLog( "[SHUTDOWN] Cmd_Shutdown\\n" );
#endif
\tCmd_Shutdown();
#if XASH_APPLE
\tSys_PrintLog( "[SHUTDOWN] Cvar_Shutdown\\n" );
#endif
\tCvar_Shutdown();

\t// must be last, console uses this
#if XASH_APPLE
\tSys_PrintLog( "[SHUTDOWN] Mem_FreePool\\n" );
#endif
\tMem_FreePool( &host.mempool );

\t// restore filter
\tSys_RestoreCrashHandler();
#if XASH_APPLE
\tSys_PrintLog( "[SHUTDOWN] Sys_CloseLog\\n" );
#endif
\tSys_CloseLog( reason != NULL ? reasoncopy : NULL );
}''',
          'engine: log each Host_Shutdown step on iOS')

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

    patch(sv_game,
          '''\tsvgame.globals->maxEntities = GI->max_edicts;
\tsvgame.globals->mapname = SV_MakeString( sv.name );
\tsvgame.globals->startspot = SV_MakeString( sv.startspot );
\tsvgame.globals->time = sv.time;''',
          '''\tsvgame.globals->maxEntities = GI->max_edicts;
\tsvgame.globals->mapname = SV_MakeString( sv.name );
\tsvgame.globals->startspot = SV_MakeString( sv.startspot );
\tsvgame.globals->time = sv.time;
#if XASH_APPLE
\t// 64-bit string pool: mapname is an offset from pStringBase. Log the raw
\t// offset, the base and the text so a garbage map name can be traced to
\t// the engine side or to AMX Mod X.
\tCon_Printf( "[DBG] mapname offset=%d (0x%x) base=%p text '%s'\\n",
\t\t(int)svgame.globals->mapname, (unsigned int)svgame.globals->mapname,
\t\t(const void *)svgame.globals->pStringBase, SV_GetString( svgame.globals->mapname ));
#endif''',
          'engine: log mapname string offset, base and text')

    # 6. iOS crash handler: print library name + offset from the library base
    #    for every frame (dladdr), so a crash trace is usable without dSYMs.
    #    Frames with debug info still print function (file:line) plus the
    #    library+offset.
    crash_bt = os.path.join(xash, 'engine', 'platform', 'posix', 'crash_libbacktrace.c')
    patch(crash_bt,
          '''static void Sys_BacktracePrintSyminfo( void *data, uintptr_t pc, const char *symname, uintptr_t symval, uintptr_t symsize )
{
\tstruct print_data *pd = data;
\tDl_info dlinfo = { 0 };
\tconst char *module_name;

\tif( pd->skip_wrappers )
\t{
\t\tif( Sys_IsCrashHandlerFrame( symname ))
\t\t\treturn;
\t\tpd->skip_wrappers = false;
\t}

\tif( dladdr((void *)pc, &dlinfo ))
\t\tmodule_name = dlinfo.dli_fname;
\telse module_name = NULL;

\tif( symname )
\t{
\t\tif( module_name )
\t\t\tSys_AppendPrint( pd, "%2d: <%s+%d> (%s)\\n", pd->idx++, symname, pc - symval, module_name );
\t\telse
\t\t\tSys_AppendPrint( pd, "%2d: <%s+%d>\\n", pd->idx++, symname, pc - symval );
\t}
\telse
\t{
\t\tif( module_name )
\t\t\tSys_AppendPrint( pd, "%2d: %p (%s)\\n", pd->idx++, pc, module_name );
\t\telse
\t\t\tSys_AppendPrint( pd, "%2d: %p\\n", pd->idx++, pc );
\t}
}''',
          '''// Library base name + offset (dladdr), e.g. "xash+0x1a2b3" or
// "libmm_amxmodx_ios_arm64.dylib+0x9c40". This works without dSYMs: the
// offset can be looked up in the dSYM file of that library on a Mac.
static void Sys_ModuleOffset( uintptr_t pc, const Dl_info *dli, char *out, size_t size )
{
\tconst char *name = dli->dli_fname;
\tconst char *p;

\tif( name )
\t{
\t\tfor( p = name; *p; p++ )
\t\t\tif( *p == '/' ) name = p + 1;
\t}
\telse name = "?";

\tif( dli->dli_fbase )
\t\tQ_snprintf( out, size, "%s+0x%llx", name, (unsigned long long)( pc - (uintptr_t)dli->dli_fbase ));
\telse
\t\tQ_snprintf( out, size, "%s", name );
}

static void Sys_BacktracePrintSyminfo( void *data, uintptr_t pc, const char *symname, uintptr_t symval, uintptr_t symsize )
{
\tstruct print_data *pd = data;
\tDl_info dlinfo = { 0 };
\tchar modoff[256] = "";

\tif( pd->skip_wrappers )
\t{
\t\tif( Sys_IsCrashHandlerFrame( symname ))
\t\t\treturn;
\t\tpd->skip_wrappers = false;
\t}

\tif( dladdr((void *)pc, &dlinfo ))
\t\tSys_ModuleOffset( pc, &dlinfo, modoff, sizeof( modoff ));

\tif( symname )
\t{
\t\tif( modoff[0] )
\t\t\tSys_AppendPrint( pd, "%2d: <%s+%d> (%s)\\n", pd->idx++, symname, (int)( pc - symval ), modoff );
\t\telse
\t\t\tSys_AppendPrint( pd, "%2d: <%s+%d>\\n", pd->idx++, symname, (int)( pc - symval ));
\t}
\telse
\t{
\t\tif( modoff[0] )
\t\t\tSys_AppendPrint( pd, "%2d: %p (%s)\\n", pd->idx++, (void *)pc, modoff );
\t\telse
\t\t\tSys_AppendPrint( pd, "%2d: %p\\n", pd->idx++, (void *)pc );
\t}
}''',
          'crash handler: library+offset in syminfo frames')

    patch(crash_bt,
          '''static int Sys_BacktracePrintFull( void *data, uintptr_t pc, const char *filename, int lineno, const char *function )
{
\tstruct print_data *pd = data;
\tDl_info dlinfo = { 0 };
\tconst char *module_name;

\tif( pd->skip_wrappers )
\t{
\t\tif( Sys_IsCrashHandlerFrame( function ))
\t\t\treturn 0;
\t\tpd->skip_wrappers = false;
\t}

\tif( dladdr((void *)pc, &dlinfo ))
\t\tmodule_name = dlinfo.dli_fname;
\telse module_name = NULL;

\tif( filename && lineno >= 0 && function )
\t{
\t\tfilename = COM_FileWithoutPath( filename );

\t\tif( module_name )
\t\t\tSys_AppendPrint( pd, "%2d: %s (%s:%d) (%s)\\n", pd->idx++, function, filename, lineno, module_name );
\t\telse
\t\t\tSys_AppendPrint( pd, "%2d: %s (%s:%d)\\n", pd->idx++, function, filename, lineno );
\t}''',
          '''static int Sys_BacktracePrintFull( void *data, uintptr_t pc, const char *filename, int lineno, const char *function )
{
\tstruct print_data *pd = data;
\tDl_info dlinfo = { 0 };
\tchar modoff[256] = "";

\tif( pd->skip_wrappers )
\t{
\t\tif( Sys_IsCrashHandlerFrame( function ))
\t\t\treturn 0;
\t\tpd->skip_wrappers = false;
\t}

\tif( dladdr((void *)pc, &dlinfo ))
\t\tSys_ModuleOffset( pc, &dlinfo, modoff, sizeof( modoff ));

\tif( filename && lineno >= 0 && function )
\t{
\t\tfilename = COM_FileWithoutPath( filename );

\t\tif( modoff[0] )
\t\t\tSys_AppendPrint( pd, "%2d: %s (%s:%d) (%s)\\n", pd->idx++, function, filename, lineno, modoff );
\t\telse
\t\t\tSys_AppendPrint( pd, "%2d: %s (%s:%d)\\n", pd->idx++, function, filename, lineno );
\t}''',
          'crash handler: library+offset in full frames')

    # 6b. iOS crash exit: after a real crash the server/game state is corrupt.
    #     Running the full Host_ShutdownWithReason (SV_Shutdown -> game dll ->
    #     AMXX -> CL_Drop) crashed again in the same log (second "Crash: signal
    #     11 at 0x24d"). CL_Crashed() already saved configs and the crash trace
    #     was written straight to the log fd by Sys_CrashDetailsLibbacktrace,
    #     so close the log and end the process at once on iOS.
    crash_posix = os.path.join(xash, 'engine', 'platform', 'posix', 'crash_posix.c')
    patch(crash_posix,
          '''\t// log saved, now we can try to save configs and close log correctly, it may crash
\tif( host.type == HOST_NORMAL )
\t\tCL_Crashed();

\tSys_Quit( "crashed" );''',
          '''\t// log saved, now we can try to save configs and close log correctly, it may crash
\tif( host.type == HOST_NORMAL )
\t\tCL_Crashed();

#if XASH_IOS
\t// iOS: do not run the full shutdown on a crashed state. The game dll and
\t// AMXX hooks faulted again (signal 11 at 0x24d) inside SV_Shutdown in the
\t// run 12/14 logs. Configs are saved by CL_Crashed() and the crash trace is
\t// already in the log fd; close the log and exit with the signal code.
\tSys_CloseLog( "crashed" );
\t_exit( 128 + signal );
#endif
\tSys_Quit( "crashed" );''',
          'crash handler: exit directly on iOS after a crash (no second shutdown crash)')

    # 6c. Finer shutdown logging for the intermittent Quit crash (signal 11 at
    #     0x0): the next device log shows the exact sub-step that was running.
    con_utils = os.path.join(xash, 'engine', 'common', 'con_utils.c')
    patch(con_utils,
          '''\t\tCon_Reportf( "%s()\\n", __func__ );
\t\tHost_InitializeConfig( f, "config.cfg", "archive of cvars" );
\t\tKey_WriteBindings( f );
\t\tCvar_WriteVariables( f, FCVAR_ARCHIVE );
\t\tInfo_WriteVars( f );''',
          '''\t\tCon_Reportf( "%s()\\n", __func__ );
#if XASH_APPLE
\t\tSys_PrintLog( "[SHUTDOWN] Host_WriteConfig: Host_InitializeConfig\\n" );
#endif
\t\tHost_InitializeConfig( f, "config.cfg", "archive of cvars" );
#if XASH_APPLE
\t\tSys_PrintLog( "[SHUTDOWN] Host_WriteConfig: Key_WriteBindings\\n" );
#endif
\t\tKey_WriteBindings( f );
#if XASH_APPLE
\t\tSys_PrintLog( "[SHUTDOWN] Host_WriteConfig: Cvar_WriteVariables\\n" );
#endif
\t\tCvar_WriteVariables( f, FCVAR_ARCHIVE );
#if XASH_APPLE
\t\tSys_PrintLog( "[SHUTDOWN] Host_WriteConfig: Info_WriteVars\\n" );
#endif
\t\tInfo_WriteVars( f );''',
          'engine: log Host_WriteConfig sub-steps on iOS')
    patch(con_utils,
          '''\tNET_SaveMasters();

\tFS_SaveVFSConfig();''',
          '''#if XASH_APPLE
\tSys_PrintLog( "[SHUTDOWN] Host_WriteConfig: NET_SaveMasters\\n" );
#endif
\tNET_SaveMasters();

#if XASH_APPLE
\tSys_PrintLog( "[SHUTDOWN] Host_WriteConfig: FS_SaveVFSConfig\\n" );
#endif
\tFS_SaveVFSConfig();''',
          'engine: log Host_WriteConfig tail sub-steps on iOS')
    patch(sv_main,
          '''\tif( svs.clients )
\t\tSV_FinalMessage( finalmsg, false );''',
          '''#if XASH_APPLE
\tSys_PrintLog( "[SHUTDOWN] SV_Shutdown: SV_FinalMessage\\n" );
#endif
\tif( svs.clients )
\t\tSV_FinalMessage( finalmsg, false );''',
          'engine: log SV_FinalMessage step on iOS')
    patch(sv_main,
          '''\tNET_Config( false, false );
\tSV_DeactivateServer();
\tCL_Drop();''',
          '''\tNET_Config( false, false );
#if XASH_APPLE
\tSys_PrintLog( "[SHUTDOWN] SV_Shutdown: SV_DeactivateServer\\n" );
#endif
\tSV_DeactivateServer();
#if XASH_APPLE
\tSys_PrintLog( "[SHUTDOWN] SV_Shutdown: CL_Drop\\n" );
#endif
\tCL_Drop();''',
          'engine: log SV_DeactivateServer and CL_Drop steps on iOS')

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
