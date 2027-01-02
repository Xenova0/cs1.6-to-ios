#!/usr/bin/env bash
#
# Builds Counter-Strike 1.6 for iOS on macOS (GitHub Actions runner or a Mac with Xcode).
#
#   scripts/build.sh device      -> out/device/CS16-iOS.ipa            (iPhone / iPad)
#   scripts/build.sh simulator   -> out/simulator/Payload/CS16.app     (iOS Simulator)
#   scripts/build.sh sdl         -> deps/SDL2.xcframework only (cached by CI)
#
# Expects the upstream sources next to this repo's files (the workflow checks them out):
#   xash3d-fwgs/   https://github.com/FWGS/xash3d-fwgs   (engine)
#   cs16-client/   https://github.com/Velaron/cs16-client (client, menu, ReGameDLL_CS, YaPB)
#
set -euo pipefail

TARGET="${1:-device}"
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
XASH="${XASH_DIR:-$ROOT/xash3d-fwgs}"
CS16="${CS16_DIR:-$ROOT/cs16-client}"
SDL_VERSION="${SDL_VERSION:-2.32.10}"
BUILD_NUMBER="${BUILD_NUMBER:-1}"
DEPS="$ROOT/deps"
OUT="$ROOT/out/$TARGET"
APP="$OUT/Payload/CS16.app"
JOBS="$(sysctl -n hw.ncpu)"
MIN_IOS=14.0

case "$TARGET" in
	device)    SDK=iphoneos;        WAF_TARGET=--ios;           SDL_SLICE=ios-arm64;                  PLATFORM_NAME=iPhoneOS ;;
	simulator) SDK=iphonesimulator; WAF_TARGET=--ios-simulator; SDL_SLICE=ios-arm64_x86_64-simulator; PLATFORM_NAME=iPhoneSimulator ;;
	sdl)       SDK=iphoneos;        WAF_TARGET=;                SDL_SLICE=ios-arm64;                  PLATFORM_NAME=iPhoneOS ;;
	*) echo "usage: $0 device|simulator|sdl" >&2; exit 1 ;;
esac

# Devices are arm64. The simulator runs the host's architecture, which is x86_64 on Intel Macs.
ARCH=arm64
if [ "$TARGET" = simulator ] && [ "$(uname -m)" = x86_64 ]; then
	ARCH=x86_64
fi
case "$ARCH" in
	arm64)  LIBARCH=arm64; export IOS_TARGET_ARCH=aarch64 ;;
	x86_64) LIBARCH=amd64; export IOS_TARGET_ARCH=x86_64 ;;
esac
echo "target: $TARGET ($ARCH), host: $(uname -m)"

log() { printf '\n==> %s\n' "$*"; }

log "Toolchain"
xcodebuild -version
xcrun --sdk "$SDK" --show-sdk-path

# ---------------------------------------------------------------- SDL2
if [ ! -d "$DEPS/SDL2.xcframework/$SDL_SLICE/SDL2.framework" ]; then
	log "Building SDL $SDL_VERSION (xcframework)"
	rm -rf "$DEPS/SDL-src" "$DEPS/SDL2.xcframework"
	mkdir -p "$DEPS"
	git clone --depth 1 -b "release-$SDL_VERSION" https://github.com/libsdl-org/SDL "$DEPS/SDL-src"
	( cd "$DEPS/SDL-src/Xcode/SDL" && xcodebuild -quiet -scheme xcFramework-iOS -target xcFramework-iOS build -configuration Release )
	cp -R "$DEPS/SDL-src/Xcode/SDL/Products/SDL2.xcframework" "$DEPS/"
fi
SDL_FW="$DEPS/SDL2.xcframework/$SDL_SLICE/SDL2.framework"
ls "$DEPS/SDL2.xcframework"
test -d "$SDL_FW"

if [ "$TARGET" = sdl ]; then
	log "SDL ready"
	exit 0
fi

