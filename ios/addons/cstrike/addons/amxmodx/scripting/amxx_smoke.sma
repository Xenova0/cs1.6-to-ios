// amxx_smoke.sma - small AMX Mod X core test plugin for the iOS port.
// Compile with the 1.10 amxxpc in GitHub Actions (scripts/build.sh).
// Console command: amx_smoke
#include <amxmodx>

public plugin_init()
{
    register_plugin("AMXX iOS smoke test", "1.0", "cs16-ios");
    register_clcmd("amx_smoke", "cmd_smoke");
}

public cmd_smoke(id)
{
    client_print(id, print_console, "[AMXX] core plugin is running on iOS");
    return PLUGIN_HANDLED;
}
