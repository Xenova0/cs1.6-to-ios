#!/usr/bin/env bash
#
# Builds the Metamod + AMX Mod X 1.10 chain for iOS (arm64) or for the host.
# Must run on macOS with Xcode for the iOS parts (same as scripts/build.sh).
#
#   scripts/build_amxx.sh ios  <amxmodx dir> <metamod-fwgs dir> <out dir>
#   scripts/build_amxx.sh host <amxmodx dir> <metamod-fwgs dir> <out dir>
#
# Outputs (ios):
#   <out>/dylibs/libmetamod_ios_arm64.dylib
#   <out>/dylibs/libmm_amxmodx_ios_arm64.dylib
#   <out>/dylibs/<name>_amxx.dylib              optional modules (fun, engine,
#       fakemeta, cstrike, csx, nvault, sockets, regex, geoip, json, sqlite)
#   <out>/host-amxxpc/amxxpc (+ amxxpc32.dylib on macOS, amxxpc32.so on Linux)
#                                              SMA -> AMXX compiler (host build tool)
#
# hamsandwich is not built: its hook path in 1.10 (Trampolines.h) writes x86
# machine code and cannot run on arm64. The optional modules need the patches
# from scripts/amxx_modules_patch.py (pointer handle table, no x86 detours on
# arm64). See PATCHES.md.
#
# Cell size: 32-bit cells (PAWN_CELL_SIZE=32) with the pointer side table in
# amx.cpp (styles: AMX_CELL_TOO_SMALL). Existing .amxx plugins are 32-bit
# cells, so no plugin ecosystem change is needed. See PATCHES.md.
#
set -euo pipefail

MODE="${1:-ios}"
AMXX_SRC="$(cd "${2:?amxmodx dir}" && pwd)"
MM_SRC="$(cd "${3:?metamod-fwgs dir}" && pwd)"
OUT="${4:-$(cd "$(dirname "$0")/.." && pwd)/out/amxx}"
REPO="$(cd "$(dirname "$0")/.." && pwd)"
JOBS="$(sysctl -n hw.ncpu 2>/dev/null || nproc 2>/dev/null || echo 4)"
MIN_IOS="${MIN_IOS:-14.0}"

mkdir -p "$OUT/dylibs"

log() { printf '\n==> %s\n' "$*"; }