# ---------------------------------------------------------------- patches
log "Applying iOS port changes"
python3 "$ROOT/scripts/apply_patches.py" "$XASH" "$CS16" "$ROOT"
python3 "$ROOT/scripts/ios_ui_patches.py" "$XASH" "$CS16"
python3 "$ROOT/scripts/shutdown_diag_patches.py" "$XASH"

rm -rf "$OUT"
mkdir -p "$APP"
# dSYMs stay OUTSIDE the app bundle ($OUT/dSYMs): Sideloadly / AltStore sign
# every Mach-O inside Payload/CS16.app and fail on the DWARF files of a dSYM
# (error code -69 / -40). The debug info is also still inside xash and the CS
# dylibs (-g, not stripped), so the crash handler works without them.
mkdir -p "$OUT/dSYMs"

# ---------------------------------------------------------------- engine
log "Building Xash3D FWGS engine ($TARGET)"
(
	cd "$XASH"
	# -g is on by default for waf builds. LTO is off so the debug info is kept
	# in the objects and dsymutil can build xash.dSYM next to the executable:
	# the iOS crash handler (libbacktrace) reads it to print file and line.
	./waf configure "$WAF_TARGET" --sdl2="$SDL_FW" -o "build-$TARGET"
	./waf build -j "$JOBS"
	# This waf install does not strip (the run 10 log shows no strip step), so the
	# -g debug info is still in xash and dsymutil can read it.
	./waf install --destdir="$APP"
	xcrun dsymutil "$APP/xash" -o "$OUT/dSYMs/xash.dSYM" || log "warning: dsymutil failed for xash; crash frames will show addresses only"
)

# ---------------------------------------------------------------- cs16-client
log "Building cs16-client: client, menu, ReGameDLL_CS, YaPB ($TARGET)"
cmake -S "$CS16" -B "$OUT/cs16-build" -G "Unix Makefiles" \
	-DCMAKE_SYSTEM_NAME=iOS \
	-DCMAKE_OSX_SYSROOT="$SDK" \
	-DCMAKE_OSX_ARCHITECTURES="$ARCH" \
	-DCMAKE_SYSTEM_PROCESSOR="$ARCH" \
	-DCMAKE_OSX_DEPLOYMENT_TARGET=12.0 \
	-DCMAKE_BUILD_TYPE=Release \
	-DCMAKE_C_FLAGS="-g" \
	-DCMAKE_CXX_FLAGS="-g" \
	-DXASH_COMPAT=ON \
	-DMAINUI_USE_STB=ON \
	-DCMAKE_INSTALL_PREFIX="$OUT/cs16-install"
cmake --build "$OUT/cs16-build" --parallel "$JOBS"
cmake --install "$OUT/cs16-build"

# ---------------------------------------------------------------- bundle
log "Assembling CS16.app"

# The engine names game libraries <name>_ios_<arch>.dylib on iOS, cs16-client's CMake
# names them <name>_<arch>.dylib (it doesn't know about iOS). YaPB looks the CS server
# library up by its own rule (cs_<arch>.dylib), so that one keeps its name as well.
CS_OUT="$OUT/cs16-install/cstrike"
mkdir -p "$APP/cstrike/cl_dlls" "$APP/cstrike/dlls"
cp "$CS_OUT/cl_dlls/client_$LIBARCH.dylib" "$APP/cstrike/cl_dlls/client_ios_$LIBARCH.dylib"
cp "$CS_OUT/cl_dlls/menu_$LIBARCH.dylib"   "$APP/cstrike/cl_dlls/menu_ios_$LIBARCH.dylib"
cp "$CS_OUT/dlls/yapb_$LIBARCH.dylib"      "$APP/cstrike/dlls/yapb_ios_$LIBARCH.dylib"
cp "$CS_OUT/dlls/cs_$LIBARCH.dylib"        "$APP/cstrike/dlls/cs_$LIBARCH.dylib"
cp "$CS_OUT/dlls/cs_$LIBARCH.dylib"        "$APP/cstrike/dlls/cs_ios_$LIBARCH.dylib" # used when started without bots (-dll @cs)
python3 "$ROOT/scripts/repack_extras.py" "$CS_OUT/extras.pk3" "$APP/cstrike/extras.pk3"
# dSYMs of the game libraries: used offline on a Mac to symbolic a crash
# address (atos). They go to $OUT/dSYMs, never into the app bundle.
for lib in "$APP/cstrike/dlls/cs_ios_$LIBARCH.dylib" "$APP/cstrike/cl_dlls/client_ios_$LIBARCH.dylib" \
	"$APP/cstrike/cl_dlls/menu_ios_$LIBARCH.dylib" "$APP/cstrike/dlls/yapb_ios_$LIBARCH.dylib"; do
	xcrun dsymutil "$lib" -o "$OUT/dSYMs/$(basename "$lib").dSYM" || true
