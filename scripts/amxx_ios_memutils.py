#!/usr/bin/env python3
"""iOS patch for AMX Mod X public/memtools/MemoryUtils.cpp.

iOS has no Gestalt() and no nlist(). dyld gives the loaded image list with
_dyld_image_count() / _dyld_get_image_header() (in <mach-o/dyld.h>).

usage: amxx_ios_memutils.py <amxmodx dir>
"""
import os
import sys


def replace_once(s, old, new, what):
    if new in s:
        return s
    n = s.count(old)
    if n != 1:
        sys.exit(f'[fail] {what}: expected 1 match, found {n}')
    return s.replace(old, new)


def main():
    # public/memtools/MemoryUtils.cpp: iOS has no Gestalt() or nlist();
    # dyld gives the process image list directly
    if len(sys.argv) != 2:
        sys.exit('usage: amxx_ios_memutils.py <amxmodx dir>')
    mu = os.path.join(sys.argv[1], 'public', 'memtools', 'MemoryUtils.cpp')
    if os.path.exists(mu):
        with open(mu) as f:
            s = f.read()
        s = replace_once(s,
                         '\t#include <mach-o/nlist.h>\n',
                         '\t#include <mach-o/nlist.h>\n'
                         '\t#include <TargetConditionals.h>\n'
                         '\t#if TARGET_OS_IPHONE\n'
                         '\t#include <mach-o/dyld.h>\n'
                         '\t#include <stdlib.h>\n'
                         '\t#endif\n',
                         'MemoryUtils.cpp: dyld_priv include')
        old_ctor = (
            '#if defined(__APPLE__)\n'
            '\tGestalt(gestaltSystemVersionMajor, &m_OSXMajor);\n'
            '\tGestalt(gestaltSystemVersionMinor, &m_OSXMinor);\n'
            '\n'
            '\t/* Get pointer to struct that describes all loaded mach-o images in process */\n'
            '\tif ((m_OSXMajor == 10 && m_OSXMinor >= 6) || m_OSXMajor > 10)\n'
            '\t{\n'
            '\t\ttask_dyld_info_data_t dyld_info;\n'
            '\t\tmach_msg_type_number_t count = TASK_DYLD_INFO_COUNT;\n'
            '\t\ttask_info(mach_task_self(), TASK_DYLD_INFO, (task_info_t)&dyld_info, &count);\n'
            '\t\tm_ImageList = (struct dyld_all_image_infos *)dyld_info.all_image_info_addr;\n'
            '\t}\n'
            '\telse\n'
            '\t{\n'
            '\t\tstruct nlist list[2];\n'
            '\t\tmemset(list, 0, sizeof(list));\n'
            '\t\tlist[0].n_un.n_name = (char *)"_dyld_all_image_infos";\n'
            '\t\tnlist("/usr/lib/dyld", list);\n'
            '\t\tm_ImageList = (struct dyld_all_image_infos *)list[0].n_value;\n'
            '\t}\n'
            '#endif\n')
        new_ctor = (
            '#if defined(__APPLE__) && TARGET_OS_IPHONE\n'
            '\t/* iOS: no Gestalt(), no nlist(); build the image list from dyld */\n'
            '\tuint32_t n;\n'
            '\tstruct dyld_all_image_infos *ilist;\n'
            '\tstruct dyld_image_info *iinfo;\n'
            '\tm_OSXMajor = 10;\n'
            '\tm_OSXMinor = 6;\n'
            '\tn = _dyld_image_count();\n'
            '\tilist = (struct dyld_all_image_infos *)calloc(1, sizeof(*ilist) + n * sizeof(*iinfo));\n'
            '\tiinfo = (struct dyld_image_info *)(ilist + 1);\n'
            '\tfor (uint32_t i = 0; i < n; i++)\n'
            '\t{\n'
            '\t\tiinfo[i].imageLoadAddress = (const struct mach_header *)_dyld_get_image_header(i);\n'
            '\t\tiinfo[i].imageFilePath = _dyld_get_image_name(i);\n'
            '\t\tiinfo[i].imageFileModDate = 0;\n'
            '\t}\n'
            '\tilist->infoArrayCount = n;\n'
            '\tilist->infoArray = iinfo;\n'
            '\tm_ImageList = ilist;\n'
            '#elif defined(__APPLE__)\n'
            '\tGestalt(gestaltSystemVersionMajor, &m_OSXMajor);\n'
            '\tGestalt(gestaltSystemVersionMinor, &m_OSXMinor);\n'
            '\n'
            '\t/* Get pointer to struct that describes all loaded mach-o images in process */\n'
            '\tif ((m_OSXMajor == 10 && m_OSXMinor >= 6) || m_OSXMajor > 10)\n'
            '\t{\n'
            '\t\ttask_dyld_info_data_t dyld_info;\n'
            '\t\tmach_msg_type_number_t count = TASK_DYLD_INFO_COUNT;\n'
            '\t\ttask_info(mach_task_self(), TASK_DYLD_INFO, (task_info_t)&dyld_info, &count);\n'
            '\t\tm_ImageList = (struct dyld_all_image_infos *)dyld_info.all_image_info_addr;\n'
            '\t}\n'
            '\telse\n'
            '\t{\n'
            '\t\tstruct nlist list[2];\n'
            '\t\tmemset(list, 0, sizeof(list));\n'
            '\t\tlist[0].n_un.n_name = (char *)"_dyld_all_image_infos";\n'
            '\t\tnlist("/usr/lib/dyld", list);\n'
            '\t\tm_ImageList = (struct dyld_all_image_infos *)list[0].n_value;\n'
            '\t}\n'
            '#endif\n')
        if 'TARGET_OS_IPHONE' not in s or '_dyld_image_count' not in s:
            s = replace_once(s, old_ctor, new_ctor, 'MemoryUtils.cpp: iOS constructor')
            with open(mu, 'w') as f:
                f.write(s)
            print('[ok]   MemoryUtils.cpp: iOS image list')



if __name__ == '__main__':
    main()
