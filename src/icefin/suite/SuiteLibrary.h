// Icefin: the one place IceSuite's capability libraries are loaded (D67). Development and nightly builds load each
// library on its own (AudioCaps, DisplayCaps, InputCaps) to test it in IceFin; 2.0 ships on IceCaps, the combined
// library, and switching is a relink (the IceCaps plan's P4): configure with -DICEFIN_ICECAPS_SONAME=<soname> and every
// library resolves to that one. The callers keep their own symbol tables (ac_*, dc_*, inc_*), which IceCaps exports unchanged.
#pragma once
#include <QString>

namespace Icefin::Suite
{
enum class Library { AudioCaps, DisplayCaps, InputCaps };

// The soname loaded for `lib`: its own ("libaudiocaps.so.1", "libdisplaycaps.so.1", "libinputcaps.so.1"), or IceCaps' when built with
// ICEFIN_ICECAPS_SONAME.
const char* soname(Library lib);

// dlopen(soname(lib), RTLD_NOW | RTLD_LOCAL); nullptr with the reason in *error. Each open is matched by close().
void* open(Library lib, QString* error = nullptr);
void close(void* handle);
}