done

# ---------------------------------------------------------------- amx mod x
# Metamod + AMX Mod X 1.10 (32-bit cells, core + optional modules). Runs after
# the game libraries: the bundle's cstrike/addons folder gets the dylibs and configs.
AMXX_OUT="$ROOT/out/amxx"
# The tracked addon tree (config lists, plugins) goes into every bundle; the
# x86_64 simulator has no AMX Mod X dylibs, its configs are only text files.
cp -R "$ROOT/ios/addons/cstrike/addons" "$APP/cstrike/"
if [ "$TARGET" = simulator ] && [ "$ARCH" != arm64 ]; then
	echo "note: AMX Mod X is built for arm64 only; skipping it in the x86_64 simulator"
else
	log "Building Metamod + AMX Mod X 1.10"
	AMXX_SRC="${AMXX_DIR:-$ROOT/amxmodx}"
	MM_SRC="${METAMOD_DIR:-$ROOT/metamod-fwgs}"
	if [ -d "$AMXX_SRC" ] && [ -d "$MM_SRC" ]; then
		mkdir -p "$APP/cstrike/addons/amxmodx/dlls" "$APP/cstrike/addons/amxmodx/modules" \
			"$APP/cstrike/addons/amxmodx/plugins" "$APP/cstrike/addons/amxmodx/logs" \
			"$APP/cstrike/addons/amxmodx/data" "$APP/cstrike/addons/metamod/dlls"
		bash "$ROOT/scripts/build_amxx.sh" ios "$AMXX_SRC" "$MM_SRC" "$AMXX_OUT"
		cp "$AMXX_OUT/dylibs/libmetamod_ios_arm64.dylib" "$APP/cstrike/addons/metamod/dlls/"
		cp "$AMXX_OUT/dylibs/libmm_amxmodx_ios_arm64.dylib" "$APP/cstrike/addons/amxmodx/dlls/"
		# optional modules (fun, engine, fakemeta, cstrike, csx, nvault, sockets,
		# regex, geoip, json, sqlite) are loaded from addons/amxmodx/modules
		for m in "$AMXX_OUT"/dylibs/*_amxx.dylib; do
			if [ -f "$m" ]; then cp "$m" "$APP/cstrike/addons/amxmodx/modules/"; fi
		done
		# gamedata: the cstrike, fakemeta and engine modules read their offsets from it.
		# AMXX looks in addons/amxmodx/data/gamedata (amxx_datadir = addons/amxmodx/data),
		# so it must go under data/, not directly under addons/amxmodx/.
		if [ -d "$AMXX_SRC/gamedata" ]; then
			cp -R "$AMXX_SRC/gamedata" "$APP/cstrike/addons/amxmodx/data/"
		fi
		# Compile the smoke test plugin from source with the host amxxpc. The
		# compiler runs on the build machine only; it is not part of the app.
		log "Compiling amxx_smoke.sma"
		AMXXPC="$AMXX_OUT/host-amxxpc/bin/amxxpc"
		[ -x "$AMXXPC" ] || { echo "ERROR: host amxxpc was not built ($AMXXPC)" >&2; exit 1; }
		SMOKE_SRC="$ROOT/ios/addons/cstrike/addons/amxmodx/scripting/amxx_smoke.sma"
		SMOKE_OUT="$APP/cstrike/addons/amxmodx/plugins/amxx_smoke.amxx"
		( cd "$(dirname "$AMXXPC")" && DYLD_LIBRARY_PATH=. ./amxxpc "$SMOKE_SRC" \
			-o"$SMOKE_OUT" -i"$AMXX_SRC/plugins/include" )
		[ -s "$SMOKE_OUT" ] || { echo "ERROR: amxx_smoke.sma did not compile to $SMOKE_OUT" >&2; exit 1; }
		ls -la "$SMOKE_OUT"
		install_name_tool -id "@rpath/libmetamod_ios_arm64.dylib" "$APP/cstrike/addons/metamod/dlls/libmetamod_ios_arm64.dylib" 2>/dev/null || true
		install_name_tool -id "@rpath/libmm_amxmodx_ios_arm64.dylib" "$APP/cstrike/addons/amxmodx/dlls/libmm_amxmodx_ios_arm64.dylib" 2>/dev/null || true
	else
		echo "warning: AMX Mod X sources not found ($AMXX_SRC, $MM_SRC), the bundle has no addons" >&2
	fi
fi

# keep each library's install name in line with its new file name
for lib in "$APP"/cstrike/cl_dlls/*.dylib "$APP"/cstrike/dlls/*.dylib; do
	install_name_tool -id "@rpath/$(basename "$lib")" "$lib" 2>/dev/null
done

# dSYMs of Metamod and AMX Mod X (built with -g): crash frames inside these
# libraries can then be looked up on a Mac. They stay outside the app bundle.
for lib in "$APP"/cstrike/addons/metamod/dlls/*.dylib "$APP"/cstrike/addons/amxmodx/dlls/*.dylib \
	"$APP"/cstrike/addons/amxmodx/modules/*.dylib; do
	[ -f "$lib" ] || continue
	xcrun dsymutil "$lib" -o "$OUT/dSYMs/$(basename "$lib").dSYM" || true
done

# SDL2 sits next to the executable, which links it through @rpath = @loader_path
cp -R "$SDL_FW" "$APP/SDL2.framework"
rm -rf "$APP/SDL2.framework/Headers" "$APP/SDL2.framework/PrivateHeaders" "$APP/SDL2.framework/Modules"

# App icon: the 1024x1024 PNG is ios/icons/source.png on the fork's main branch.
# If it is not next to this repo, download it and regenerate the five icons.
if [ ! -f "$ROOT/ios/icons/source.png" ]; then
	curl -fsSL -m 60 -o "$OUT/icon-source.png" \
		https://raw.githubusercontent.com/Xenova0/cs1.6-to-ios/main/ios/icons/source.png &&
	python3 "$ROOT/scripts/make_app_icons.py" "$OUT/icon-source.png" "$ROOT" ||
		echo "warning: could not get the icon source; using the icons in ios/icons"
fi

# Info.plist, icons
cp "$ROOT/ios/Info.plist" "$APP/Info.plist"
cp "$ROOT"/ios/icons/*.png "$APP/"
# Opening intro video, played once by the launcher (full screen, aspect fit).
# The upload lives at the repo root as KiLiPRO-intro.MP4; the app uses a lowercase name.
INTRO="$ROOT/KiLiPRO-intro.MP4"
[ -f "$INTRO" ] || INTRO="$ROOT/ios/KiLiPRO-intro.mp4"
if [ -f "$INTRO" ]; then
	cp "$INTRO" "$APP/KiLiPRO-intro.mp4"
else
	echo "warning: intro video not found, the app starts without it" >&2
fi
PB=/usr/libexec/PlistBuddy
SDK_VER="$(xcrun --sdk "$SDK" --show-sdk-version)"
SDK_BUILD="$(xcrun --sdk "$SDK" --show-sdk-build-version)"
XCODE_VER="$(xcodebuild -version | awk '/Xcode/{print $2}')"
XCODE_BUILD="$(xcodebuild -version | awk '/Build version/{print $3}')"
$PB -c "Set :CFBundleVersion $BUILD_NUMBER" "$APP/Info.plist"
$PB -c "Set :CFBundleShortVersionString 1.0.$BUILD_NUMBER" "$APP/Info.plist"
$PB -c "Set :CFBundleSupportedPlatforms:0 $PLATFORM_NAME" "$APP/Info.plist"
$PB -c "Set :MinimumOSVersion $MIN_IOS" "$APP/Info.plist"
$PB -c "Add :DTPlatformName string $SDK" "$APP/Info.plist"
$PB -c "Add :DTPlatformVersion string $SDK_VER" "$APP/Info.plist"
$PB -c "Add :DTSDKName string $SDK$SDK_VER" "$APP/Info.plist"
$PB -c "Add :DTSDKBuild string $SDK_BUILD" "$APP/Info.plist"
$PB -c "Add :DTPlatformBuild string $SDK_BUILD" "$APP/Info.plist"
$PB -c "Add :DTXcode string $(echo "$XCODE_VER" | awk -F. '{printf "%d%d%d", $1, $2, ($3==""?0:$3)}')" "$APP/Info.plist"
$PB -c "Add :DTXcodeBuild string $XCODE_BUILD" "$APP/Info.plist"
$PB -c "Add :DTCompiler string com.apple.compilers.llvm.clang.1_0" "$APP/Info.plist"
$PB -c "Add :BuildMachineOSBuild string $(sw_vers -buildVersion)" "$APP/Info.plist"

# compiled asset catalog for current iOS versions; the loose PNGs above are the fallback
if xcrun actool "$ROOT/ios/Assets.xcassets" --compile "$APP" --platform "$SDK" \
	--minimum-deployment-target "$MIN_IOS" --app-icon AppIcon \
	--target-device iphone --target-device ipad \
	--output-partial-info-plist "$OUT/actool-info.plist" \
	--output-format human-readable-text; then
	$PB -c "Merge $OUT/actool-info.plist" "$APP/Info.plist" || true
else
	echo "warning: actool failed, the app will use the PNG icons"
fi
plutil -lint "$APP/Info.plist"

# ---------------------------------------------------------------- checks
log "Checking bundle"
python3 "$ROOT/scripts/verify_bundle.py" "$APP" "$LIBARCH" "$ARCH"

# ---------------------------------------------------------------- signing
# Ad-hoc signature only. Sideloadly / AltStore / TrollStore re-sign the app
# with the user's own certificate when installing.
log "Ad-hoc signing"
find "$APP" -type f -name '*.dylib' -print0 | xargs -0 -n1 codesign --force --sign - --timestamp=none
codesign --force --sign - --timestamp=none "$APP/SDL2.framework"
codesign --force --sign - --timestamp=none "$APP"
codesign --verify --strict --verbose=2 "$APP" || echo "warning: codesign --verify complained"

log "Bundle contents"
# awk keeps reading all input after the first 200 lines, so no SIGPIPE under
# pipefail (the bundle now has thousands of gamedata files).
( cd "$APP" && find . -type f | sort | sed 's/^/  /' | awk 'NR<=200' )
du -sh "$APP"

# no dSYM may be inside Payload/CS16.app, or Sideloadly cannot sign the app
if find "$APP" -name '*.dSYM' | grep -q .; then
	echo "ERROR: dSYM found inside CS16.app; remove it before packaging" >&2
	exit 1
fi

if [ "$TARGET" = device ]; then
	log "Packaging IPA"
	( cd "$OUT" && rm -f CS16-iOS.ipa && zip -qry CS16-iOS.ipa Payload )
	ls -la "$OUT/CS16-iOS.ipa"
	if [ -d "$OUT/dSYMs" ] && [ -n "$(ls -A "$OUT/dSYMs")" ]; then
		# separate file for offline symbolication; not installed on the phone
		( cd "$OUT" && rm -f CS16-dSYMs.zip && zip -qry CS16-dSYMs.zip dSYMs )
		ls -la "$OUT/CS16-dSYMs.zip"
	fi
fi

log "Done: $TARGET"