log "Applying iOS patches to AMX Mod X 1.10 and Metamod"
python3 "$REPO/scripts/amxx_ios_patches.py" "$AMXX_SRC"
python3 "$REPO/scripts/amxx_join_patches.py" "$AMXX_SRC"
python3 "$REPO/scripts/metamod_ios_patches.py" "$MM_SRC"
# The iOS SDK's MacTypes.h declares a function named Debugger(), which hides
# AMXX's class Debugger in every file. Rename the AMXX class.
perl -pi -e 's/\bDebugger\b/AMXXDebugger/g' "$AMXX_SRC"/amxmodx/*.h "$AMXX_SRC"/amxmodx/*.cpp
# 64-bit host / 32-bit cells: add the pointer handle table and rewrite the
# pointer <-> cell casts in the core (handles, byref arguments)
python3 "$REPO/scripts/amxx_ptr_handles.py" "$AMXX_SRC"
python3 "$REPO/scripts/amxx_ios_memutils.py" "$AMXX_SRC"
# Optional modules: pointer handles for cells, no x86 detours on arm64
python3 "$REPO/scripts/amxx_modules_patch.py" "$AMXX_SRC"

if [ "$MODE" = ios ]; then
	SDK="${SDK:-iphoneos}"
	SDKROOT="$(xcrun --sdk "$SDK" --show-sdk-path)"
	TARGET="arm64-apple-ios$MIN_IOS"
	CFLAGS_ARCH="-target $TARGET -isysroot $SDKROOT"
	LIBNAME="ios_arm64"
elif [ "$MODE" = host ]; then
	TARGET=""
	CFLAGS_ARCH=""
	LIBNAME="$(uname -s | tr '[:upper:]' '[:lower:]')_$(uname -m)"
else
	echo "usage: $0 ios|host <amxmodx dir> <metamod-fwgs dir> <out dir>" >&2
	exit 1
fi

# ---------------------------------------------------------------- Metamod
log "Building Metamod ($MODE)"
MM_BUILD="$OUT/met-build-$MODE"
rm -rf "$MM_BUILD"
if [ "$MODE" = ios ]; then
	cmake -S "$MM_SRC" -B "$MM_BUILD" -G "Unix Makefiles" \
		-DCMAKE_SYSTEM_NAME=iOS \
		-DCMAKE_OSX_SYSROOT="$SDK" \
		-DCMAKE_OSX_ARCHITECTURES=arm64 \
		-DCMAKE_OSX_DEPLOYMENT_TARGET="$MIN_IOS" \
		-DCMAKE_BUILD_TYPE=Release \
		-DCMAKE_C_FLAGS="-g" -DCMAKE_CXX_FLAGS="-g" \
		-DUSE_STATIC_RUNTIME=OFF
else
	cmake -S "$MM_SRC" -B "$MM_BUILD" -G "Unix Makefiles" \
		-DCMAKE_BUILD_TYPE=Release \
		-DCMAKE_C_FLAGS="-g" -DCMAKE_CXX_FLAGS="-g" \
		-DUSE_STATIC_RUNTIME=OFF
fi
cmake --build "$MM_BUILD" --parallel "$JOBS"

MM_LIB="$(find "$MM_BUILD" -maxdepth 3 \( -name 'metamod*.dylib' -o -name 'metamod*.so' \) -print -quit)"
[ -n "$MM_LIB" ] || { echo "ERROR: metamod library not found in $MM_BUILD" >&2; exit 1; }
cp "$MM_LIB" "$OUT/dylibs/libmetamod_${LIBNAME}.dylib"
echo "  => $OUT/dylibs/libmetamod_${LIBNAME}.dylib"

# ---------------------------------------------------------------- AMX Mod X core
log "Building AMX Mod X 1.10 core ($MODE)"
# Header set: AMX Mod X 1.10 builds against Metamod-P headers and the
# alliedmodders HLSDK, plus the engine filesystem interface (same as upstream
# .github/workflows). They are expected next to the AMX Mod X tree or via env.
MM_HEADERS="${METAMOD_HEADERS:-$REPO/../metamod-am}"
HLSDK="${HLSDK_DIR:-$REPO/../hlsdk}"
for d in "$MM_HEADERS/metamod" "$HLSDK/dlls" "$HLSDK/public"; do
	[ -d "$d" ] || { echo "ERROR: missing header dir $d (set METAMOD_HEADERS / HLSDK_DIR)" >&2; exit 1; }
done
# HLSDK util.h STRING() must use a signed offset on 64-bit Xash3D (negative
# string pool offsets). The patch script exits non-zero if it cannot apply, so
# a missing/upstream-changed header stops the build here.
python3 "$REPO/scripts/amxx_string_patch.py" "$HLSDK" "$AMXX_SRC"

# -DNDEBUG: the AMXX asserts assume sizeof(cell) == sizeof(void *)
# -g: debug info stays in the dylibs (not stripped); scripts/build.sh copies it
# into dSYMs outside the app for crash symbolication.
COMMON="-O2 -g -DNDEBUG -fPIC -w -Wno-error -DHAVE_STDINT_H -DAMX_NOPROPLIST -DPAWN_CELL_SIZE=32
  -DAMXMODX_BUILD -DLINUX -D_GNU_SOURCE -Dstricmp=strcasecmp -D_stricmp=strcasecmp
  -Dstrnicmp=strncasecmp -D_snprintf=snprintf -D_vsnprintf=vsnprintf $CFLAGS_ARCH
  -I$AMXX_SRC/public -I$AMXX_SRC/public/sdk -I$AMXX_SRC/public/amtl -I$AMXX_SRC/public/amtl/amtl
  -I$AMXX_SRC/public/memtools -I$AMXX_SRC/public/resdk -I$AMXX_SRC/third_party
  -I$AMXX_SRC/third_party/hashing -I$AMXX_SRC/third_party/zlib -I$AMXX_SRC/third_party/utf8rewind
  -I$AMXX_SRC/amxmodx -I$MM_HEADERS/metamod
  -I$HLSDK/dlls -I$HLSDK/public -I$HLSDK/common -I$HLSDK/engine -I$HLSDK/pm_shared -I$HLSDK/game_shared"

# C++ only: passing it to the C compiler (third_party, asm.c) is an error.
CXXONLY="-std=gnu++11 -include amxx_ptr.h"

CORE_BUILD="$OUT/core-$MODE"
rm -rf "$CORE_BUILD"
mkdir -p "$CORE_BUILD/tp" "$CORE_BUILD/core"

# third_party (hashing, utf8rewind, zlib) is linked in statically
TP_O=""
for f in $(find "$AMXX_SRC/third_party/hashing" "$AMXX_SRC/third_party/utf8rewind" -name '*.c' -o -name '*.cpp' | grep -v test) "$AMXX_SRC"/third_party/zlib/*.c; do
	o="$CORE_BUILD/tp/$(echo "$f" | tr '/.' '__').o"
	case "$f" in
		*.c) if [ "${f#*/third_party/zlib/}" != "$f" ]; then
				# this zlib copy calls lseek() without including unistd.h, and its
				# "classic Mac OS" branch (TARGET_OS_MAC) breaks fdopen() on iOS;
				# -Dfdopen=fdopen makes that #ifndef skip the broken macro
				clang $COMMON -include unistd.h -Dfdopen=fdopen -c "$f" -o "$o"
			else
				clang $COMMON -c "$f" -o "$o"
			fi ;;
		*) clang++ $CXXONLY $COMMON -c "$f" -o "$o" ;;
	esac
	TP_O="$TP_O $o"
