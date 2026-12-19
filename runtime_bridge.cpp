#define PY_SSIZE_T_CLEAN
#include <Python.h>

#include "runtime_bridge.h"

#include <array>
#include <string>

namespace {

void LogPythonError(HeroLog log) {
    PyObject* error = PyErr_GetRaisedException();
    PyObject* message = error ? PyObject_Str(error) : nullptr;
    const char* utf8 = message ? PyUnicode_AsUTF8(message) : nullptr;
    log(utf8 ? utf8 : "The appearance converter did not return valid buffers");
    Py_XDECREF(message);
    Py_XDECREF(error);
    PyErr_Clear();
}

bool Initialize(const std::wstring& home, HeroLog log) {
    if (Py_IsInitialized()) {
        log("The private Python interpreter is already in use");
        return false;
    }
    PyConfig config;
    PyConfig_InitIsolatedConfig(&config);
    config.site_import = 0;
    config.write_bytecode = 0;
    config.configure_c_stdio = 0;
    config.install_signal_handlers = 0;
    config.module_search_paths_set = 1;
    PyStatus status = PyConfig_SetString(&config, &config.home, home.c_str());
    for (const wchar_t* folder : {L"Lib", L"DLLs", L"tools", L"packages"}) {
        if (PyStatus_Exception(status)) break;
        const std::wstring path = home + L"\\" + folder;
        status = PyWideStringList_Append(&config.module_search_paths, path.c_str());
    }
    if (!PyStatus_Exception(status)) status = Py_InitializeFromConfig(&config);
    const bool ok = !PyStatus_Exception(status);
    if (!ok) log(status.err_msg ? status.err_msg : "Could not initialize the appearance converter");
    PyConfig_Clear(&config);
    return ok;
}

bool Convert(const wchar_t* game, HeroPublish publish, HeroLog log) {
    PyObject* module = PyImport_ImportModule("runtime_session");
    PyObject* prepare = module ? PyObject_GetAttrString(module, "prepare_for_game") : nullptr;
    PyObject* path = prepare ? PyUnicode_FromWideChar(game, -1) : nullptr;
    PyObject* result = path ? PyObject_CallOneArg(prepare, path) : nullptr;
    bool ok = result && PyTuple_Check(result) && PyTuple_GET_SIZE(result) == 6;
    std::array<const char*, 5> data{};
    std::array<size_t, 5> sizes{};
    for (size_t i = 0; ok && i < data.size(); ++i) {
        char* begin = nullptr;
        Py_ssize_t length = 0;
        ok = PyBytes_AsStringAndSize(PyTuple_GET_ITEM(result, i), &begin, &length) == 0;
        data[i] = begin;
        sizes[i] = static_cast<size_t>(length);
    }
    if (ok) {
        const char* report = PyUnicode_AsUTF8(PyTuple_GET_ITEM(result, 5));
        ok = report && publish(data.data(), sizes.data());
        if (ok) log(report);
    }
    if (!ok) LogPythonError(log);
    Py_XDECREF(result);
    Py_XDECREF(path);
    Py_XDECREF(prepare);
    Py_XDECREF(module);
    return ok;
}

} // namespace

extern "C" __declspec(dllexport) bool __cdecl HeroConvertAppearance(
    const wchar_t* game, const wchar_t* directory, HeroPublish publish, HeroLog log) noexcept {
    bool initialized = false;
    bool converted = false;
    try {
        initialized = Initialize(directory, log);
        converted = initialized && Convert(game, publish, log);
    } catch (...) {
        log("The embedded converter could not finish");
    }
    if (initialized) Py_FinalizeEx();
    return converted;
}
