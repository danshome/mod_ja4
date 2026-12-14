# Design

## What it does

1. **Capture.** For each TLS connection, the module adds an input filter between the network and mod_ssl. The filter reads the bytes that Apache already received. It never changes them, asks for more or waits.
2. **Calculate.** Once the ClientHello is complete, it calculates JA4, frees the buffer and removes itself from the connection.
3. **Publish.** For each request, it removes forged `X-JA4*` headers and sets `SSL_JA4`.

OpenSSL alone decides whether a handshake is valid. When the module cannot use one, the connection continues without a fingerprint.

## Running first

ModSecurity runs phase 1 as soon as the request headers are read, at Apache's earliest hook position. A module that publishes a value later is too late, and nothing reports the mistake. So mod_ja4 registers at the same position and names the modules that must follow it:

```c
static const char *const before[] = {
    "mod_security2.c", "mod_headers.c", "mod_setenvif.c", "mod_qos.c", NULL
};
ap_hook_post_read_request(ja4_post_read_request, NULL, before,
                          APR_HOOK_REALLY_FIRST);
```

The order of the `LoadModule` lines does not matter. The tests check both orders.

## Reading hostile input

Anyone can send the bytes that the filter reads, so:

- Every length is checked before it is used, and a field that does not fit ends the capture.
- A handshake may arrive in any number of TLS records and network packets, one byte at a time if need be.
- Empty records are skipped, as OpenSSL does. Otherwise a client could hide its fingerprint with one.
- Memory for each handshake is fixed, at about 16 KB. From a larger message, only the parts that JA4 uses are kept, up to OpenSSL's own limit of 131,396 bytes.
- Sorting takes time in proportion to the number of entries, even for very long lists.
- A value is published whole or not at all.

The unit tests feed the parser split, damaged and oversized handshakes, also under AddressSanitizer on Linux.

## Following the specification

Fingerprints are useful only if they match those from other tools. The module follows FoxIO's [JA4 specification](https://github.com/FoxIO-LLC/ja4/blob/main/technical_details/JA4.md). The tests cover its worked example, which gives `t13d1516h2_8daaf6152771_e5627efa2ab1`, and its examples of unusual ALPN names.

The first character is always `t`, for TLS over TCP, because Apache does not support QUIC.

## Shared counters

The status counters are in shared memory, so that they cover every Apache process. They are updated with atomic operations, without locks. No request waits for another.

## Only JA4

JA4 belongs to a family of methods with different licenses:

- **JA4** is under the BSD 3-Clause license. Anyone may use it for any purpose, and FoxIO states that it has no patent claims on it.
- **The others,** such as JA4S, JA4H, JA4X and JA4L, are called JA4+. They are under the [FoxIO License 1.1](https://github.com/FoxIO-LLC/ja4/blob/main/LICENSE), which does not allow unrestricted commercial use, and FoxIO says that they are patent pending.

Including any of them, even switched off, would limit who can use this module. They also add little here. Where Apache ends the TLS connection, ModSecurity and the access log already see the request headers, and mod_ssl already reports the TLS version and cipher. The client's full list of TLS options is what Apache does not pass on, and that is what JA4 describes.

This section is background, not legal advice.

## Windows first

Windows is tested as thoroughly as Linux and macOS, and it is the only platform with ready-made builds. They target Windows Server 2019 (`_WIN32_WINNT=0x0A00`, `NTDDI_VERSION=0x0A000006`), so that no newer Windows function is used by accident.