done

CORE="meta_api CVault vault float file modules CMisc CTask string amxmodx CEvent CCmd CLogEvent
srvcmd strptime amxcore amxtime power amxxlog fakemeta amxxfile CLang emsg CForward CPlugin
CModule CMenu util amx amxdbg natives newmenus debugger optimizer format messages libraries
vector sorting nongpl_matches CFlagManager datastructs trie_natives CDataPack datapacks
stackstructs CTextParsers textparse CvarManager cvars CLibrarySys CGameConfigs gameconfigs
CoreConfig sm_crc32 amxx_ptr dynastubs"
CORE_O=""
for s in $CORE; do
	o="$CORE_BUILD/core/$s.o"
	clang++ $CXXONLY $COMMON -c "$AMXX_SRC/amxmodx/$s.cpp" -o "$o"
	CORE_O="$CORE_O $o"
done
for s in ../public/memtools/MemoryUtils.cpp ../public/memtools/CDetour/detours.cpp ../public/memtools/CDetour/asm/asm.c ../public/resdk/mod_rehlds_api.cpp; do
	o="$CORE_BUILD/core/$(basename "$s").o"
	case "$s" in *.c) clang $COMMON -c "$AMXX_SRC/amxmodx/$s" -o "$o" ;; *) clang++ $CXXONLY $COMMON -c "$AMXX_SRC/amxmodx/$s" -o "$o" ;; esac
	CORE_O="$CORE_O $o"
done

# The core calls back into Metamod and the engine (host symbols), so the dylib
# is linked with undefined symbols allowed, like a Linux shared library.
if [ "$MODE" = ios ]; then
	clang++ $CFLAGS_ARCH -dynamiclib -o "$OUT/dylibs/libmm_amxmodx_${LIBNAME}.dylib" \
		$CORE_O $TP_O -lpthread -Wl,-undefined,dynamic_lookup -Wl,-install_name,@rpath/libmm_amxmodx_${LIBNAME}.dylib
else
	clang++ -dynamiclib -o "$OUT/dylibs/libmm_amxmodx_${LIBNAME}.dylib" $CORE_O $TP_O -lpthread -Wl,-undefined,dynamic_lookup
fi
echo "  => $OUT/dylibs/libmm_amxmodx_${LIBNAME}.dylib"

# ---------------------------------------------------------------- modules
log "Building AMX Mod X modules ($MODE)"
MOD_BUILD="$OUT/modules-$MODE"
rm -rf "$MOD_BUILD"
mkdir -p "$MOD_BUILD"
# Modules are plain shared libraries loaded by the core with dlopen. The
# module-local pointer handle table (amxx_mptr.h/.cpp) is included in every
# module translation unit and gets a per-module symbol prefix.
MOD_CXX="-std=gnu++11 -include amxx_mptr.h"

