#!/usr/bin/python3
"""Verify a real Mali OpenCL kernel, without accepting a CPU fallback."""
import argparse
import ctypes as C
import json
import os
from pathlib import Path


def check(library):
    lib = C.CDLL(library)
    ptr, uint, integer, size = C.c_void_p, C.c_uint, C.c_int, C.c_size_t

    def fn(name, result, *args):
        f = getattr(lib, name)
        f.restype, f.argtypes = result, list(args)
        return f

    def ok(code):
        if code:
            raise RuntimeError(f'OpenCL error {code}')

    platforms = fn('clGetPlatformIDs', integer, uint, C.POINTER(ptr), C.POINTER(uint))
    devices = fn('clGetDeviceIDs', integer, ptr, C.c_ulong, uint, C.POINTER(ptr), C.POINTER(uint))
    info = fn('clGetDeviceInfo', integer, ptr, uint, size, ptr, C.POINTER(size))
    platform, device, count, error = ptr(), ptr(), uint(), integer()
    ok(platforms(1, C.byref(platform), C.byref(count)))
    ok(devices(platform, 4, 1, C.byref(device), C.byref(count)))  # GPU only

    def text(key):
        length = size()
        ok(info(device, key, 0, None, C.byref(length)))
        value = C.create_string_buffer(length.value)
        ok(info(device, key, length, value, None))
        return value.value.decode()

    name = text(0x102b)
    if 'Mali' not in name:
        raise RuntimeError(f'Expected Mali hardware, got {name}')
    context = fn('clCreateContext', ptr, ptr, uint, C.POINTER(ptr), ptr, ptr, C.POINTER(integer))(
        None, 1, C.byref(device), None, None, C.byref(error))
    ok(error.value)
    objects = [('clReleaseContext', context)]
    try:
        queue = fn('clCreateCommandQueue', ptr, ptr, ptr, C.c_ulong, C.POINTER(integer))(
            context, device, 0, C.byref(error))
        ok(error.value); objects.append(('clReleaseCommandQueue', queue))
        n = 65536
        values = (C.c_float * n)(*range(n))
        buffer = fn('clCreateBuffer', ptr, ptr, C.c_ulong, size, ptr, C.POINTER(integer))(
            context, 1 | 32, C.sizeof(values), values, C.byref(error))
        ok(error.value); objects.append(('clReleaseMemObject', buffer))
        source = C.c_char_p(b'__kernel void transform(__global float *p) {'
                              b'int i=get_global_id(0); p[i]=p[i]*2.0f+1.0f; }')
        program = fn('clCreateProgramWithSource', ptr, ptr, uint, C.POINTER(C.c_char_p),
                     C.POINTER(size), C.POINTER(integer))(
                         context, 1, C.byref(source), None, C.byref(error))
        ok(error.value); objects.append(('clReleaseProgram', program))
        code = fn('clBuildProgram', integer, ptr, uint, C.POINTER(ptr), C.c_char_p, ptr, ptr)(
            program, 1, C.byref(device), b'', None, None)
        if code:
            log = C.create_string_buffer(16384)
            fn('clGetProgramBuildInfo', integer, ptr, ptr, uint, size, ptr, C.POINTER(size))(
                program, device, 0x1183, len(log), log, None)
            raise RuntimeError(f'OpenCL build {code}: {log.value.decode(errors="replace")}')
        kernel = fn('clCreateKernel', ptr, ptr, C.c_char_p, C.POINTER(integer))(
            program, b'transform', C.byref(error))
        ok(error.value); objects.append(('clReleaseKernel', kernel))
        argument = ptr(buffer)
        ok(fn('clSetKernelArg', integer, ptr, uint, size, ptr)(kernel, 0, C.sizeof(argument), C.byref(argument)))
        work = size(n)
        ok(fn('clEnqueueNDRangeKernel', integer, ptr, ptr, uint, C.POINTER(size),
              C.POINTER(size), C.POINTER(size), uint, ptr, ptr)(
                  queue, kernel, 1, None, C.byref(work), None, 0, None, None))
        ok(fn('clEnqueueReadBuffer', integer, ptr, ptr, uint, size, size, ptr, uint, ptr, ptr)(
            queue, buffer, 1, 0, C.sizeof(values), values, 0, None, None))
        if any(value != i * 2 + 1 for i, value in enumerate(values)):
            raise RuntimeError('GPU readback mismatch')
        return {'device': name, 'driver': text(0x102d), 'opencl': text(0x102f),
                'elements': n, 'kernel_execution_and_readback': 'PASS'}
    finally:
        for name, value in reversed(objects):
            fn(name, integer, ptr)(value)


