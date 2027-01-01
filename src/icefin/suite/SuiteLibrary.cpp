#include "SuiteLibrary.h"
#include <dlfcn.h>

namespace Icefin::Suite
{
const char* soname(Library lib)
{
#ifdef ICEFIN_ICECAPS_SONAME
  Q_UNUSED(lib)
  return ICEFIN_ICECAPS_SONAME;
#else
  switch (lib) {
  case Library::AudioCaps: return "libaudiocaps.so.1";
  case Library::DisplayCaps: return "libdisplaycaps.so.1";
  case Library::InputCaps: return "libinputcaps.so.1";
  }
  return "";
#endif
}

void* open(Library lib, QString* error)
{
  void* h = dlopen(soname(lib), RTLD_NOW | RTLD_LOCAL);
  if (!h && error) *error = QString::fromUtf8(dlerror());
  return h;
}

void close(void* handle)
{
  if (handle) dlclose(handle);  // dlopen counts references, so a shared IceCaps handle stays open for the other caller
}
}
