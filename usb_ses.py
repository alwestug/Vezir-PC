import os
"""Vezir'in penceresiz Windows testi için yerel USB kamera ve ses girişleri."""
import ctypes as c
import uuid
import time
import cv2
import numpy as np
from ctypes import wintypes as w


def kameralar():
    # DirectShow cihazlarını OpenCV'nin CAP_DSHOW sırasıyla, kamera açmadan listele.
    ptr = c.c_void_p
    def guid(s):
        return (c.c_byte * 16).from_buffer_copy(uuid.UUID(s).bytes_le)
    def call(obj, i, *args):
        addr = c.cast(obj, c.POINTER(c.POINTER(ptr)))[0][i]
        return c.WINFUNCTYPE(c.c_long, ptr, *(type(a) for a in args))(addr)(obj, *args)
    def ref(p):
        return c.cast(c.byref(p), ptr)
    ole = c.windll.ole32
    init = ole.CoInitialize(None)
    dev, enum = ptr(), ptr()
    names = []
    try:
        if ole.CoCreateInstance(guid('62be5d10-60eb-11d0-bd3b-00a0c911ce86'), None, 1,
                                guid('29840822-5b84-11d0-bd3b-00a0c911ce86'), ref(dev)):
            return names
        if call(dev, 3, guid('860bb310-5d01-11d0-bd3b-00a0c911ce86'), ref(enum), w.DWORD(0)):
            return names
        item = ptr()
        while call(enum, 3, w.ULONG(1), ref(item), ptr()) == 0:
            bag = ptr()
            name = ''
            try:
                if not call(item, 9, ptr(), ptr(), guid('55272a00-42cb-11ce-8135-00aa004bb851'), ref(bag)):
                    variant = (c.c_uint64 * 3)()
                    if not call(bag, 3, c.c_wchar_p('FriendlyName'), ref(variant), ptr()):
                        if variant[0] & 65535 == 8:
                            name = c.wstring_at(variant[1])
                        c.windll.oleaut32.VariantClear(ref(variant))
            finally:
                if bag: call(bag, 2)
                call(item, 2)
            names.append(name)
    finally:
        if enum: call(enum, 2)
        if dev: call(dev, 2)
        if init >= 0: ole.CoUninitialize()
    return names


def medya_kameralari():
    # CAP_MSMF sırası DirectShow'dan farklı olabilir.
    ptr = c.c_void_p
    def guid(s):
        return (c.c_byte * 16).from_buffer_copy(uuid.UUID(s).bytes_le)
    def call(obj, i, *args):
        addr = c.cast(obj, c.POINTER(c.POINTER(ptr)))[0][i]
        return c.WINFUNCTYPE(c.c_long, ptr, *(type(a) for a in args))(addr)(obj, *args)
    def ref(p):
        return c.cast(c.byref(p), ptr)
    mf = c.windll.mfplat
    ole = c.windll.ole32
    init = ole.CoInitializeEx(None,0)
    attr, devices, count = ptr(), c.POINTER(ptr)(), w.DWORD()
    names = []
    if mf.MFStartup(0x20070, 0):
        if init >= 0: ole.CoUninitialize()
        return []
    try:
        if mf.MFCreateAttributes(c.byref(attr), 1): return []
        if call(attr,24,guid('c60ac5fe-252a-478f-a0ef-bc8fa5f7cad3'),
                guid('8ac3587a-4ae7-42d8-99e0-0a6013eef90f')): return []
        if c.windll.mf.MFEnumDeviceSources(attr,c.byref(devices),c.byref(count)): return []
        for i in range(count.value):
            name = c.create_unicode_buffer(512)
            call(ptr(devices[i]),12,guid('60d0e559-52f8-4fa2-bbce-acdb34a8ec01'),
                 c.cast(name,ptr),w.DWORD(512),ptr())
            names.append(name.value)
        return names
    finally:
        if devices:
            for i in range(count.value): call(ptr(devices[i]),2)
            ole.CoTaskMemFree(devices)
        if attr: call(attr,2)
        mf.MFShutdown()
        if init >= 0: ole.CoUninitialize()


def _en_iyi_goruntu(cap):
    """Açılıştaki kare hızından yükseği destekleniyorsa 1080p'de en yüksek FPS'e çek (en iyi çaba)."""
    try:
        cap.set(cv2.CAP_PROP_FRAME_WIDTH, 1920)
        cap.set(cv2.CAP_PROP_FRAME_HEIGHT, 1080)
        en = float(cap.get(cv2.CAP_PROP_FPS) or 0)
        for hedef in (60.0, 90.0, 120.0, 240.0):
            if cap.set(cv2.CAP_PROP_FPS, hedef):
                simdi = float(cap.get(cv2.CAP_PROP_FPS) or 0)
                if simdi > en:
                    en = simdi
    except Exception:
        pass
    return cap


def kamera(msmf=True):
    names = medya_kameralari() if msmf else kameralar()
    idx = next((i for i, n in enumerate(names) if n==os.environ.get('VEZIR_KAMERA')), None)
    if idx is None:
        raise OSError('USB Camera bulunamadı')
    cap = cv2.VideoCapture(idx, cv2.CAP_MSMF if msmf else cv2.CAP_DSHOW)
    if not cap.isOpened():
        raise OSError('USB Camera kullanımda veya erişim kapalı')
    return _en_iyi_goruntu(cap)


class Header(c.Structure):
    _fields_ = [('data', c.c_void_p), ('length', w.DWORD), ('recorded', w.DWORD),
                ('user', c.c_size_t), ('flags', w.DWORD), ('loops', w.DWORD),
                ('next', c.c_void_p), ('reserved', c.c_size_t)]


class Mikrofon:
    def __init__(self):
        self.handle = c.c_void_p()
        self.dll = c.windll.winmm
        fmt = (c.c_uint16 * 9)(1, 1, 16000, 0, 32000, 0, 2, 16, 0)
        self.check(self.dll.waveInOpen(c.byref(self.handle), -1, fmt, 0, 0, 0))
        self.blocks = []
        self.pos = 0
        try:
            for _ in range(24):
                buf = c.create_string_buffer(1600)
                hdr = Header(c.addressof(buf), len(buf))
                self.run(self.dll.waveInPrepareHeader, hdr)
                self.blocks.append((buf, hdr))
                self.run(self.dll.waveInAddBuffer, hdr)
            self.check(self.dll.waveInStart(self.handle))
        except Exception:
            self.close()
            raise

    def check(self, code):
        if code:
            raise OSError('Mikrofon hatası %d' % code)

    def run(self, fn, hdr):
        self.check(fn(self.handle, c.byref(hdr), c.sizeof(hdr)))

    def read(self):
        buf, hdr = self.blocks[self.pos]
        if not hdr.flags & 1:
            time.sleep(.01)
            return None
        chunk = buf.raw[:hdr.recorded]
        self.run(self.dll.waveInAddBuffer, hdr)
        self.pos = (self.pos + 1) % len(self.blocks)
        return chunk

    def close(self):
        if self.handle:
            self.dll.waveInReset(self.handle)
            for buf, hdr in self.blocks:
                self.dll.waveInUnprepareHeader(self.handle, c.byref(hdr), c.sizeof(hdr))
            self.dll.waveInClose(self.handle)
            self.handle = None


if __name__ == '__main__':
    print(kameralar(), flush=True)
