// What both plugins tell Resolume about themselves, versioned with the app: APP_VERSION from
// app_state.py and the commit built (MoireVersion.h, written by CMakeLists.txt). The about
// text, "Magic Moire Studio <version> (<commit>)", is how tools/install_plugins.ps1 tells
// which version an installed DLL is, so keep that shape.
#pragma once
#include <FFGLSDK.h>
#include "MoireVersion.h"

#define MOIRE_ABOUT "Magic Moire Studio " MOIRE_VERSION " (" MOIRE_BUILD ")"

inline ffglqs::PluginInfo MoireInfo( const char* id, const char* name, const char* description )
{
	ffglqs::PluginInfo info( id, name );
	info.majorVersion = MOIRE_VERSION_MAJOR;
	info.minorVersion = MOIRE_VERSION_MINOR;
	info.description  = description;
	info.about        = MOIRE_ABOUT;
	return info;
}