build_module() {
	local name="$1" srcdir="$2" extra="$3"; shift 3
	local objdir="$MOD_BUILD/$name"
	local objs=""
	local mflags="-I$AMXX_SRC/modules/$srcdir $extra"
	mkdir -p "$objdir"
	for f in "$@"; do
		local src="$AMXX_SRC/$f"
		case "$f" in /*) src="$f" ;; esac
		local o="$objdir/$(echo "$f" | tr '/.' '__').o"
		case "$f" in
			*.c) clang $COMMON $mflags -c "$src" -o "$o" ;;
			*) clang++ $MOD_CXX $COMMON $mflags -DAMXX_MPTR_PREFIX=amxxm_${name} -c "$src" -o "$o" ;;
		esac
		objs="$objs $o"
	done
	clang++ $MOD_CXX $COMMON $mflags -DAMXX_MPTR_PREFIX=amxxm_${name} \
		-c "$AMXX_SRC/amxmodx/amxx_mptr.cpp" -o "$objdir/amxx_mptr.o"
	objs="$objs $objdir/amxx_mptr.o"
	if [ "$MODE" = ios ]; then
		clang++ $CFLAGS_ARCH -dynamiclib -o "$OUT/dylibs/${name}_amxx.dylib" $objs -lpthread \
			-Wl,-undefined,dynamic_lookup -Wl,-install_name,@rpath/${name}_amxx.dylib
	else
		clang++ -dynamiclib -o "$OUT/dylibs/${name}_amxx.dylib" $objs -lpthread -Wl,-undefined,dynamic_lookup
	fi
	echo "  => $OUT/dylibs/${name}_amxx.dylib"
}

build_module fun fun "-DHAVE_STDINT_H" \
	public/sdk/amxxmodule.cpp public/memtools/MemoryUtils.cpp \
	modules/fun/fun.cpp

build_module engine engine "-DHAVE_STDINT_H" \
	public/sdk/amxxmodule.cpp public/memtools/MemoryUtils.cpp \
	public/memtools/CDetour/detours.cpp public/memtools/CDetour/asm/asm.c \
	modules/engine/amxxapi.cpp modules/engine/engine.cpp modules/engine/entity.cpp \
	modules/engine/globals.cpp modules/engine/forwards.cpp

build_module fakemeta fakemeta "-DHAVE_STDINT_H" \
	public/sdk/amxxmodule.cpp public/memtools/MemoryUtils.cpp public/resdk/mod_regamedll_api.cpp \
	modules/fakemeta/dllfunc.cpp modules/fakemeta/engfunc.cpp modules/fakemeta/fakemeta_amxx.cpp \
	modules/fakemeta/pdata.cpp modules/fakemeta/pdata_entities.cpp modules/fakemeta/pdata_gamerules.cpp \
	modules/fakemeta/forward.cpp modules/fakemeta/fm_tr.cpp modules/fakemeta/pev.cpp \
	modules/fakemeta/glb.cpp modules/fakemeta/fm_tr2.cpp modules/fakemeta/misc.cpp

build_module cstrike cstrike/cstrike "-DHAVE_STDINT_H" \
	public/sdk/amxxmodule.cpp public/memtools/MemoryUtils.cpp \
	modules/cstrike/cstrike/CstrikeMain.cpp modules/cstrike/cstrike/CstrikePlayer.cpp \
	modules/cstrike/cstrike/CstrikeNatives.cpp modules/cstrike/cstrike/CstrikeHacks.cpp \
	modules/cstrike/cstrike/CstrikeUtils.cpp modules/cstrike/cstrike/CstrikeUserMessages.cpp \
	modules/cstrike/cstrike/CstrikeItemsInfos.cpp \
	public/memtools/CDetour/detours.cpp public/memtools/CDetour/asm/asm.c \
	public/resdk/mod_rehlds_api.cpp public/resdk/mod_regamedll_api.cpp

build_module csx cstrike/csx "-DHAVE_STDINT_H" \
	public/sdk/amxxmodule.cpp modules/cstrike/csx/CRank.cpp modules/cstrike/csx/CMisc.cpp \
	modules/cstrike/csx/meta_api.cpp modules/cstrike/csx/rank.cpp modules/cstrike/csx/usermsg.cpp

build_module nvault nvault "-DHAVE_STDINT_H" \
	public/sdk/amxxmodule.cpp modules/nvault/amxxapi.cpp modules/nvault/Binary.cpp \
	modules/nvault/Journal.cpp modules/nvault/NVault.cpp

build_module sockets sockets "-DHAVE_STDINT_H" \
	public/sdk/amxxmodule.cpp modules/sockets/sockets.cpp

# regex links the PCRE 8.35 copy that ships with AMX Mod X (tools/pcre).
# pcre_internal.h needs a config.h; the generic one plus UTF/UCP (the same
# options as the PCRE library AMX Mod X ships prebuilt) is enough.
cp "$AMXX_SRC/tools/pcre/pcre_chartables.c.dist" "$MOD_BUILD/pcre_chartables.c"
cp "$AMXX_SRC/tools/pcre/config.h.generic" "$MOD_BUILD/config.h"
printf '\n#define SUPPORT_UTF 1\n#define SUPPORT_UCP 1\n' >> "$MOD_BUILD/config.h"
build_module regex regex "-DHAVE_STDINT_H -DPCRE_STATIC -DHAVE_CONFIG_H -I$MOD_BUILD -I$AMXX_SRC/tools/pcre" \
	public/sdk/amxxmodule.cpp modules/regex/module.cpp modules/regex/CRegEx.cpp \
	modules/regex/utils.cpp "$MOD_BUILD/pcre_chartables.c" \
	tools/pcre/pcre_byte_order.c tools/pcre/pcre_compile.c tools/pcre/pcre_config.c \
	tools/pcre/pcre_dfa_exec.c tools/pcre/pcre_exec.c tools/pcre/pcre_fullinfo.c \
	tools/pcre/pcre_get.c tools/pcre/pcre_globals.c tools/pcre/pcre_jit_compile.c \
	tools/pcre/pcre_maketables.c tools/pcre/pcre_newline.c tools/pcre/pcre_ord2utf8.c \
	tools/pcre/pcre_refcount.c tools/pcre/pcre_string_utils.c tools/pcre/pcre_study.c \
	tools/pcre/pcre_tables.c tools/pcre/pcre_ucd.c tools/pcre/pcre_valid_utf8.c \
	tools/pcre/pcre_version.c tools/pcre/pcre_xclass.c

build_module geoip geoip "-DHAVE_STDINT_H -I$AMXX_SRC/third_party/libmaxminddb" \
	public/sdk/amxxmodule.cpp third_party/libmaxminddb/data-pool.c \
	third_party/libmaxminddb/maxminddb.c \
	modules/geoip/geoip_main.cpp modules/geoip/geoip_natives.cpp modules/geoip/geoip_util.cpp

build_module json json "-DHAVE_STDINT_H -I$AMXX_SRC/third_party/parson" \
	public/sdk/amxxmodule.cpp third_party/parson/parson.c \
	modules/json/JsonMngr.cpp modules/json/JsonNatives.cpp

build_module sqlite sqlite "-DHAVE_STDINT_H -DSM_DEFAULT_THREADER -I$AMXX_SRC/modules/sqlite/sqlitepp -I$AMXX_SRC/modules/sqlite/thread -I$AMXX_SRC/third_party/sqlite" \
	public/sdk/amxxmodule.cpp modules/sqlite/basic_sql.cpp modules/sqlite/handles.cpp \
	modules/sqlite/module.cpp modules/sqlite/oldcompat_sql.cpp modules/sqlite/threading.cpp \
	modules/sqlite/thread/BaseWorker.cpp modules/sqlite/thread/ThreadWorker.cpp \
	modules/sqlite/thread/PosixThreads.cpp modules/sqlite/sqlitepp/SqliteQuery.cpp \
	modules/sqlite/sqlitepp/SqliteResultSet.cpp modules/sqlite/sqlitepp/SqliteDatabase.cpp \
	modules/sqlite/sqlitepp/SqliteDriver.cpp third_party/sqlite/sqlite3.c

# ---------------------------------------------------------------- amxxpc (host)
log "Building amxxpc for the host (SMA -> AMXX compiler, build tool only)"
# The compiler is never put in the app. scripts/build.sh uses it to compile
# ios/addons/cstrike/addons/amxmodx/scripting/amxx_smoke.sma into the bundle.
PC_BUILD="$OUT/host-amxxpc"
rm -rf "$PC_BUILD"
mkdir -p "$PC_BUILD/lib" "$PC_BUILD/bin"
# Same platform defines as upstream AMBuildScript: macOS is OSX/POSIX, not
# LINUX (libpc300's osdefs.h includes <endian.h> only for LINUX, and macOS
# does not have that header).
if [ "$(uname -s)" = Darwin ]; then
	PC_OS_FLAGS="-DOSX -D_OSX -DPOSIX"
	PC_LIB="amxxpc32.dylib"
else
	PC_OS_FLAGS="-DLINUX"
	PC_LIB="amxxpc32.so"
fi
PC_FLAGS="-O2 -w -Wno-error -DNO_MAIN -DPAWNC_DLL -DHAVE_STDINT_H -D_GNU_SOURCE -DAMX_ANSIONLY $PC_OS_FLAGS
  -I$AMXX_SRC/compiler/libpc300 -I$AMXX_SRC/compiler/amxxpc -I$AMXX_SRC/public
  -I$AMXX_SRC/public/amtl -I$AMXX_SRC/public/amtl/amtl -I$AMXX_SRC/third_party
  -I$AMXX_SRC/third_party/zlib -I$AMXX_SRC/third_party/hashing"
for s in sc1 sc2 sc3 sc4 sc5 sc6 sc7 scvars scmemfil scstate sclist sci18n pawncc libpawnc prefix memfile sp_symhash; do
	clang $PC_FLAGS -fPIC -c "$AMXX_SRC/compiler/libpc300/$s.c" -o "$PC_BUILD/lib/$s.o"
done
# amxxpc's own amx.cpp has pointer -> 32-bit cell casts that only compile on a
# 32-bit host. On the 64-bit build host clang rejects them; widen them through
# size_t, the same way as the core amx.cpp patch.
AMXPC_AMX="$AMXX_SRC/compiler/amxxpc/amx.cpp"
perl -0pi -e 's/\*\(cell\*\)code=\(cell\)f;/*(cell*)code=(cell)(size_t)f;/; s/\+\= \(ucell\)\(base\)\)/+= (ucell)(size_t)(base))/; s/\(\(v\)\+\(\(ucell\)\(base\)\)\)/((v)+((ucell)(size_t)(base)))/; s/lib->address=\(ucell\)hlib;/lib->address=(ucell)(size_t)hlib;/; s/func->address=\(ucell\)funcptr;/func->address=(ucell)(size_t)funcptr;/; s/\*retval=\(cell\)amx_opcodelist;/*retval=(cell)(size_t)amx_opcodelist;/' "$AMXPC_AMX"
# The driver dlopens "amxxpc32.dylib" on macOS and "./amxxpc32.so" on Linux.
if [ "$(uname -s)" = Darwin ]; then
	clang $PC_FLAGS -fPIC -dynamiclib -o "$PC_BUILD/bin/$PC_LIB" "$PC_BUILD"/lib/*.o -lm
else
	clang $PC_FLAGS -fPIC -shared -o "$PC_BUILD/bin/$PC_LIB" "$PC_BUILD"/lib/*.o -lm
fi
for f in "$AMXX_SRC"/third_party/zlib/*.c; do
	clang $PC_FLAGS -include unistd.h -Dfdopen=fdopen -c "$f" -o "$PC_BUILD/lib/z_$(basename "$f").o"
done
for f in amx.cpp amxxpc.cpp Binary.cpp; do
	clang++ $PC_FLAGS -std=gnu++11 -c "$AMXX_SRC/compiler/amxxpc/$f" -o "$PC_BUILD/lib/$f.o"
done
clang++ -o "$PC_BUILD/bin/amxxpc" "$PC_BUILD/lib/amx.cpp.o" "$PC_BUILD/lib/amxxpc.cpp.o" \
	"$PC_BUILD/lib/Binary.cpp.o" "$PC_BUILD"/lib/z_*.o -lm -lpthread
echo "  => $PC_BUILD/bin/amxxpc"

log "AMX Mod X build done ($MODE)"
ls -la "$OUT/dylibs"
