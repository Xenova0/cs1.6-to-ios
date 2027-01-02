#!/usr/bin/env python3
"""
Run 16 (2027-01-02): shutdown and crash diagnostics for iOS.

Called by scripts/build.sh after scripts/apply_patches.py.
Plain string replacements; every replacement must match exactly once, and
running the script twice is harmless.

usage: shutdown_diag_patches.py <xash3d-fwgs dir>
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
    xash = sys.argv[1]
    sv_game = os.path.join(xash, 'engine', 'server', 'sv_game.c')
    sv_init = os.path.join(xash, 'engine', 'server', 'sv_init.c')
    crash_bt = os.path.join(xash, 'engine', 'platform', 'posix', 'crash_libbacktrace.c')
    crash_posix = os.path.join(xash, 'engine', 'platform', 'posix', 'crash_posix.c')

    # 7. Run 16 (2027-01-02): Quit game on the phone crashes (signal 11 at 0x0)
    #    right after the "[SHUTDOWN] SV_UnloadProgs" line. The run 15 device
    #    log proves the crash is INSIDE SV_UnloadProgs: the next step line
    #    "[SHUTDOWN] SV_ShutdownFilter" never printed. Log every call in
    #    SV_UnloadProgs and SV_DeactivateServer so the next device log shows
    #    the exact call.
    patch(sv_game,
          '''void SV_UnloadProgs( void )
{
\tpending_cvar_t *pending_cvars_list;

\tif( !svgame.hInstance )
\t\treturn;

\tSV_DeactivateServer ();
\tDelta_Shutdown ();
\t/// TODO: reenable this when
\t/// SV_UnloadProgs will be disabled
\t//Mod_ClearUserData ();

\tpending_cvars_list = Cvar_PrepareToUnlink( FCVAR_EXTDLL );

\tif( svgame.dllFuncs2.pfnGameShutdown != NULL )
\t\tsvgame.dllFuncs2.pfnGameShutdown ();

\t// now we can unload cvars
\tCvar_FullSet( "host_gameloaded", "0", FCVAR_READ_ONLY );

\t// free entity baselines
\tZ_Free( svs.static_entities );
\tZ_Free( svs.baselines );
\tsvs.baselines = NULL;

\t// remove server cmds
\tSV_KillOperatorCommands();

\t// must unlink all game cvars,
\t// before pointers on them will be lost...
\tCvar_UnlinkPendingCvars( pending_cvars_list );
\tCmd_Unlink( CMD_SERVERDLL );

\tSV_FreeStringPool();

\tMod_ResetStudioAPI ();

\tCOM_FreeLibrary( svgame.hInstance );
\tMem_FreePool( &svgame.mempool );
\tmemset( &svgame, 0, sizeof( svgame ));
}''',
          '''void SV_UnloadProgs( void )
{
\tpending_cvar_t *pending_cvars_list;

\tif( !svgame.hInstance )
\t\treturn;

#if XASH_APPLE
\tSys_PrintLog( "[SHUTDOWN] SV_UnloadProgs: SV_DeactivateServer\\n" );
#endif
\tSV_DeactivateServer ();
#if XASH_APPLE
\tSys_PrintLog( "[SHUTDOWN] SV_UnloadProgs: Delta_Shutdown\\n" );
#endif
\tDelta_Shutdown ();
\t/// TODO: reenable this when
\t/// SV_UnloadProgs will be disabled
\t//Mod_ClearUserData ();

#if XASH_APPLE
\tSys_PrintLog( "[SHUTDOWN] SV_UnloadProgs: Cvar_PrepareToUnlink\\n" );
#endif
\tpending_cvars_list = Cvar_PrepareToUnlink( FCVAR_EXTDLL );

#if XASH_APPLE
\tSys_PrintLog( "[SHUTDOWN] SV_UnloadProgs: pfnGameShutdown\\n" );
#endif
\tif( svgame.dllFuncs2.pfnGameShutdown != NULL )
\t\tsvgame.dllFuncs2.pfnGameShutdown ();
#if XASH_APPLE
\tSys_PrintLog( "[SHUTDOWN] SV_UnloadProgs: after pfnGameShutdown\\n" );
#endif

\t// now we can unload cvars
\tCvar_FullSet( "host_gameloaded", "0", FCVAR_READ_ONLY );

\t// free entity baselines
\tZ_Free( svs.static_entities );
\tZ_Free( svs.baselines );
\tsvs.baselines = NULL;

\t// remove server cmds
#if XASH_APPLE
\tSys_PrintLog( "[SHUTDOWN] SV_UnloadProgs: SV_KillOperatorCommands\\n" );
#endif
\tSV_KillOperatorCommands();

\t// must unlink all game cvars,
\t// before pointers on them will be lost...
#if XASH_APPLE
\tSys_PrintLog( "[SHUTDOWN] SV_UnloadProgs: Cvar_UnlinkPendingCvars\\n" );
#endif
\tCvar_UnlinkPendingCvars( pending_cvars_list );
#if XASH_APPLE
\tSys_PrintLog( "[SHUTDOWN] SV_UnloadProgs: Cmd_Unlink\\n" );
#endif
\tCmd_Unlink( CMD_SERVERDLL );

#if XASH_APPLE
\tSys_PrintLog( "[SHUTDOWN] SV_UnloadProgs: SV_FreeStringPool\\n" );
#endif
\tSV_FreeStringPool();

#if XASH_APPLE
\tSys_PrintLog( "[SHUTDOWN] SV_UnloadProgs: Mod_ResetStudioAPI\\n" );
#endif
\tMod_ResetStudioAPI ();

#if XASH_APPLE
\tSys_PrintLog( "[SHUTDOWN] SV_UnloadProgs: COM_FreeLibrary\\n" );
#endif
\tCOM_FreeLibrary( svgame.hInstance );
#if XASH_APPLE
\tSys_PrintLog( "[SHUTDOWN] SV_UnloadProgs: Mem_FreePool\\n" );
#endif
\tMem_FreePool( &svgame.mempool );
\tmemset( &svgame, 0, sizeof( svgame ));
#if XASH_APPLE
\tSys_PrintLog( "[SHUTDOWN] SV_UnloadProgs: done\\n" );
#endif
}''',
          'engine: log SV_UnloadProgs sub-steps on iOS')

    patch(sv_init,
          '''void SV_DeactivateServer( void )
{
\tconst char\t*cycle = Cvar_VariableString( "disconcfgfile" );

\tif( !COM_StringEmptyOrNULL( cycle ))
\t\tCbuf_AddTextf( "exec %s\\n", cycle );

\tif( !COM_StringEmpty( sv.name ))
\t\tCbuf_AddTextf( "exec maps/%s_unload.cfg\\n", sv.name );

\tif( !svs.initialized || sv.state == ss_dead )
\t\treturn;

\tSV_InactivateClients();

\tsvgame.globals->time = sv.time;
\tsvgame.dllFuncs.pfnServerDeactivate();
\tHost_SetServerState( ss_dead );''',
          '''void SV_DeactivateServer( void )
{
\tconst char\t*cycle = Cvar_VariableString( "disconcfgfile" );

#if XASH_APPLE
\tSys_PrintLog( "[SHUTDOWN] SV_DeactivateServer: enter\\n" );
#endif
\tif( !COM_StringEmptyOrNULL( cycle ))
\t\tCbuf_AddTextf( "exec %s\\n", cycle );

\tif( !COM_StringEmpty( sv.name ))
\t\tCbuf_AddTextf( "exec maps/%s_unload.cfg\\n", sv.name );

\tif( !svs.initialized || sv.state == ss_dead )
\t{
#if XASH_APPLE
\t\tSys_PrintLog( "[SHUTDOWN] SV_DeactivateServer: not active\\n" );
#endif
\t\treturn;
\t}

\tSV_InactivateClients();

\tsvgame.globals->time = sv.time;
#if XASH_APPLE
\tSys_PrintLog( "[SHUTDOWN] SV_DeactivateServer: pfnServerDeactivate\\n" );
#endif
\tsvgame.dllFuncs.pfnServerDeactivate();
#if XASH_APPLE
\tSys_PrintLog( "[SHUTDOWN] SV_DeactivateServer: done pfnServerDeactivate\\n" );
#endif
\tHost_SetServerState( ss_dead );''',
          'engine: log SV_DeactivateServer sub-steps on iOS')

    # 7b. iOS crash trace without dSYMs inside the app: backtrace_full reads
    #     debug info in the signal handler. With no dSYM it printed "no debug
    #     info in Mach-O executable" for every frame (no addresses), and it
    #     can take seconds. backtrace_simple only walks the stack and never
    #     allocates; dladdr gives library base + offset for each PC, which the
    #     CS16-dSYMs.zip files can resolve on a Mac. Also print the fault PC
    #     and LR from the signal context in crash_posix.c.
    patch(crash_bt,
          '''int Sys_CrashDetailsLibbacktrace( int logfd, char *message, int len, size_t max_len )
{
\tstruct print_data pd =
\t{
\t\t.message = message + len,
\t\t.message_size = max_len - len,
\t\t.logfd = logfd,
\t\t.len = len,
\t\t.skip_wrappers = true,
\t};

\tbacktrace_full( g_bt_state, 0, Sys_BacktracePrintFull, Sys_BacktracePrintError, &pd );

\treturn pd.len;
}''',
          '''static int Sys_BacktracePrintSimple( void *data, uintptr_t pc )
{
\tstruct print_data *pd = data;
\tDl_info dlinfo = { 0 };
\tchar modoff[256] = "";

\tif( dladdr((void *)pc, &dlinfo ))
\t\tSys_ModuleOffset( pc, &dlinfo, modoff, sizeof( modoff ));

\tif( modoff[0] )
\t\tSys_AppendPrint( pd, "%2d: %p (%s)\\n", pd->idx++, (void *)pc, modoff );
\telse
\t\tSys_AppendPrint( pd, "%2d: %p\\n", pd->idx++, (void *)pc );

\treturn 0;
}

int Sys_CrashDetailsLibbacktrace( int logfd, char *message, int len, size_t max_len )
{
\tstruct print_data pd =
\t{
\t\t.message = message + len,
\t\t.message_size = max_len - len,
\t\t.logfd = logfd,
\t\t.len = len,
\t\t.skip_wrappers = true,
\t};

\t// iOS: backtrace_full reads debug info (DWARF/dSYM) from a signal handler.
\t// With no dSYM inside the app it printed "no debug info in Mach-O
\t// executable" for every frame (no addresses), and it can take seconds.
\t// backtrace_simple only walks the stack and never allocates; dladdr gives
\t// the library base and offset for each PC so the dSYMs on a Mac resolve it.
\tbacktrace_simple( g_bt_state, 0, Sys_BacktracePrintSimple, Sys_BacktracePrintError, &pd );

\treturn pd.len;
}''',
          'crash handler: use backtrace_simple with library+offset (fast, no debug info)')

    patch(crash_posix,
          '''#include "library.h"
#include "input.h"
#include "crash.h"''',
          '''#include "library.h"
#include "input.h"
#include "crash.h"

#if XASH_APPLE
// <ucontext.h> on iOS needs _XOPEN_SOURCE (the ucontext API is deprecated)
#ifndef _XOPEN_SOURCE
#define _XOPEN_SOURCE 700
#endif
#include <dlfcn.h>
#include <ucontext.h>
#endif''',
          'crash handler: dlfcn/ucontext headers for iOS')

    patch(crash_posix,
          '''\t// now get log fd and write trace directly to log
\tint logfd = Sys_LogFileNo();
\tif( logfd >= 0 )
\t\tunused = write( logfd, crash_message, len );
\t(void)unused;''',
          '''\t// now get log fd and write trace directly to log
\tint logfd = Sys_LogFileNo();
\tif( logfd >= 0 )
\t\tunused = write( logfd, crash_message, len );
\t(void)unused;

#if XASH_APPLE
\t// Print the faulting PC and the link register with library base and
\t// offset (dladdr). If the CPU jumped to 0, the PC is 0 and the LR is the
\t// call site; both can be resolved with the dSYMs on a Mac.
\t{
\t\tucontext_t *uc = (ucontext_t *)context;
\t\tuintptr_t crashpc = 0, crashlr = 0;
\t\tDl_info dpc = { 0 }, dlr = { 0 };
\t\tchar line[512];
\t\tint line_len;

#if defined(__arm64__) || defined(__aarch64__)
\t\tif( uc )
\t\t{
\t\t\tcrashpc = (uintptr_t)uc->uc_mcontext->__ss.__pc;
\t\t\tcrashlr = (uintptr_t)uc->uc_mcontext->__ss.__lr;
\t\t}
#elif defined(__x86_64__)
\t\tif( uc )
\t\t\tcrashpc = (uintptr_t)uc->uc_mcontext->__ss.__rip;
#endif
\t\tdladdr((void *)crashpc, &dpc );
\t\tdladdr((void *)crashlr, &dlr );
\t\tline_len = Q_snprintf( line, sizeof( line ),
\t\t\t"Crash address: pc=%p (%s+0x%llx) lr=%p (%s+0x%llx)\\n",
\t\t\t(void *)crashpc, dpc.dli_fbase ? dpc.dli_fname : "?",
\t\t\tdpc.dli_fbase ? (unsigned long long)( crashpc - (uintptr_t)dpc.dli_fbase ) : 0ull,
\t\t\t(void *)crashlr, dlr.dli_fbase ? dlr.dli_fname : "?",
\t\t\tdlr.dli_fbase ? (unsigned long long)( crashlr - (uintptr_t)dlr.dli_fbase ) : 0ull );
\t\tif( line_len > 0 )
\t\t{
\t\t\tssize_t wr = write( STDERR_FILENO, line, line_len );
\t\t\tif( logfd >= 0 )
\t\t\t\twr = write( logfd, line, line_len );
\t\t\t(void)wr;
\t\t}
\t}
#endif''',
          'crash handler: print fault PC and LR with library+offset on iOS')


if __name__ == '__main__':
    main()
