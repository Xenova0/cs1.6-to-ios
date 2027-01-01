#!/usr/bin/env python3
"""
Applies the 64-bit host / 32-bit AMX cell patches to AMX Mod X 1.10 sources.

AMX Mod X 1.10 stores Pawn cells as 32-bit integers (PAWN_CELL_SIZE=32 in
AMBuildScript). On a 64-bit target (iOS arm64, or the arm64/x86_64 CI host)
a native function pointer or a code address does not fit in a cell. The
patches below mirror the Android reference port (amirwolf5122/cs16-amxx-android):

  * amx.h: AMX_CELL_TOO_SMALL is set when a pointer is wider than a cell
  * amx.cpp: jump/call targets stay relative offsets, the ANSI (switch)
    interpreter is used instead of the GNU "labels as values" threaded one,
    and native function pointers are kept in a pointer side table (the
    natives table cell holds a 1-based id)
  * optimizer.cpp, amxmodx::CPlugin / amxcore: no native/JIT optimisations
    when cells are too small

The script is idempotent: every replacement matches at most once and is
skipped when already applied. It exits non-zero when a match is missing so a
changed upstream file is noticed at build time.

usage: amxx_ios_patches.py <amxmodx source dir>
"""
import os
import sys


def patch(path, old, new, what, required=True):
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
        if required:
            sys.exit(f'[fail] {what}: expected 1 match in {path}, found {count}')
        print(f'[warn] {what}: not found in {path} (optional)')
        return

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
    amxdir = os.path.join(src, 'amxmodx')

    # ---- amx.h: detect that a pointer is wider than a cell -----------------
    patch(os.path.join(amxdir, 'amx.h'),
          '''#define UNPACKEDMAX   ((1L << (sizeof(cell)-1)*8) - 1)
#define UNLIMITED     (~1u >> 1)''',
          '''/* AMX_CELL_TOO_SMALL: a code address (void *) does not fit in a single cell.
 * This is the case for 64-bit builds that still use 32-bit cells (AMX Mod X
 * plugin format). The VM must then:
 *   - keep all jump/call targets as offsets relative to the code base
 *     ("relative" mode, like the 16-bit cell build) instead of relocating
 *     them into absolute pointers (RELOC_ABS/JUMPABS),
 *   - use the ANSI switch-based interpreter instead of the GNU C
 *     "labels as values" indirect-threaded interpreter (which stores
 *     label addresses inside the 4-byte code cells),
 *   - store native function pointers outside the 4-byte natives table
 *     cells (side table) in amx_Register()/amx_Callback().
 */
#if !defined AMX_CELL_TOO_SMALL
#  if defined(__SIZEOF_POINTER__)
#    if __SIZEOF_POINTER__ > (PAWN_CELL_SIZE / 8)
#      define AMX_CELL_TOO_SMALL 1
#    endif
#  elif defined(__LP64__) || defined(_WIN64) || defined(__aarch64__) || defined(__arm64__)
#    if (PAWN_CELL_SIZE / 8) < 8
#      define AMX_CELL_TOO_SMALL 1
#    endif
#  endif
#endif

#define UNPACKEDMAX   ((1L << (sizeof(cell)-1)*8) - 1)
#define UNLIMITED     (~1u >> 1)''',
          'amx.h: AMX_CELL_TOO_SMALL')

    amx_cpp = os.path.join(amxdir, 'amx.cpp')

    # ---- amx.cpp: pointer side table + NULL native guard -------------------
    patch(amx_cpp,
          '''#if defined AMX_INIT
int AMXAPI amx_Callback(AMX *amx, cell index, cell *result, cell *params)''',
          '''#if defined AMX_INIT

#if defined AMX_CELL_TOO_SMALL
/* A native function pointer does not fit in the 4-byte "address" cell of the
 * natives table (64-bit build with 32-bit cells). Store the real pointers in
 * a side table and keep only a 1-based id inside the cell. The table is
 * global, append-only and bounded by the number of natives registered for
 * all plugins, so no cleanup is needed. */
static AMX_NATIVE *amx_nativeptr_table = NULL;
static unsigned int amx_nativeptr_count = 0;
static unsigned int amx_nativeptr_cap = 0;

static unsigned int amx_NativePtrStore(AMX_NATIVE f)
{
  if (amx_nativeptr_count >= amx_nativeptr_cap) {
    unsigned int newcap = (amx_nativeptr_cap != 0) ? amx_nativeptr_cap * 2 : 1024;
    AMX_NATIVE *newtable = (AMX_NATIVE *)realloc(amx_nativeptr_table,
                                                 newcap * sizeof(AMX_NATIVE));
    if (newtable == NULL)
      return 0; /* out of memory */
    amx_nativeptr_table = newtable;
    amx_nativeptr_cap = newcap;
  } /* if */
  amx_nativeptr_table[amx_nativeptr_count++] = f;
  return amx_nativeptr_count; /* 1-based id, never 0 */
}

static AMX_NATIVE amx_NativePtrLoad(ucell id)
{
  if (id == 0 || id > amx_nativeptr_count)
    return NULL;
  return amx_nativeptr_table[id - 1];
}
#endif /* AMX_CELL_TOO_SMALL */

int AMXAPI amx_Callback(AMX *amx, cell index, cell *result, cell *params)''',
          'amx.cpp: native pointer side table')

    patch(amx_cpp,
          '''    assert(index>=0 && index<(cell)NUMENTRIES(hdr,natives,libraries));
    func=GETENTRY(hdr,natives,index);
    f=(AMX_NATIVE)func->address;
#if defined AMX_NATIVETABLE''',
          '''    assert(index>=0 && index<(cell)(size_t)NUMENTRIES(hdr,natives,libraries));
    func=GETENTRY(hdr,natives,index);
#if defined AMX_CELL_TOO_SMALL
    f=amx_NativePtrLoad(func->address);
#else
    f=(AMX_NATIVE)func->address;
#endif
#if defined AMX_NATIVETABLE''',
          'amx.cpp: side table lookup in amx_Callback')

    patch(amx_cpp,
          '''   *   params[1] == first argument
   *   etc.
   */

  amx->error=AMX_ERR_NONE;''',
          '''   *   params[1] == first argument
   *   etc.
   */

  amx->error=AMX_ERR_NONE;''',
          'amx.cpp: callback anchor', required=False)

    patch(amx_cpp,
          '''  *result = f(amx,params);
''',
          '''  /* never call a NULL native (unregistered native on this plugin).
   * Return a proper error so amx_Exec aborts the script gracefully. */
  if (f == NULL)
  {
    amx->usertags[UT_NATIVE] = (void *)index;
    return AMX_ERR_NOTFOUND;
  }

  *result = f(amx,params);
''',
          'amx.cpp: NULL native guard')

    patch(amx_cpp,
          '''#if PAWN_CELL_SIZE==16
  #define JUMPABS(base,ip)      ((cell *)((base) + *(ip)))
  #define RELOC_ABS(base, off)
  #define RELOC_VALUE(base, v)
#else
  #define JUMPABS(base, ip)     ((cell *)*(ip))
  #define RELOC_ABS(base, off)  (*(ucell *)((base)+(int)(off)) += (ucell)(base))
  #define RELOC_VALUE(base, v)  ((v)+((ucell)(base)))
#endif''',
          '''#if PAWN_CELL_SIZE==16 || defined(AMX_CELL_TOO_SMALL)
  /* 16-bit cells and 64-bit builds with 32-bit cells: a code address does
   * not fit in a cell, so jump/call targets must stay as offsets relative
   * to the start of the code segment (amx_BrowseRelocate() leaves them
   * untouched in this mode). */
  #define JUMPABS(base,ip)      ((cell *)((base) + *(ip)))
  #define RELOC_ABS(base, off)
  #define RELOC_VALUE(base, v)
#else
  #define JUMPABS(base, ip)     ((cell *)*(ip))
  #define RELOC_ABS(base, off)  (*(ucell *)((base)+(int)(off)) += (ucell)(uintptr_t)(base))
  #define RELOC_VALUE(base, v)  ((v)+((ucell)(uintptr_t)(base)))
#endif''',
          'amx.cpp: relative jump targets for small cells')

    patch(amx_cpp,
          '''  #if defined __GNUC__ || defined ASM32 || defined JIT
    cell *opcode_list;
  #endif''',
          '''  #if (defined __GNUC__ || defined ASM32 || defined JIT) && !defined(AMX_CELL_TOO_SMALL)
    cell *opcode_list;
  #endif''',
          'amx.cpp: no opcode list under AMX_CELL_TOO_SMALL')

    patch(amx_cpp,
          '''  amx->sysreq_d=0;      /* preset */
  #if (defined __GNUC__ || defined ASM32 || defined JIT) 
    amx_Exec(amx, (cell*)(void*)&opcode_list, 0);''',
          '''  amx->sysreq_d=0;      /* preset */
  #if (defined __GNUC__ || defined ASM32 || defined JIT) && !defined(AMX_CELL_TOO_SMALL)
    amx_Exec(amx, (cell*)(void*)&opcode_list, 0);''',
          'amx.cpp: no direct system request scan under AMX_CELL_TOO_SMALL')

    patch(amx_cpp,
          '#if defined __GNUC__ || defined ASM32 || defined JIT\n\t\t\t\thook(amx, opcode_list, &cip);',
          '#if (defined __GNUC__ || defined ASM32 || defined JIT) && !defined(AMX_CELL_TOO_SMALL)\n\t\t\t\thook(amx, opcode_list, &cip);',
          'amx.cpp: hook call without opcode list')

    patch(amx_cpp,
          '''    #if defined __GNUC__ || defined ASM32 || defined JIT
      /* relocate opcode (only works if the size of an opcode is at least
       * as big as the size of a pointer (jump address); so basically we
       * rely on the opcode and a pointer being 32-bit
       */
      *(cell *)(code+(int)cip) = opcode_list[op];''',
          '''    #if (defined __GNUC__ || defined ASM32 || defined JIT) && !defined(AMX_CELL_TOO_SMALL)
      /* relocate opcode (only works if the size of an opcode is at least
       * as big as the size of a pointer (jump address); so basically we
       * rely on the opcode and a pointer being 32-bit
       */
      *(cell *)(code+(int)cip) = opcode_list[op];''',
          'amx.cpp: no opcode pointer relocation under AMX_CELL_TOO_SMALL')

    # GNU "labels as values" interpreter: switch to the ANSI interpreter
    patch(amx_cpp,
          '''#if defined __GNUC__ && !(defined ASM32 || defined JIT)
    /* GNU C version uses the "labels as values" extension to create
     * fast "indirect threaded" interpreter.
     */''',
          '''#if defined __GNUC__ && !(defined ASM32 || defined JIT) && !defined(AMX_CELL_TOO_SMALL)
    /* GNU C version uses the "labels as values" extension to create
     * fast "indirect threaded" interpreter.
     */''',
          'amx.cpp: ANSI interpreter under AMX_CELL_TOO_SMALL')

    patch(amx_cpp,
          '''  if (funcptr!=NULL)
      {
        func->address=(ucell)funcptr;
        count++;
      }''',
          '''  if (funcptr!=NULL)
      {
#if defined AMX_CELL_TOO_SMALL
        {
          unsigned int id = amx_NativePtrStore(funcptr);
          if (id != 0)
            func->address=(ucell)id;
        }
#else
        func->address=(ucell)(size_t)funcptr;
#endif
        count++;
      }''',
          'amx.cpp: side table in amx_Reregister')

    patch(amx_cpp,
          '''      funcptr=(list!=NULL) ? findfunction(GETENTRYNAME(hdr,func),list,number) : NULL;
      if (funcptr!=NULL)
      {
        func->address=(ucell)funcptr;
      } else {''',
          '''      funcptr=(list!=NULL) ? findfunction(GETENTRYNAME(hdr,func),list,number) : NULL;
      if (funcptr!=NULL)
      {
#if defined AMX_CELL_TOO_SMALL
        /* store a 1-based id into the side table; the real 64-bit pointer
         * does not fit in the 4-byte address cell */
        {
          unsigned int id = amx_NativePtrStore(funcptr);
          if (id == 0) {
            err=AMX_ERR_MEMORY;
          } else {
            func->address=(ucell)id;
          } /* if */
        }
#else
        func->address=(ucell)(size_t)funcptr;
#endif
      } else {''',
          'amx.cpp: side table in amx_Register')

    # amx_InitNative / amx_Reregister size_t-safe assignments
    patch(amx_cpp,
          '''  for (i=0; i<numnatives; i++) {
    if (func->address==0) {
      /* this function is not yet located */
      func->address=(ucell)f;
    } /* if */''',
          '''  for (i=0; i<numnatives; i++) {
    if (func->address==0) {
      /* this function is not yet located */
#if defined AMX_CELL_TOO_SMALL
      {
        unsigned int id = amx_NativePtrStore(f);
        if (id != 0)
          func->address=(ucell)id;
      }
#else
      func->address=(ucell)(size_t)f;
#endif
    } /* if */''',
          'amx.cpp: side table in amx_InitNative')

    # remaining (cell)NUMENTRIES casts on 64-bit hosts: no-op for 32-bit cells,
    # but keeps the compiler quiet about pointer-to-cell conversions
    patch(amx_cpp,
          '''    if (index>=(cell)NUMENTRIES(hdr,tags,nametable))
      return AMX_ERR_INDEX;''',
          '''    if (index>=(cell)(size_t)NUMENTRIES(hdr,tags,nametable))
      return AMX_ERR_INDEX;''',
          'amx.cpp: size_t cast in tags check', required=False)

    # ---- natives.cpp: dynamic natives (register_native). Upstream builds a
    # small x86/AMD64 trampoline at runtime in an RWX page. iOS forbids
    # executable memory for apps without a JIT entitlement. No-JIT solution:
    # a fixed table of prebuilt stubs compiled into the core library
    # (dynastubs.cpp, generated below). Each stub calls
    # amxx_DynaCallback(id, amx, params) with its own constant id, so
    # register_native() keeps working without runtime code generation.
    nat = os.path.join(amxdir, 'natives.cpp')
    patch(nat,
          """bool g_Initialized = false;

/* Stack stuff */""",
          """bool g_Initialized = false;

#if defined(AMX_CELL_TOO_SMALL)
/* No JIT: register_native() uses a fixed table of prebuilt stubs compiled
 * into the core library (amxmodx/dynastubs.cpp). */
#define AMXX_DYNA_MAX 128
extern "C" void *amxx_DynaStub(int id);
#endif

/* Stack stuff */""",
          'natives.cpp: prebuilt dynamic native stub table')

    patch(nat,
          """\tregnative *pNative = new regnative;
\tpNative->amx = amx;
\tpNative->func = idx;
\t
\t//we'll apply a safety buffer too
\t//make our function
\tint size = amxx_DynaCodesize();
#if defined(_WIN32)
\tDWORD temp;
\tpNative->pfn = new char[size + 10];
\tVirtualProtect(pNative->pfn, size+10, PAGE_EXECUTE_READWRITE, &temp);
#elif defined(__GNUC__)
# if defined(__APPLE__)
\tpNative->pfn = (char *)valloc(size+10);
\tmprotect((void *)pNative->pfn, size + 10, PROT_READ | PROT_WRITE | PROT_EXEC);
# else
\tpNative->pfn = (char *)mmap(nullptr, size + 10, PROT_READ | PROT_WRITE | PROT_EXEC, MAP_PRIVATE | MAP_ANONYMOUS, -1, 0);
# endif
#endif

\tint id = (int)g_RegNatives.length();
\t
\tamxx_DynaMake(pNative->pfn, id);
""",
          """\tregnative *pNative = new regnative;
\tpNative->amx = amx;
\tpNative->func = idx;

\tint id = (int)g_RegNatives.length();

#if defined(AMX_CELL_TOO_SMALL)
\t/* No JIT on iOS: pfn is a prebuilt stub from amxmodx/dynastubs.cpp that
\t * calls amxx_DynaCallback(id, amx, params). */
\tpNative->pfn = (char *)amxx_DynaStub(id);
\tif (pNative->pfn == 0)
\t{
\t\tdelete pNative;
\t\tLogError(amx, AMX_ERR_NATIVE, "register_native: no free dynamic native stub (limit is %d)", AMXX_DYNA_MAX);
\t\treturn 0;
\t}
#else
\t//we'll apply a safety buffer too
\t//make our function
\tint size = amxx_DynaCodesize();
#if defined(_WIN32)
\tDWORD temp;
\tpNative->pfn = new char[size + 10];
\tVirtualProtect(pNative->pfn, size+10, PAGE_EXECUTE_READWRITE, &temp);
#elif defined(__GNUC__)
# if defined(__APPLE__)
\tpNative->pfn = (char *)valloc(size+10);
\tmprotect((void *)pNative->pfn, size + 10, PROT_READ | PROT_WRITE | PROT_EXEC);
# else
\tpNative->pfn = (char *)mmap(nullptr, size + 10, PROT_READ | PROT_WRITE | PROT_EXEC, MAP_PRIVATE | MAP_ANONYMOUS, -1, 0);
# endif
#endif
\tamxx_DynaMake(pNative->pfn, id);
#endif
""",
          'natives.cpp: register_native uses prebuilt stubs')

    patch(nat,
          """\tfor (size_t i=0; i<g_RegNatives.length(); i++)
\t{
#ifdef __linux__
\t\tmunmap(g_RegNatives[i]->pfn, amxx_DynaCodesize() + 10);
#else
\t\tdelete [] g_RegNatives[i]->pfn;
#endif
\t\tdelete g_RegNatives[i];
\t}
""",
          """\tfor (size_t i=0; i<g_RegNatives.length(); i++)
\t{
#if defined(AMX_CELL_TOO_SMALL)
\t\t/* pfn is a static prebuilt stub (amxmodx/dynastubs.cpp); do not free it */
#elif defined(__linux__)
\t\tmunmap(g_RegNatives[i]->pfn, amxx_DynaCodesize() + 10);
#else
\t\tdelete [] g_RegNatives[i]->pfn;
#endif
\t\tdelete g_RegNatives[i];
\t}
""",
          'natives.cpp: keep prebuilt stubs in ClearPluginLibraries')

    # dynastubs.cpp: generated file with N prebuilt stubs and the amxx_Dyna*
    # helper stubs (only the runtime code path uses those).
    n_stubs = 128
    lines = [
        '// Generated by scripts/amxx_ios_patches.py. Do not edit.',
        '//',
        '// Prebuilt stubs for register_native (dynamic natives) on builds with no',
        '// JIT: iOS forbids executable memory at runtime. Each stub calls',
        '// amxx_DynaCallback(id, amx, params) with its own constant id.',
        '#include "amxmodx.h"',
        '',
        'int amxx_DynaCallback(int idx, AMX *amx, cell *params);',
        '',
        f'#define AMXX_DYNA_MAX {n_stubs}',
        '',
        '#define AMXX_DYNA_STUB(n) \\',
        '\tstatic cell AMX_NATIVE_CALL amxx_DynaStubFn_##n(AMX *amx, cell *params) \\',
        '\t{ \\',
        '\t\treturn (cell)amxx_DynaCallback(n, amx, params); \\',
        '\t}',
    ]
    lines += [f'AMXX_DYNA_STUB({i})' for i in range(n_stubs)]
    lines += [
        '',
        'typedef cell (AMX_NATIVE_CALL *amxx_DynaStubFn)(AMX *amx, cell *params);',
        '',
        'static amxx_DynaStubFn const g_DynaStubs[AMXX_DYNA_MAX] = {',
    ]
    lines += [f'\tamxx_DynaStubFn_{i},' for i in range(n_stubs)]
    lines += [
        '};',
        '',
        'extern "C" void *amxx_DynaStub(int id)',
        '{',
        '\tif (id < 0 || id >= AMXX_DYNA_MAX)',
        '\t\treturn 0;',
        '\treturn (void *)g_DynaStubs[id];',
        '}',
        '',
        '/* Runtime code generation helpers: not used on this build. */',
        'extern "C" void amxx_DynaInit(void *) {}',
        'extern "C" int amxx_DynaCodesize(void) { return 0; }',
        'extern "C" void amxx_DynaMake(char *, int) {}',
        'extern "C" int amxx_CpuSupport(void) { return 0; }',
        '',
    ]
    stub_file = os.path.join(amxdir, 'dynastubs.cpp')
    stub_text = '\n'.join(lines)
    old_text = None
    if os.path.exists(stub_file):
        with open(stub_file, 'r', encoding='utf-8') as f:
            old_text = f.read()
    if old_text == stub_text:
        print('[skip] dynastubs.cpp: already written')
    else:
        with open(stub_file, 'w', encoding='utf-8') as f:
            f.write(stub_text)
        print('[ok]   dynastubs.cpp: prebuilt register_native stubs')

    # ---- optimizer.cpp: no JIT/native float op rewrite when cells are small
    opt = os.path.join(amxdir, 'optimizer.cpp')
    if os.path.exists(opt):
        patch(opt,
              '''#if defined __GNUC__ || defined ASM32 || defined JIT
\t\t*(cell *)codeptr = oplist[new_opcodes[0]];''',
              '''#if (defined __GNUC__ || defined ASM32 || defined JIT) && !defined(AMX_CELL_TOO_SMALL)
\t\t*(cell *)codeptr = oplist[new_opcodes[0]];''',
              'optimizer.cpp: keep float native calls under AMX_CELL_TOO_SMALL',
              required=False)

    # ---- modules: load module libraries from the signed app bundle ---------
    # iOS: module libraries cannot be loaded from Documents (not code-signed),
    # so they stay in the bundle. AMXX builds the module path as
    # "cstrike/addons/amxmodx/modules/<name>_amxx.dylib" relative to Documents,
    # where the file does not exist. Drop the leading "<mod>/" part and try
    # <MM_ADDONS_ROOT>/<rest> (MM_ADDONS_ROOT = <bundle>/cstrike).
    cmod = os.path.join(amxdir, 'CModule.cpp')
    patch(cmod,
          '''bool CModule::queryModule()
{
\tif (m_Status != MODULE_NONE)\t\t\t\t// don't check if already queried
\t\treturn false;

\tm_Handle = DLLOAD(m_Filename.chars());\t\t// load file''',
          '''bool CModule::queryModule()
{
\tif (m_Status != MODULE_NONE)\t\t\t\t// don't check if already queried
\t\treturn false;

\tconst char *openpath = m_Filename.chars();
#if defined(__APPLE__)
\t// iOS: module libraries live in the signed app bundle (MM_ADDONS_ROOT is
\t// <bundle>/cstrike), not in the writable game directory (Documents).
\t// "cstrike/addons/amxmodx/modules/x_amxx.dylib" -> "<root>/addons/amxmodx/modules/x_amxx.dylib".
\tif (const char *addons_root = getenv("MM_ADDONS_ROOT"))
\t{
\t\tconst char *slash = strchr(openpath, '/');
\t\tstatic char bundlepath[PLATFORM_MAX_PATH];

\t\tif (*addons_root && slash)
\t\t{
\t\t\tke::SafeSprintf(bundlepath, sizeof(bundlepath), "%s/%s", addons_root, slash + 1);
\t\t\tif (FILE *fp = fopen(bundlepath, "rb"))
\t\t\t{
\t\t\t\tfclose(fp);
\t\t\t\topenpath = bundlepath;
\t\t\t}
\t\t}
\t}
#endif
\tm_Handle = DLLOAD(openpath);\t\t// load file''',
          'CModule.cpp: load modules from the app bundle on iOS')

    # ---- modules: register with metamod using the bundle path ------------
    # On iOS queryModule() dlopens the module from the signed app bundle
    # (<MM_ADDONS_ROOT>/addons/amxmodx/modules/x_amxx.dylib), but LoadModule()
    # passes the Documents-relative path (cstrike/addons/amxmodx/modules/...) to
    # attachMetamod(). Metamod could not open that path, and its failure also
    # wrote NULL into m_Handle (mutil_LoadMetaPlugin sets *plugin_handle=NULL),
    # so attachModule() returned early and every USE_METAMOD module stayed
    # "pending". Remember the real opened path, use it for metamod, and never
    # let metamod touch m_Handle.
    patch(os.path.join(amxdir, 'CModule.h'),
          '''\tke::AString m_Filename;         // Filename''',
          '''\tke::AString m_Filename;         // Filename
\tke::AString m_OpenPath;         // iOS: real path the library was opened from (app bundle)''',
          'CModule.h: m_OpenPath member')

    patch(cmod,
          '''\tif (clearFilename)
\t{
\t\tm_Filename = "unknown";
\t}''',
          '''\tif (clearFilename)
\t{
\t\tm_Filename = "unknown";
\t}

\tm_OpenPath = "";''',
          'CModule.cpp: clear m_OpenPath')

    patch(cmod,
          '''\tm_Handle = DLLOAD(openpath);\t\t// load file
\tif (!m_Handle)''',
          '''\tm_Handle = DLLOAD(openpath);\t\t// load file
\tif (m_Handle)
\t\tm_OpenPath = openpath;\t// the path that worked (app bundle on iOS), reused by attachMetamod()
\tif (!m_Handle)''',
          'CModule.cpp: remember opened path')

    patch(cmod,
          '''bool CModule::attachMetamod(const char *mmfile, PLUG_LOADTIME now)
{
\tvoid **handle;
\tvoid *dummy = NULL;

\tif (!m_Handle)
\t\thandle = &dummy;
\telse
\t\thandle = (void **)&m_Handle;

\tint res = LoadMetamodPlugin(mmfile, handle, now);

\tif (!res)
\t{
\t\tm_Metamod = false;
\t}

\treturn true;
}''',
          '''bool CModule::attachMetamod(const char *mmfile, PLUG_LOADTIME now)
{
\tvoid *dummy = NULL;

\t// Never hand &m_Handle to Metamod: on failure Metamod writes NULL through
\t// the handle pointer, which cleared m_Handle and made the following
\t// attachModule() bail out although queryModule() had loaded the module.
\t// Use the path queryModule() actually opened (the app bundle copy on iOS)
\t// instead of the Documents-relative path built by LoadModule().
\tconst char *loadpath = m_OpenPath.length() ? m_OpenPath.chars() : mmfile;

\tprint_srvconsole("[AMXX-DBG] module %s: metamod attach path '%s' (m_Handle=%p)\\n",
\t\tm_Filename.chars(), loadpath, m_Handle);

\tint res = LoadMetamodPlugin(loadpath, &dummy, now);

\tprint_srvconsole("[AMXX-DBG] module %s: metamod attach res=%d handle=%p m_Handle=%p\\n",
\t\tm_Filename.chars(), res, dummy, m_Handle);

\tif (!res)
\t{
\t\tAMXXLOG_Log("[AMXX] Module \\"%s\\" could not be registered with metamod (path \\"%s\\"); its engine hooks stay inactive",
\t\t\tm_Filename.chars(), loadpath);
\t\tm_Metamod = false;
\t}

\treturn true;
}''',
          'CModule.cpp: metamod attach uses opened path and keeps m_Handle')

    patch(cmod,
          '''bool CModule::attachModule()
{
\t// old & new
\tif (m_Status != MODULE_QUERY || !m_Handle)
\t\treturn false;''',
          '''bool CModule::attachModule()
{
\t// old & new
\tif (m_Status != MODULE_QUERY || !m_Handle)
\t{
\t\tprint_srvconsole("[AMXX-DBG] module %s: attachModule skipped (status=%d handle=%p)\\n",
\t\t\tm_Filename.chars(), (int)m_Status, m_Handle);
\t\treturn false;
\t}''',
          'CModule.cpp: log skipped attachModule')

    mods = os.path.join(amxdir, 'modules.cpp')
    patch(mods,
          '''\tchar pathString[PLATFORM_MAX_PATH];
\tchar path[PLATFORM_MAX_PATH];

\tbuild_pathname_r(''',
          '''\tchar pathString[PLATFORM_MAX_PATH];
\tchar path[PLATFORM_MAX_PATH];

\tprint_srvconsole("[AMXX-DBG] LoadModule: %s\\n", shortname);

\tbuild_pathname_r(''',
          'modules.cpp: log LoadModule start')

    patch(mods,
          '''\tmodule->queryModule();

\tbool error = true;''',
          '''\tmodule->queryModule();

\tprint_srvconsole("[AMXX-DBG] module %s: query status=%d\\n", path, (int)module->getStatusValue());

\tbool error = true;''',
          'modules.cpp: log module query result')

    patch(mods,
          '''\t\tConvertModuleName(mmpathname, path);
\t\tmodule->attachMetamod(path, now);
\t}

\tbool retVal = module->attachModule();''',
          '''\t\tConvertModuleName(mmpathname, path);
\t\tprint_srvconsole("[AMXX-DBG] module %s: is metamod, mm path '%s'\\n", path, mmpathname);
\t\tmodule->attachMetamod(path, now);
\t}

\tprint_srvconsole("[AMXX-DBG] module %s: attachModule\\n", path);
\tbool retVal = module->attachModule();
\tprint_srvconsole("[AMXX-DBG] module %s: attachModule ret=%d status=%d\\n", path, retVal ? 1 : 0, (int)module->getStatusValue());''',
          'modules.cpp: log metamod attach and attachModule result')

    print('AMX Mod X 1.10 iOS patches applied.')


if __name__ == '__main__':
    main()