def check_gles(library):
    """Render to a small offscreen FBO; never take over the active display."""
    lib = C.CDLL(library)
    ptr, integer, uint = C.c_void_p, C.c_int, C.c_uint

    def fn(name, result, *args):
        f = getattr(lib, name)
        f.restype, f.argtypes = result, list(args)
        return f

    def require(value, operation):
        if not value:
            error = fn('eglGetError', integer)()
            raise RuntimeError(f'{operation} failed: EGL 0x{error:x}')
        return value

    card = Path('/dev/dri/by-path/platform-display-subsystem-card')
    fd = os.open(str(card) if card.exists() else '/dev/dri/card0', os.O_RDWR)
    gbm = fn('gbm_create_device', ptr, integer)(fd)
    display = context = None
    try:
        require(gbm, 'gbm_create_device')
        get_proc = fn('eglGetProcAddress', ptr, C.c_char_p)
        address = require(get_proc(b'eglGetPlatformDisplayEXT'), 'platform display entrypoint')
        get_display = C.CFUNCTYPE(ptr, uint, ptr, C.POINTER(integer))(address)
        display = require(get_display(0x31d7, gbm, None), 'GBM EGL display')
        major, minor = integer(), integer()
        require(fn('eglInitialize', uint, ptr, C.POINTER(integer), C.POINTER(integer))(
            display, C.byref(major), C.byref(minor)), 'eglInitialize')
        attrs = (integer * 3)(0x3040, 4, 0x3038)
        config, count = ptr(), integer()
        require(fn('eglChooseConfig', uint, ptr, C.POINTER(integer), C.POINTER(ptr),
                   integer, C.POINTER(integer))(display, attrs, C.byref(config), 1,
                                               C.byref(count)), 'eglChooseConfig')
        require(count.value, 'EGL config count')
        require(fn('eglBindAPI', uint, uint)(0x30a0), 'GLES API')
        context_attrs = (integer * 3)(0x3098, 2, 0x3038)
        context = require(fn('eglCreateContext', ptr, ptr, ptr, ptr, C.POINTER(integer))(
            display, config, None, context_attrs), 'eglCreateContext')
        require(fn('eglMakeCurrent', uint, ptr, ptr, ptr, ptr)(display, None, None, context),
                'surfaceless context')
        renderer = fn('glGetString', C.c_char_p, uint)(0x1f01).decode()
        version = fn('glGetString', C.c_char_p, uint)(0x1f02).decode()
        if 'Mali' not in renderer:
            raise RuntimeError(f'Expected Mali renderer, got {renderer}')
        texture, framebuffer = uint(), uint()
        fn('glGenTextures', None, integer, C.POINTER(uint))(1, C.byref(texture))
        fn('glBindTexture', None, uint, uint)(0x0de1, texture)
        fn('glTexImage2D', None, uint, integer, integer, integer, integer, integer,
           uint, uint, ptr)(0x0de1, 0, 0x1908, 4, 4, 0, 0x1908, 0x1401, None)
        fn('glGenFramebuffers', None, integer, C.POINTER(uint))(1, C.byref(framebuffer))
        fn('glBindFramebuffer', None, uint, uint)(0x8d40, framebuffer)
        fn('glFramebufferTexture2D', None, uint, uint, uint, uint, integer)(
            0x8d40, 0x8ce0, 0x0de1, texture, 0)
        if fn('glCheckFramebufferStatus', uint, uint)(0x8d40) != 0x8cd5:
            raise RuntimeError('Incomplete GLES framebuffer')
        fn('glClearColor', None, C.c_float, C.c_float, C.c_float, C.c_float)(1, 0, 0, 1)
        fn('glClear', None, uint)(0x4000)
        fn('glFinish', None)()
        pixel = (C.c_ubyte * 4)()
        fn('glReadPixels', None, integer, integer, integer, integer, uint, uint, ptr)(
            0, 0, 1, 1, 0x1908, 0x1401, pixel)
        if list(pixel) != [255, 0, 0, 255]:
            raise RuntimeError(f'GLES readback mismatch: {list(pixel)}')
        return {'renderer': renderer, 'version': version, 'pixel': list(pixel),
                'offscreen_render_and_readback': 'PASS'}
    finally:
        if display and context:
            fn('eglMakeCurrent', uint, ptr, ptr, ptr, ptr)(display, None, None, None)
            fn('eglDestroyContext', uint, ptr, ptr)(display, context)
        if display:
            fn('eglTerminate', uint, ptr)(display)
        if gbm:
            fn('gbm_device_destroy', None, ptr)(gbm)
        os.close(fd)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--library', default='/opt/honghe/libmali/libmali.so.1')
    parser.add_argument('--api', choices=['opencl', 'gles', 'all'], default='all')
    args = parser.parse_args()
    results = {}
    if args.api in ['opencl', 'all']:
        results['opencl'] = check(args.library)
    if args.api in ['gles', 'all']:
        results['gles'] = check_gles(args.library)
    print(json.dumps(results, indent=2))
