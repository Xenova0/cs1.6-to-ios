#!/usr/bin/env python3
"""
iOS UI patches for the CS 1.6 port:

  1. HUD safe area: the engine publishes the window safe area insets (from
     UIKit safeAreaInsets) as fractions in the _window_safearea cvar. The CS
     client HUD, chat, AMXX menu text, HUD messages and the engine's console
     notify text are drawn inside that area, so the notch / Dynamic Island and
     the rounded corners do not hide them. The 3D view stays full screen.
  2. AMXX / text menus on iOS: show touch buttons 1-9 and 0 like Android.
  3. Touch presets: touch_presets/ is removed from the bundle in
     repack_extras.py (the default layout and the player's own touch.cfg stay).

usage: ios_ui_patches.py <xash3d-fwgs dir> <cs16-client dir>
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
    xash, cs16 = sys.argv[1:3]
    cl = os.path.join(cs16, 'cl_dll')

    # ------------------------------------------------------------------ engine
    vid = os.path.join(xash, 'engine', 'client', 'vid_common.c')
    patch(vid,
          'static CVAR_DEFINE( vid_window_insets, "_window_insets", "", FCVAR_PRIVILEGED, "override window safe area insets for testing: left top right bottom, in pixels" );\n',
          'static CVAR_DEFINE( vid_window_insets, "_window_insets", "", FCVAR_PRIVILEGED, "override window safe area insets for testing: left top right bottom, in pixels" );\n'
          'static CVAR_DEFINE( vid_window_safearea, "_window_safearea", "", FCVAR_PRIVILEGED, "current window safe area insets as fractions: left top right bottom, read-only" );\n',
          'engine: _window_safearea cvar')

    patch(vid,
          '\tVID_ValidateWindowInsets( host.window_insets );\n}\n',
          '\tVID_ValidateWindowInsets( host.window_insets );\n\n'
          '\t{\n'
          '\t\tstring safe;\n'
          '\t\tQ_snprintf( safe, sizeof( safe ), "%.6f %.6f %.6f %.6f",\n'
          '\t\t\thost.window_insets[0], host.window_insets[1], host.window_insets[2], host.window_insets[3] );\n\n'
          '\t\tif( Q_strcmp( vid_window_safearea.string, safe ))\n'
          '\t\t\tCvar_DirectSet( &vid_window_safearea, safe );\n'
          '\t}\n}\n',
          'engine: publish safe area insets to the client')

    patch(vid,
          '\tCvar_RegisterVariable( &vid_window_insets );\n',
          '\tCvar_RegisterVariable( &vid_window_insets );\n'
          '\tCvar_RegisterVariable( &vid_window_safearea );\n',
          'engine: register _window_safearea')

    con = os.path.join(xash, 'engine', 'client', 'console.c')
    patch(con,
          'static void Con_DrawNotify( void )\n'
          '{\n'
          '\tdouble\ttime = cl.time;\n'
          '\tint\ty = 0;\n'
          '\n'
          '\tif( !con.curFont ) return;\n'
          '\n'
          '\tint x = con.curFont->charWidths[\' \']; // offset one space at left screen side\n',
          'static void Con_DrawNotify( void )\n'
          '{\n'
          '\tdouble\ttime = cl.time;\n'
          '\tint\ty, x;\n'
          '\twrect_t safe;\n'
          '\n'
          '\tif( !con.curFont ) return;\n'
          '\n'
          '\tCon_GetSafeArea( refState.height, &safe );\n'
          '\tx = safe.left + con.curFont->charWidths[\' \']; // offset one space at left screen side\n'
          '\ty = safe.top;\n',
          'console: notify text inside the safe area')

    patch(con,
          '\tif( cls.key_dest == key_message )\n'
          '\t{\n'
          '\t\t*x = con.curFont->charWidths[\' \'];\n'
          '\t\t*y = 0;\n'
          '\n'
          '\t\tif( clgame.dllFuncs.pfnChatInputPosition )\n',
          '\tif( cls.key_dest == key_message )\n'
          '\t{\n'
          '\t\twrect_t safe;\n'
          '\t\tCon_GetSafeArea( refState.height, &safe );\n'
          '\n'
          '\t\t*x = safe.left + con.curFont->charWidths[\' \'];\n'
          '\t\t*y = safe.top;\n'
          '\n'
          '\t\tif( clgame.dllFuncs.pfnChatInputPosition )\n',
          'console: chat input rect inside the safe area')

    patch(con,
          '\t\t*w = refState.width - *x;\n'
          '\t\treturn true;\n'
          '\t}\n',
          '\t\t*w = safe.right - *x;\n'
          '\t\treturn true;\n'
          '\t}\n',
          'console: chat input width inside the safe area')

    # ----------------------------------------------------------- CS client DLL
    du_h = os.path.join(cl, 'include', 'draw_util.h')
    patch(du_h,
          'class DrawUtils\n'
          '{\n'
          'public:\n'
          '\tstatic int DrawHudNumber(int x, int y, int iFlags, int iNumber,\n',
          'class DrawUtils\n'
          '{\n'
          'public:\n'
          '\t// Window safe area insets in HUD pixels, from the engine (_window_safearea)\n'
          '\tstatic void GetSafeArea( int *left, int *top, int *right, int *bottom );\n'
          '\n'
          '\tstatic int DrawHudNumber(int x, int y, int iFlags, int iNumber,\n',
          'cl_dll: DrawUtils::GetSafeArea declaration')

    du_c = os.path.join(cl, 'draw_util.cpp')
    patch(du_c,
          '#include <string.h>\n'
          '#include <ctype.h>\n',
          '#include <stdio.h>\n'
          '#include <string.h>\n'
          '#include <ctype.h>\n',
          'cl_dll: draw_util stdio include')

    patch(du_c,
          'float DrawUtils::color[3];\n',
          'float DrawUtils::color[3];\n'
          '\n'
          '/*\n'
          '============================\n'
          'DrawUtils::GetSafeArea\n'
          '\n'
          'Window safe area insets in HUD pixels. The engine publishes the UIKit\n'
          'safeAreaInsets as fractions in _window_safearea, so the result follows\n'
          'both landscape directions and screen sizes without a device list.\n'
          '============================\n'
          '*/\n'
          'void DrawUtils::GetSafeArea( int *left, int *top, int *right, int *bottom )\n'
          '{\n'
          '\tstatic char last[128];\n'
          '\tstatic int lastWidth, lastHeight;\n'
          '\tstatic int l, t, r, b;\n'
          '\tconst char *s = gEngfuncs.pfnGetCvarString( "_window_safearea" );\n'
          '\tfloat fl = 0.0f, ft = 0.0f, fr = 0.0f, fb = 0.0f;\n'
          '\n'
          '\tif( !s )\n'
          '\t\ts = "";\n'
          '\n'
          '\tif( strcmp( s, last ) != 0 || ScreenWidth != lastWidth || ScreenHeight != lastHeight )\n'
          '\t{\n'
          '\t\tstrncpy( last, s, sizeof( last ) - 1 );\n'
          '\t\tlast[sizeof( last ) - 1] = 0;\n'
          '\t\tlastWidth = ScreenWidth;\n'
          '\t\tlastHeight = ScreenHeight;\n'
          '\n'
          '\t\tif( sscanf( s, "%f %f %f %f", &fl, &ft, &fr, &fb ) != 4 ||\n'
          '\t\t\tfl < 0.0f || ft < 0.0f || fr < 0.0f || fb < 0.0f ||\n'
          '\t\t\tfl + fr >= 1.0f || ft + fb >= 1.0f )\n'
          '\t\t\tfl = ft = fr = fb = 0.0f;\n'
          '\n'
          '\t\tl = (int)( fl * ScreenWidth + 0.5f );\n'
          '\t\tt = (int)( ft * ScreenHeight + 0.5f );\n'
          '\t\tr = (int)( fr * ScreenWidth + 0.5f );\n'
          '\t\tb = (int)( fb * ScreenHeight + 0.5f );\n'
          '\t}\n'
          '\n'
          '\tif( left ) *left = l;\n'
          '\tif( top ) *top = t;\n'
          '\tif( right ) *right = r;\n'
          '\tif( bottom ) *bottom = b;\n'
          '}\n',
          'cl_dll: DrawUtils::GetSafeArea implementation')

    # ---- radar (top-left)
    radar = os.path.join(cl, 'hud', 'radar.cpp')
    patch(radar,
          'static byte\tdata2D[BLOCK_SIZE_MAX*4];\t// intermediate texbuffer\n',
          'static byte\tdata2D[BLOCK_SIZE_MAX*4];\t// intermediate texbuffer\n'
          '\n'
          '// HUD safe area offset (pixels). The 3D view stays full screen.\n'
          'static int\tradar_off_x;\n'
          'static int\tradar_off_y;\n',
          'radar: safe area offset globals')

    patch(radar,
          '\tint iTeamNumber = g_PlayerExtraInfo[ gHUD.m_Scoreboard.m_iPlayerNum ].teamnumber;\n'
          '\tint r, g, b;\n',
          '\tint iTeamNumber = g_PlayerExtraInfo[ gHUD.m_Scoreboard.m_iPlayerNum ].teamnumber;\n'
          '\tint r, g, b;\n'
          '\tint safe_l, safe_t, safe_r, safe_b;\n'
          '\n'
          '\tDrawUtils::GetSafeArea( &safe_l, &safe_t, &safe_r, &safe_b );\n'
          '\tradar_off_x = safe_l;\n'
          '\tradar_off_y = safe_t;\n',
          'radar: read safe area in Draw')

    patch(radar,
          '\tif( cl_radartype->value )\n'
          '\t{\n'
          '\t\tSPR_Set(m_hRadarOpaque.spr, 200, 200, 200);\n'
          '\t\tSPR_DrawHoles(0, 0, 0, &m_hRadarOpaque.rect);\n'
          '\t}\n'
          '\telse\n'
          '\t{\n'
          '\t\tSPR_Set( m_hRadar.spr, 25, 75, 25 );\n'
          '\t\tSPR_DrawAdditive( 0, 0, 0, &m_hRadarOpaque.rect );\n'
          '\t}\n',
          '\tif( cl_radartype->value )\n'
          '\t{\n'
          '\t\tSPR_Set(m_hRadarOpaque.spr, 200, 200, 200);\n'
          '\t\tSPR_DrawHoles(0, radar_off_x, radar_off_y, &m_hRadarOpaque.rect);\n'
          '\t}\n'
          '\telse\n'
          '\t{\n'
          '\t\tSPR_Set( m_hRadar.spr, 25, 75, 25 );\n'
          '\t\tSPR_DrawAdditive( 0, radar_off_x, radar_off_y, &m_hRadarOpaque.rect );\n'
          '\t}\n',
          'radar: shift radar picture into safe area')

    patch(radar,
          '\t\tDrawUtils::SetConsoleTextColor( g_ColorGreen[0], g_ColorGreen[1], g_ColorGreen[2] );\n'
          '\t\tDrawUtils::DrawConsoleString( x, y, szLocalizedLocation );\n',
          '\t\tDrawUtils::SetConsoleTextColor( g_ColorGreen[0], g_ColorGreen[1], g_ColorGreen[2] );\n'
          '\t\tDrawUtils::DrawConsoleString( radar_off_x + x, radar_off_y + y, szLocalizedLocation );\n',
          'radar: shift location text into safe area')

    patch(radar,
          '\tDrawUtils::Draw2DQuad( (iMaxRadius + x - size * 2) * gHUD.m_flScale,\n'
          '\t\t\t\t\t\t   (iMaxRadius + y - size * 2) * gHUD.m_flScale,\n'
          '\t\t\t\t\t\t   (iMaxRadius + x + size * 2) * gHUD.m_flScale,\n'
          '\t\t\t\t\t\t   (iMaxRadius + y + size * 2) * gHUD.m_flScale);\n',
          '\tDrawUtils::Draw2DQuad( radar_off_x + (iMaxRadius + x - size * 2) * gHUD.m_flScale,\n'
          '\t\t\t\t\t\t   radar_off_y + (iMaxRadius + y - size * 2) * gHUD.m_flScale,\n'
          '\t\t\t\t\t\t   radar_off_x + (iMaxRadius + x + size * 2) * gHUD.m_flScale,\n'
          '\t\t\t\t\t\t   radar_off_y + (iMaxRadius + y + size * 2) * gHUD.m_flScale);\n',
          'radar: shift dots into safe area (render API)')

    patch(radar,
          '\t\tFillRGBA(iMaxRadius + x - size*2, iMaxRadius + y - size*2, size*4, size*4, r, g, b, a);\n',
          '\t\tFillRGBA(radar_off_x + iMaxRadius + x - size*2, radar_off_y + iMaxRadius + y - size*2, size*4, size*4, r, g, b, a);\n',
          'radar: shift dot into safe area (fill)')

    patch(radar,
          '\t\tFillRGBA(iMaxRadius + x, iMaxRadius + y, size, size, r, g, b, a);\n'
          '\t\tFillRGBA(iMaxRadius + x - size, iMaxRadius + y - size, size, size, r, g, b, a);\n'
          '\t\tFillRGBA(iMaxRadius + x - size, iMaxRadius + y + size, size, size, r, g, b, a);\n'
          '\t\tFillRGBA(iMaxRadius + x + size, iMaxRadius + y - size, size, size, r, g, b, a);\n'
          '\t\tFillRGBA(iMaxRadius + x + size, iMaxRadius + y + size, size, size, r, g, b, a);\n',
          '\t\tFillRGBA(radar_off_x + iMaxRadius + x, radar_off_y + iMaxRadius + y, size, size, r, g, b, a);\n'
          '\t\tFillRGBA(radar_off_x + iMaxRadius + x - size, radar_off_y + iMaxRadius + y - size, size, size, r, g, b, a);\n'
          '\t\tFillRGBA(radar_off_x + iMaxRadius + x - size, radar_off_y + iMaxRadius + y + size, size, size, r, g, b, a);\n'
          '\t\tFillRGBA(radar_off_x + iMaxRadius + x + size, radar_off_y + iMaxRadius + y - size, size, size, r, g, b, a);\n'
          '\t\tFillRGBA(radar_off_x + iMaxRadius + x + size, radar_off_y + iMaxRadius + y + size, size, size, r, g, b, a);\n',
          'radar: shift cross into safe area (fill)')

    patch(radar,
          '\t\tFillRGBA( iMaxRadius + x - size, iMaxRadius + y - size, size * 3, size, r, g, b, a);\n'
          '\t\tFillRGBA( iMaxRadius + x, iMaxRadius + y, size, size * 2, r, g, b, a);\n',
          '\t\tFillRGBA( radar_off_x + iMaxRadius + x - size, radar_off_y + iMaxRadius + y - size, size * 3, size, r, g, b, a);\n'
          '\t\tFillRGBA( radar_off_x + iMaxRadius + x, radar_off_y + iMaxRadius + y, size, size * 2, r, g, b, a);\n',
          'radar: shift T into safe area (fill)')

    patch(radar,
          '\t\tFillRGBA( iMaxRadius + x, iMaxRadius + y - size, size, size*2, r, g, b, a);\n'
          '\t\tFillRGBA( iMaxRadius + x - size, iMaxRadius + y + size, size*3, size, r, g, b, a);\n',
          '\t\tFillRGBA( radar_off_x + iMaxRadius + x, radar_off_y + iMaxRadius + y - size, size, size*2, r, g, b, a);\n'
          '\t\tFillRGBA( radar_off_x + iMaxRadius + x - size, radar_off_y + iMaxRadius + y + size, size*3, size, r, g, b, a);\n',
          'radar: shift flipped T into safe area (fill)')

    # ---- chat (bottom-left)
    say = os.path.join(cl, 'saytext.cpp')
    patch(say,
          '// allow 20 pixels on either side of the text\n'
          '#define MAX_LINE_WIDTH  ( ScreenWidth - 40 )\n'
          '#define LINE_START  10\n',
          '// allow 20 pixels on either side of the text\n'
          '#define MAX_LINE_WIDTH  ( ScreenWidth - 40 )\n'
          '#define LINE_START  10\n'
          '\n'
          'static int SayTextLeft( void )\n'
          '{\n'
          '\tint l, t, r, b;\n'
          '\tDrawUtils::GetSafeArea( &l, &t, &r, &b );\n'
          '\treturn l + LINE_START;\n'
          '}\n'
          '\n'
          'static int SayTextMaxWidth( void )\n'
          '{\n'
          '\tint l, t, r, b;\n'
          '\tDrawUtils::GetSafeArea( &l, &t, &r, &b );\n'
          '\tint width = ScreenWidth - l - r - 2 * LINE_START;\n'
          '\treturn width > 0 ? width : 1;\n'
          '}\n',
          'chat: safe area helpers')

    patch(say,
          '\t\tint current_x = LINE_START;\n',
          '\t\tint current_x = SayTextLeft();\n',
          'chat: draw lines inside the safe area')

    patch(say,
          '\tif( !g_iUser1 )\n'
          '\t{\n'
          '\t\tY_START = ScreenHeight - 60;\n'
          '\t}\n'
          '\telse\n'
          '\t{\n'
          '\t\tY_START = ScreenHeight * 4 / 5;\n'
          '\t}\n',
          '\t{\n'
          '\t\tint l, t, r, b;\n'
          '\t\tDrawUtils::GetSafeArea( &l, &t, &r, &b );\n'
          '\n'
          '\t\tif( !g_iUser1 )\n'
          '\t\t\tY_START = ScreenHeight - b - 60;\n'
          '\t\telse\n'
          '\t\t\tY_START = t + ( ScreenHeight - t - b ) * 4 / 5;\n'
          '\t}\n',
          'chat: start above the bottom safe area')

    patch(say,
          '\tint line_width = 0;\n'
          '\tDrawUtils::ConsoleStringSize(g_szLineBuffer[line], &line_width, &line_height );\n'
          '\n'
          '\tif ( (line_width + LINE_START) > MAX_LINE_WIDTH )\n',
          '\tint line_width = 0;\n'
          '\tint max_width = SayTextMaxWidth();\n'
          '\tDrawUtils::ConsoleStringSize(g_szLineBuffer[line], &line_width, &line_height );\n'
          '\n'
          '\tif ( (line_width + LINE_START) > max_width )\n',
          'chat: wrap within the safe width')

    patch(say,
          '\t\t\tif ( length > MAX_LINE_WIDTH )\n',
          '\t\t\tif ( length > max_width )\n',
          'chat: second safe width check')

    # ---- AMXX / text menu (left side) + touch number buttons on iOS
    menu = os.path.join(cl, 'menu.cpp')
    patch(menu,
          '#include "strl.h"\n',
          '#include "strl.h"\n'
          '#ifdef __APPLE__\n'
          '#include <TargetConditionals.h>\n'
          '#endif\n',
          'menu: TargetConditionals include')

    patch(menu,
          '\t// center it\n'
          '\tint y = (ScreenHeight/2) - ((nlc/2)*12) - 40; // make sure it is above the say text\n'
          '\tint x = 20;\n'
          '\n'
          '\ti = 0;\n'
          '\twhile ( i < MAX_MENU_STRING && g_szMenuString[i] != \'\\0\' )\n'
          '\t{\n'
          '\t\tDrawUtils::DrawHudString( x, y, 320, g_szMenuString + i, 255, 255, 255 );\n',
          '\t// keep the menu text inside the safe area (notch, rounded corners)\n'
          '\tint safeLeft, safeTop, safeRight, safeBottom;\n'
          '\tDrawUtils::GetSafeArea( &safeLeft, &safeTop, &safeRight, &safeBottom );\n'
          '\n'
          '\t// center it\n'
          '\tint y = safeTop + ((ScreenHeight - safeTop - safeBottom)/2) - ((nlc/2)*12) - 40; // make sure it is above the say text\n'
          '\tint x = safeLeft + 20;\n'
          '\tint maxX = ScreenWidth - safeRight - 20;\n'
          '\tif( maxX < x + 40 ) maxX = x + 40;\n'
          '\n'
          '\ti = 0;\n'
          '\twhile ( i < MAX_MENU_STRING && g_szMenuString[i] != \'\\0\' )\n'
          '\t{\n'
          '\t\tDrawUtils::DrawHudString( x, y, maxX, g_szMenuString + i, 255, 255, 255 );\n',
          'menu: text inside the safe area')

    patch(menu,
          '\tcase MENU_NUMERICAL_MENU:\n'
          '#ifdef __ANDROID__\n'
          '\t\tszCmd = "exec touch/numerical_menu.cfg";\n'
          '\t\tbreak;\n'
          '#else\n'
          '\t\treturn;\n'
          '#endif\n',
          '\tcase MENU_NUMERICAL_MENU:\n'
          '#if defined(__ANDROID__) || (defined(__APPLE__) && TARGET_OS_IPHONE)\n'
          '\t\t// text menus (AMXX, plugins): show touch buttons 1-9 and 0, like Android\n'
          '\t\tszCmd = "exec touch/numerical_menu.cfg";\n'
          '\t\tbreak;\n'
          '#else\n'
          '\t\treturn;\n'
          '#endif\n',
          'menu: number buttons for AMXX menus on iOS')

    # ---- center print
    tm = os.path.join(cl, 'text_message.cpp')
    patch(tm,
          '\t\tint len = DrawUtils::ConsoleStringLen( psz );\n'
          '\n'
          '\t\tDrawUtils::DrawConsoleString( (ScreenWidth - len) / 2, ScreenHeight / 3, psz );\n',
          '\t\tint len = DrawUtils::ConsoleStringLen( psz );\n'
          '\t\tint safeLeft, safeTop, safeRight, safeBottom;\n'
          '\t\tDrawUtils::GetSafeArea( &safeLeft, &safeTop, &safeRight, &safeBottom );\n'
          '\n'
          '\t\tDrawUtils::DrawConsoleString( safeLeft + ((ScreenWidth - safeLeft - safeRight) - len) / 2,\n'
          '\t\t\tsafeTop + ((ScreenHeight - safeTop - safeBottom) / 3), psz );\n',
          'center print: inside the safe area')

    # ---- HUD messages (includes AMXX "Time Left" hudtext)
    msg = os.path.join(cl, 'message.cpp')
    patch(msg,
          'int\tCHudMessage::XPosition( float x, int width, int totalWidth )\n'
          '{\n'
          '\tint xPos;\n'
          '\n'
          '\tif ( x == -1 )\n'
          '\t{\n'
          '\t\txPos = (ScreenWidth - width) / 2;\n'
          '\t}\n'
          '\telse\n'
          '\t{\n'
          '\t\tif ( x < 0 )\n'
          '\t\t\txPos = (1.0 + x) * ScreenWidth - totalWidth;\t// Alight right\n'
          '\t\telse\n'
          '\t\t\txPos = x * ScreenWidth;\n'
          '\t}\n'
          '\n'
          '\tif ( xPos + width > ScreenWidth )\n'
          '\t\txPos = ScreenWidth - width;\n'
          '\telse if ( xPos < 0 )\n'
          '\t\txPos = 0;\n'
          '\n'
          '\treturn xPos;\n'
          '}\n',
          'int\tCHudMessage::XPosition( float x, int width, int totalWidth )\n'
          '{\n'
          '\tint xPos;\n'
          '\tint safeLeft, safeTop, safeRight, safeBottom;\n'
          '\tint left, right, usable;\n'
          '\n'
          '\tDrawUtils::GetSafeArea( &safeLeft, &safeTop, &safeRight, &safeBottom );\n'
          '\tleft = safeLeft;\n'
          '\tright = ScreenWidth - safeRight;\n'
          '\tif( right < left ) right = left;\n'
          '\tusable = right - left;\n'
          '\n'
          '\tif ( x == -1 )\n'
          '\t{\n'
          '\t\txPos = left + (usable - width) / 2;\n'
          '\t}\n'
          '\telse\n'
          '\t{\n'
          '\t\tif ( x < 0 )\n'
          '\t\t\txPos = left + (1.0 + x) * usable - totalWidth;\t// Alight right\n'
          '\t\telse\n'
          '\t\t\txPos = left + x * usable;\n'
          '\t}\n'
          '\n'
          '\tif ( xPos + width > right )\n'
          '\t\txPos = right - width;\n'
          '\telse if ( xPos < left )\n'
          '\t\txPos = left;\n'
          '\n'
          '\treturn xPos;\n'
          '}\n',
          'HUD messages: X inside the safe area')

    patch(msg,
          'int CHudMessage::YPosition( float y, int height )\n'
          '{\n'
          '\tint yPos;\n'
          '\n'
          '\tif ( y == -1 )\t// Centered?\n'
          '\t\tyPos = (ScreenHeight - height) * 0.5;\n'
          '\telse\n'
          '\t{\n'
          '\t\t// Alight bottom?\n'
          '\t\tif ( y < 0 )\n'
          '\t\t\tyPos = (1.0 + y) * ScreenHeight - height;\t// Alight bottom\n'
          '\t\telse // align top\n'
          '\t\t\tyPos = y * ScreenHeight;\n'
          '\t}\n'
          '\n'
          '\tif ( yPos + height > ScreenHeight )\n'
          '\t\tyPos = ScreenHeight - height;\n'
          '\telse if ( yPos < 0 )\n'
          '\t\tyPos = 0;\n'
          '\n'
          '\treturn yPos;\n'
          '}\n',
          'int CHudMessage::YPosition( float y, int height )\n'
          '{\n'
          '\tint yPos;\n'
          '\tint safeLeft, safeTop, safeRight, safeBottom;\n'
          '\tint top, bottom, usable;\n'
          '\n'
          '\tDrawUtils::GetSafeArea( &safeLeft, &safeTop, &safeRight, &safeBottom );\n'
          '\ttop = safeTop;\n'
          '\tbottom = ScreenHeight - safeBottom;\n'
          '\tif( bottom < top ) bottom = top;\n'
          '\tusable = bottom - top;\n'
          '\n'
          '\tif ( y == -1 )\t// Centered?\n'
          '\t\tyPos = top + (usable - height) * 0.5;\n'
          '\telse\n'
          '\t{\n'
          '\t\t// Alight bottom?\n'
          '\t\tif ( y < 0 )\n'
          '\t\t\tyPos = top + (1.0 + y) * usable - height;\t// Alight bottom\n'
          '\t\telse // align top\n'
          '\t\t\tyPos = top + y * usable;\n'
          '\t}\n'
          '\n'
          '\tif ( yPos + height > bottom )\n'
          '\t\tyPos = bottom - height;\n'
          '\telse if ( yPos < top )\n'
          '\t\tyPos = top;\n'
          '\n'
          '\treturn yPos;\n'
          '}\n',
          'HUD messages: Y inside the safe area')

    # ---- money (top-right)
    money = os.path.join(cl, 'hud', 'money.cpp')
    patch(money,
          '\tint x = ScreenWidth - iDollarWidth * 7;\n'
          '\tint y = MONEY_YPOS;\n',
          '\tint safeLeft, safeTop, safeRight, safeBottom;\n'
          '\tDrawUtils::GetSafeArea( &safeLeft, &safeTop, &safeRight, &safeBottom );\n'
          '\n'
          '\tint x = ScreenWidth - safeRight - iDollarWidth * 7;\n'
          '\tint y = MONEY_YPOS + safeTop;\n',
          'money: inside the safe area')

    # ---- health (bottom-left)
    health = os.path.join(cl, 'health.cpp')
    patch(health,
          '\t\ty = ScreenHeight - gHUD.m_iFontHeight - gHUD.m_iFontHeight / 2;\n'
          '\t\tx = CrossWidth /2;\n'
          '\n'
          '\t\tSPR_Set(gHUD.GetSprite(m_HUD_cross), r, g, b);\n'
          '\t\tSPR_DrawAdditive(0, x, y, &gHUD.GetSpriteRect(m_HUD_cross));\n'
          '\n'
          '\t\tx = CrossWidth + HealthWidth / 2;\n',
          '\t\tint safeLeft, safeTop, safeRight, safeBottom;\n'
          '\t\tDrawUtils::GetSafeArea( &safeLeft, &safeTop, &safeRight, &safeBottom );\n'
          '\n'
          '\t\ty = ScreenHeight - safeBottom - gHUD.m_iFontHeight - gHUD.m_iFontHeight / 2;\n'
          '\t\tx = safeLeft + CrossWidth /2;\n'
          '\n'
          '\t\tSPR_Set(gHUD.GetSprite(m_HUD_cross), r, g, b);\n'
          '\t\tSPR_DrawAdditive(0, x, y, &gHUD.GetSpriteRect(m_HUD_cross));\n'
          '\n'
          '\t\tx = safeLeft + CrossWidth + HealthWidth / 2;\n',
          'health: inside the safe area')

    # ---- armor (bottom-left)
    battery = os.path.join(cl, 'battery.cpp')
    patch(battery,
          '\ty = ScreenHeight - gHUD.m_iFontHeight - gHUD.m_iFontHeight / 2;\n'
          '\tx = ScreenWidth / 5;\n',
          '\tint safeLeft, safeTop, safeRight, safeBottom;\n'
          '\tDrawUtils::GetSafeArea( &safeLeft, &safeTop, &safeRight, &safeBottom );\n'
          '\n'
          '\ty = ScreenHeight - safeBottom - gHUD.m_iFontHeight - gHUD.m_iFontHeight / 2;\n'
          '\tx = safeLeft + ScreenWidth / 5;\n',
          'armor: inside the safe area')

    # ---- ammo (bottom-right)
    ammo = os.path.join(cl, 'ammo.cpp')
    patch(ammo,
          '\t// Does this weapon have a clip?\n'
          '\ty = ScreenHeight - gHUD.m_iFontHeight - gHUD.m_iFontHeight/2;\n',
          '\tint safeLeft, safeTop, safeRight, safeBottom;\n'
          '\tDrawUtils::GetSafeArea( &safeLeft, &safeTop, &safeRight, &safeBottom );\n'
          '\n'
          '\t// Does this weapon have a clip?\n'
          '\ty = ScreenHeight - safeBottom - gHUD.m_iFontHeight - gHUD.m_iFontHeight/2;\n',
          'ammo: bottom inside the safe area')

    patch(ammo,
          '\t\t\tx = ScreenWidth - (8 * AmmoWidth) - iIconWidth;\n',
          '\t\t\tx = ScreenWidth - safeRight - (8 * AmmoWidth) - iIconWidth;\n',
          'ammo: clip line inside the safe area')

    patch(ammo,
          '\t\t\t// SPR_Draw a bullets only line\n'
          '\t\t\tx = ScreenWidth - 4 * AmmoWidth - iIconWidth;\n',
          '\t\t\t// SPR_Draw a bullets only line\n'
          '\t\t\tx = ScreenWidth - safeRight - 4 * AmmoWidth - iIconWidth;\n',
          'ammo: bullets line inside the safe area')

    patch(ammo,
          '\t\t\ty -= gHUD.m_iFontHeight + gHUD.m_iFontHeight/4;\n'
          '\t\t\tx = ScreenWidth - 4 * AmmoWidth - iIconWidth;\n',
          '\t\t\ty -= gHUD.m_iFontHeight + gHUD.m_iFontHeight/4;\n'
          '\t\t\tx = ScreenWidth - safeRight - 4 * AmmoWidth - iIconWidth;\n',
          'ammo: secondary line inside the safe area')

    ammo2 = os.path.join(cl, 'ammo_secondary.cpp')
    patch(ammo2,
          '\ty = ScreenHeight - (gHUD.m_iFontHeight*4);  // this is one font height higher than the weapon ammo values\n'
          '\tx = ScreenWidth - AmmoWidth;\n',
          '\tint safeLeft, safeTop, safeRight, safeBottom;\n'
          '\tDrawUtils::GetSafeArea( &safeLeft, &safeTop, &safeRight, &safeBottom );\n'
          '\n'
          '\ty = ScreenHeight - safeBottom - (gHUD.m_iFontHeight*4);  // this is one font height higher than the weapon ammo values\n'
          '\tx = ScreenWidth - safeRight - AmmoWidth;\n',
          'ammo icons: inside the safe area')

    # ---- ammo pickup history (right side)
    hist = os.path.join(cl, 'ammohistory.cpp')
    patch(hist,
          'int HistoryResource :: DrawAmmoHistory( float flTime )\n'
          '{\n'
          '\tfor ( int i = 0; i < MAX_HISTORY; i++ )\n',
          'int HistoryResource :: DrawAmmoHistory( float flTime )\n'
          '{\n'
          '\tint safeLeft, safeTop, safeRight, safeBottom;\n'
          '\tDrawUtils::GetSafeArea( &safeLeft, &safeTop, &safeRight, &safeBottom );\n'
          '\n'
          '\tfor ( int i = 0; i < MAX_HISTORY; i++ )\n',
          'ammo history: read safe area')

    patch(hist,
          '\t\t\t\tint ypos = ScreenHeight - (AMMO_PICKUP_PICK_HEIGHT + (AMMO_PICKUP_GAP * i));\n'
          '\t\t\t\tint xpos = ScreenWidth - 24;\n',
          '\t\t\t\tint ypos = ScreenHeight - safeBottom - (AMMO_PICKUP_PICK_HEIGHT + (AMMO_PICKUP_GAP * i));\n'
          '\t\t\t\tint xpos = ScreenWidth - safeRight - 24;\n',
          'ammo history: ammo inside the safe area')

    patch(hist,
          '\t\t\t\tint ypos = ScreenHeight - (AMMO_PICKUP_PICK_HEIGHT + (AMMO_PICKUP_GAP * i));\n'
          '\t\t\t\tint xpos = ScreenWidth - (weap->rcInactive.Width());\n',
          '\t\t\t\tint ypos = ScreenHeight - safeBottom - (AMMO_PICKUP_PICK_HEIGHT + (AMMO_PICKUP_GAP * i));\n'
          '\t\t\t\tint xpos = ScreenWidth - safeRight - (weap->rcInactive.Width());\n',
          'ammo history: weapon inside the safe area')

    patch(hist,
          '\t\t\t\tint ypos = ScreenHeight - (AMMO_PICKUP_PICK_HEIGHT + (AMMO_PICKUP_GAP * i));\n'
          '\t\t\t\tint xpos = ScreenWidth - (rect.Width()) - 10;\n',
          '\t\t\t\tint ypos = ScreenHeight - safeBottom - (AMMO_PICKUP_PICK_HEIGHT + (AMMO_PICKUP_GAP * i));\n'
          '\t\t\t\tint xpos = ScreenWidth - safeRight - (rect.Width()) - 10;\n',
          'ammo history: item inside the safe area')

    # ---- death notices (top-right)
    death = os.path.join(cl, 'death.cpp')
    patch(death,
          'int CHudDeathNotice :: Draw( float flTime )\n'
          '{\n'
          '\tint x, y, r, g, b, i;\n'
          '\n'
          '\tfor( i = 0; i < MAX_DEATHNOTICES; i++ )\n',
          'int CHudDeathNotice :: Draw( float flTime )\n'
          '{\n'
          '\tint x, y, r, g, b, i;\n'
          '\tint safeLeft, safeTop, safeRight, safeBottom;\n'
          '\n'
          '\tDrawUtils::GetSafeArea( &safeLeft, &safeTop, &safeRight, &safeBottom );\n'
          '\n'
          '\tfor( i = 0; i < MAX_DEATHNOTICES; i++ )\n',
          'death notices: read safe area')

    patch(death,
          '\t\t\tif( !g_iUser1 )\n'
          '\t\t\t{\n'
          '\t\t\t\ty = YRES(DEATHNOTICE_TOP) + 2 + (20 * i);  //!!!\n'
          '\t\t\t}\n'
          '\t\t\telse\n'
          '\t\t\t{\n'
          '\t\t\t\ty = ScreenHeight / 5 + 2 + (20 * i);\n'
          '\t\t\t}\n'
          '\n'
          '\t\t\tint id = (rgDeathNoticeList[i].iId == -1) ? m_HUD_d_skull : rgDeathNoticeList[i].iId;\n'
          '\t\t\tx = ScreenWidth - DrawUtils::ConsoleStringLen(rgDeathNoticeList[i].szVictim) - (gHUD.GetSpriteRect(id).Width());\n',
          '\t\t\tif( !g_iUser1 )\n'
          '\t\t\t{\n'
          '\t\t\t\ty = safeTop + YRES(DEATHNOTICE_TOP) + 2 + (20 * i);  //!!!\n'
          '\t\t\t}\n'
          '\t\t\telse\n'
          '\t\t\t{\n'
          '\t\t\t\ty = safeTop + ScreenHeight / 5 + 2 + (20 * i);\n'
          '\t\t\t}\n'
          '\n'
          '\t\t\tint id = (rgDeathNoticeList[i].iId == -1) ? m_HUD_d_skull : rgDeathNoticeList[i].iId;\n'
          '\t\t\tx = ScreenWidth - safeRight - DrawUtils::ConsoleStringLen(rgDeathNoticeList[i].szVictim) - (gHUD.GetSpriteRect(id).Width());\n',
          'death notices: inside the safe area')

    # ---- status bar (bottom-left)
    status = os.path.join(cl, 'statusbar.cpp')
    patch(status,
          '\tint Y_START = ScreenHeight - YRES(32 + 4);\n'
          '\n'
          '\t// Draw the status bar lines\n',
          '\tint safeLeft, safeTop, safeRight, safeBottom;\n'
          '\tDrawUtils::GetSafeArea( &safeLeft, &safeTop, &safeRight, &safeBottom );\n'
          '\n'
          '\tint Y_START = ScreenHeight - safeBottom - YRES(32 + 4);\n'
          '\n'
          '\t// Draw the status bar lines\n',
          'status bar: read safe area')

    patch(status,
          '\t\tint x = 4;\n'
          '\t\tint y = Y_START - ( 4 + TextHeight * i ); // draw along bottom of screen\n',
          '\t\tint x = safeLeft + 4;\n'
          '\t\tint y = Y_START - ( 4 + TextHeight * i ); // draw along bottom of screen\n',
          'status bar: inside the safe area')

    # ---- HUD timer / scenario (bottom)
    timer = os.path.join(cl, 'hud', 'timer.cpp')
    patch(timer,
          '\tint x = (ScreenWidth - totalWidth) / 2;\n'
          '\tint y = ScreenHeight - 1.5 * gHUD.m_iFontHeight;\n',
          '\tint safeLeft, safeTop, safeRight, safeBottom;\n'
          '\tDrawUtils::GetSafeArea( &safeLeft, &safeTop, &safeRight, &safeBottom );\n'
          '\n'
          '\tint x = (ScreenWidth - totalWidth) / 2;\n'
          '\tint y = ScreenHeight - safeBottom - 1.5 * gHUD.m_iFontHeight;\n',
          'hud timer: above the bottom safe area')

    scenario = os.path.join(cl, 'hud', 'scenario.cpp')
    patch(scenario,
          '\tx = gHUD.m_Timer.m_right + gHUD.m_iFontWidth * 1.5;\n'
          '\ty = ScreenHeight - 1.5 * gHUD.m_iFontHeight - ( m_sprite.rect.Height() - gHUD.m_iFontHeight ) / 2 ;\n',
          '\tint safeLeft, safeTop, safeRight, safeBottom;\n'
          '\tDrawUtils::GetSafeArea( &safeLeft, &safeTop, &safeRight, &safeBottom );\n'
          '\n'
          '\tx = gHUD.m_Timer.m_right + gHUD.m_iFontWidth * 1.5;\n'
          '\ty = ScreenHeight - safeBottom - 1.5 * gHUD.m_iFontHeight - ( m_sprite.rect.Height() - gHUD.m_iFontHeight ) / 2 ;\n',
          'hud scenario: above the bottom safe area')


if __name__ == '__main__':
    main()
