#!/usr/bin/env python3
"""
Run 14 AMX Mod X patches for 64-bit string / join crash diagnostics.

Applied to the AMX Mod X 1.10 tree after amxx_ios_patches.py (idempotent):

  - amxxlog.cpp: log the raw mapname string_t offset, gpGlobals->pStringBase,
    the computed pointer and the text at MapChange ("Mapchange to ..." lines
    showed garbage map names on an older build). The engine logs the same
    values in SV_SpawnEntities ("[DBG] mapname ...").
  - meta_api.cpp: log the client join steps (ClientConnect, ClientPutInServer,
    bot join in ClientUserInfoChanged) to engine.log, so the last step is
    known when a join crashes.

64-bit note (CORRECTED after the run 14 device log): Xash3D on 64-bit
returns signed 32-bit string_t offsets (SV_MakeString: (int)(ptr - pStringBase),
else SV_AllocString), and they can be NEGATIVE. The earlier note that "no wrong
cast was found" was wrong: the AMXX build uses alliedmodders/hlsdk, whose
dlls/util.h has
    #define STRING(offset) ((const char *)(gpGlobals->pStringBase + (unsigned int)(offset)))
Casting -690415964 (0xd6d916a4) to unsigned int zero-extends it, so AMXX got
0x12eb9c028 + 0xd6d916a4 = 0x20592d6cc (garbage) instead of
0x12eb9c028 - 0x2926e95c = 0x10592d6cc. That made the map name garbage and crash
at join. scripts/amxx_string_patch.py now changes the macro to (int)(offset)
in the build (core and all modules include that header through meta_api.h ->
sdk_util.h -> <util.h>) and fails the build if the patch does not apply.
Metamod's own util.h already uses int; ReGameDLL's QString uses int when
XASH_64BIT is set; Xash's own string_t is int. The globalvars_t layout in
metamod-fwgs, the HLSDK/metamod-hl1 headers and Xash progdefs.h matches.

usage: amxx_join_patches.py <amxmodx source dir>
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
    amxdir = os.path.join(sys.argv[1], 'amxmodx')

    patch(os.path.join(amxdir, 'amxxlog.cpp'),
          '''\tif (m_LogType == 2)
\t{
\t\t// create new logfile
\t\tCreateNewFile();
\t} else if (m_LogType == 1) {
\t\tLog("-------- Mapchange to %s --------", STRING(gpGlobals->mapname));''',
          '''\tif (gpGlobals)
\t{
\t\tconst char *raw = STRING(gpGlobals->mapname);
\t\tchar dbgtext[80];
\t\tint i = 0;

\t\tfor (; i < 63 && raw[i]; i++)
\t\t\tdbgtext[i] = (raw[i] >= 32 && raw[i] < 127) ? raw[i] : '?';
\t\tdbgtext[i] = 0;
\t\tprint_srvconsole("[AMXX-DBG] MapChange: gpGlobals=%p pStringBase=%p mapname=%d (0x%x) ptr=%p text '%s'\\n",
\t\t\t(const void *)gpGlobals, (const void *)gpGlobals->pStringBase, (int)gpGlobals->mapname,
\t\t\t(unsigned int)gpGlobals->mapname, (const void *)raw, dbgtext);
\t}
\tif (m_LogType == 2)
\t{
\t\t// create new logfile
\t\tCreateNewFile();
\t} else if (m_LogType == 1) {
\t\tLog("-------- Mapchange to %s --------", STRING(gpGlobals->mapname));''',
          'amxxlog.cpp: log mapname string pool data on MapChange')

    meta = os.path.join(amxdir, 'meta_api.cpp')
    patch(meta,
          '''BOOL C_ClientConnect(edict_t *pEntity, const char *pszName, const char *pszAddress, char szRejectReason[128])
{
\tCPlayer* pPlayer = GET_PLAYER_POINTER(pEntity);

\tif(executeForwards(FF_ClientConnectEx,''',
          '''BOOL C_ClientConnect(edict_t *pEntity, const char *pszName, const char *pszAddress, char szRejectReason[128])
{
\tCPlayer* pPlayer = GET_PLAYER_POINTER(pEntity);

\tprint_srvconsole("[AMXX-DBG] ClientConnect: entity=%d name '%s' bot=%d\\n",
\t\tpEntity ? ENTINDEX(pEntity) : -1, pszName ? pszName : "(null)", (int)pPlayer->IsBot());

\tif(executeForwards(FF_ClientConnectEx,''',
          'meta_api.cpp: log ClientConnect')

    patch(meta,
          '''\tCPlayer *pPlayer = GET_PLAYER_POINTER(pEntity);
\tif (!pPlayer->IsBot())
\t{
\t\tpPlayer->PutInServer();
\t\t++g_players_num;
\t\texecuteForwards(FF_ClientPutInServer, static_cast<cell>(pPlayer->index));
\t}''',
          '''\tCPlayer *pPlayer = GET_PLAYER_POINTER(pEntity);
\tprint_srvconsole("[AMXX-DBG] ClientPutInServer: entity=%d bot=%d\\n",
\t\tpEntity ? ENTINDEX(pEntity) : -1, (int)pPlayer->IsBot());
\tif (!pPlayer->IsBot())
\t{
\t\tpPlayer->PutInServer();
\t\t++g_players_num;
\t\texecuteForwards(FF_ClientPutInServer, static_cast<cell>(pPlayer->index));
\t\tprint_srvconsole("[AMXX-DBG] ClientPutInServer: done entity=%d\\n", pEntity ? ENTINDEX(pEntity) : -1);
\t}''',
          'meta_api.cpp: log ClientPutInServer')

    patch(meta,
          '''\t} else if (pPlayer->IsBot()) {
\t\tpPlayer->Connect(name, "127.0.0.1"/*CVAR_GET_STRING("net_address")*/);

\t\texecuteForwards(FF_ClientConnect, static_cast<cell>(pPlayer->index));''',
          '''\t} else if (pPlayer->IsBot()) {
\t\tprint_srvconsole("[AMXX-DBG] UserInfoChanged: bot connect entity=%d name '%s'\\n",
\t\t\tpEntity ? ENTINDEX(pEntity) : -1, name ? name : "(null)");
\t\tpPlayer->Connect(name, "127.0.0.1"/*CVAR_GET_STRING("net_address")*/);

\t\texecuteForwards(FF_ClientConnect, static_cast<cell>(pPlayer->index));''',
          'meta_api.cpp: log bot join in UserInfoChanged')

    print('AMX Mod X 1.10 join/string patches applied.')


if __name__ == '__main__':
    main()
