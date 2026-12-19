#pragma once

#include <cstddef>

using HeroPublish = bool (__cdecl*)(const char* const*, const size_t*);
using HeroLog = void (__cdecl*)(const char*);
using HeroConvert = bool (__cdecl*)(const wchar_t*, const wchar_t*, HeroPublish, HeroLog);
