# NOTICE — Legal and Attribution

## What this library is

`hgc-laser` is an independent Python implementation of the communication
protocol for HG-C series laser displacement sensors.

## What this library is NOT

- It does **not** contain any source code from the vendor or from the
  `LaserPoint.exe` application.
- It does **not** reproduce any vendor binary, resource, or configuration file.
- It was **not** created by decompiling or disassembling any vendor software.

## Evidence basis

This library was written from two publicly available sources only:

1. **HG-C series laser displacement sensor manual** (publicly distributed by
   the manufacturer) — provides the complete Modbus RTU register map,
   function code usage (FC03 / FC10), and example frames.

2. **Modbus RTU specification** (IEC 61158 / Modbus.org) — a standard open
   industrial protocol with no licensing restrictions on implementation.

The only interaction with the vendor binary (`LaserPoint.exe`) was passive
static-string observation — reading printable ASCII strings already present
in the compiled binary — to confirm that the application uses the standard
Qt Modbus RTU stack. No proprietary logic was extracted or reproduced.

## Protocol

Modbus RTU is an open, royalty-free standard. Implementing a Modbus RTU
client in Python creates no intellectual-property obligations toward any
sensor manufacturer.

## Safety disclaimer

This library is provided for interoperability and research purposes.
Users are responsible for complying with applicable hardware safety
requirements (laser safety class, interlocks, warm-up procedures) and local
regulations when operating laser equipment. Do not use this library as a
safety device or for human safety protection.
