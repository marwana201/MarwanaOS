"""Windows virtual-desktop info via IVirtualDesktopManagerInternal.

Undocumented shell COM — GUIDs/vtable per MScholtes/VirtualDesktop and
the logitech-ipc-protocol 24H2 notes. Raw vtable calls via ctypes keep
this independent of comtypes interface quirks.

Everything is guarded — any failure yields ``None`` and callers hide
the indicator rather than crash.

Exposes ``(current_index_1based, total_count)``.
"""
from __future__ import annotations

try:
    import ctypes
    import uuid
    from ctypes import wintypes

    _ole32 = ctypes.windll.ole32
    _ole32.CoInitialize(None)

    CLSCTX_ALL = 0x17  # INPROC_SERVER | INPROC_HANDLER | LOCAL_SERVER

    _CLSID_IMMERSIVE_SHELL = "C2F03A33-21F5-47FA-B4BB-156362A2F239"
    _IID_IServiceProvider = "6D5140C1-7436-11CE-8034-00AA006009FA"
    # CLSID_VirtualDesktopManagerInternal — the *service* GUID for
    # IServiceProvider::QueryService (NOT an IID).
    _SID_VDMInternal = "C5E0CDCA-7B6E-41B2-9FC4-D93975CC467B"
    # Candidate IIDs for IVirtualDesktopManagerInternal across builds.
    _IID_CANDIDATES = [
        "53F5CA0B-158F-4124-900C-057158060B27",  # Win11 24H2/25H2
        "F31574D6-B682-4CDC-BD56-1827860ABEC6",  # Win10 1809+
        "AF8DA486-95BB-4460-B3B7-6E7A6B2962B5",  # older Insider
    ]
    _IID_IVirtualDesktop = "3F07F4BE-B107-441A-AF0F-39D82529072C"

    _HRESULT = ctypes.c_long
    _PFN = ctypes.WINFUNCTYPE

    _internal = None
    _checked = False

    def _guid(guid_str: str):
        """Canonical GUID string -> 16-byte buffer in memory layout."""
        return ctypes.create_string_buffer(
            uuid.UUID(guid_str).bytes_le, 16)

    def _vfunc(obj, index, restype, *argtypes):
        vtbl = ctypes.cast(obj, ctypes.POINTER(
            ctypes.POINTER(ctypes.c_void_p))).contents
        proto = _PFN(restype, ctypes.c_void_p, *argtypes)
        return proto(vtbl[index])

    def _get_internal():
        global _internal, _checked
        if _checked:
            return _internal
        _checked = True
        try:
            sp = ctypes.c_void_p()
            hr = _ole32.CoCreateInstance(
                ctypes.byref(_guid(_CLSID_IMMERSIVE_SHELL)), None,
                CLSCTX_ALL,
                ctypes.byref(_guid(_IID_IServiceProvider)),
                ctypes.byref(sp))
            if hr != 0 or not sp.value:
                return None
            # IServiceProvider::QueryService is vfunc index 3:
            # HRESULT QueryService(REFGUID service, REFIID riid, void** ppv)
            qs = _vfunc(sp.value, 3, _HRESULT,
                        ctypes.c_void_p, ctypes.c_void_p,
                        ctypes.POINTER(ctypes.c_void_p))
            service = _guid(_SID_VDMInternal)
            for iid_str in _IID_CANDIDATES:
                iid = _guid(iid_str)
                out = ctypes.c_void_p()
                try:
                    hr = qs(sp.value, ctypes.byref(service),
                            ctypes.byref(iid), ctypes.byref(out))
                except Exception:
                    continue
                if hr == 0 and out.value:
                    _internal = out
                    return _internal
            return None
        except Exception:
            return None

    def desktops() -> tuple[int, int] | None:
        """``(current_index_1based, total_count)`` or None."""
        try:
            mgr = _get_internal()
            if mgr is None or not mgr.value:
                return None
            obj = mgr.value
            # IVirtualDesktopManagerInternal vtable (IUnknown = 0..2):
            #   3 GetCount(UINT*)         6 GetCurrentDesktop(IVD**)
            #   7 GetDesktops(IObjectArray**)
            count = wintypes.UINT(0)
            get_count = _vfunc(obj, 3, _HRESULT,
                               ctypes.POINTER(wintypes.UINT))
            if get_count(obj, ctypes.byref(count)) != 0 or count.value == 0:
                return None
            cur = ctypes.c_void_p()
            get_cur = _vfunc(obj, 6, _HRESULT,
                             ctypes.POINTER(ctypes.c_void_p))
            if get_cur(obj, ctypes.byref(cur)) != 0 or not cur.value:
                return (1, int(count.value))
            arr = ctypes.c_void_p()
            get_arr = _vfunc(obj, 7, _HRESULT,
                             ctypes.POINTER(ctypes.c_void_p))
            if get_arr(obj, ctypes.byref(arr)) != 0 or not arr.value:
                return (1, int(count.value))
            # IObjectArray vtable: 3 GetCount(int*)  4 GetAt(uint, REFIID, void**)
            n = ctypes.c_int(0)
            _vfunc(arr.value, 3, _HRESULT,
                   ctypes.POINTER(ctypes.c_int))(arr.value, ctypes.byref(n))
            get_at = _vfunc(arr.value, 4, _HRESULT, wintypes.UINT,
                            ctypes.c_void_p, ctypes.POINTER(ctypes.c_void_p))
            iid_vd = _guid(_IID_IVirtualDesktop)
            idx = 1
            for i in range(min(n.value, int(count.value))):
                p = ctypes.c_void_p()
                try:
                    if get_at(arr.value, i, ctypes.byref(iid_vd),
                              ctypes.byref(p)) != 0 or not p.value:
                        continue
                except Exception:
                    continue
                if p.value == cur.value:
                    idx = i + 1
                    break
            return (idx, int(count.value))
        except Exception:
            return None

except Exception:  # ctypes/COM setup failed
    def desktops() -> tuple[int, int] | None:
        return None
