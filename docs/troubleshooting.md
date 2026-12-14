# Troubleshooting

## Common problems

| Problem | What to check |
|---|---|
| The log shows `-` for every HTTPS request | Does Apache itself end the TLS connection? Is `JA4Enable On` in the [first virtual host](configuration.md#several-virtual-hosts-on-one-address) of that address and port? Set `LogLevel ja4:debug` to see the reason. |
| Only some requests have no fingerprint | Plain HTTP never has one. For HTTPS, see the [known limits](#known-limits). |
| ModSecurity does not see the value | Is `mod_unique_id` loaded? Is the rule engine on? Does the rule use `ENV:SSL_JA4`? |
| Every visitor has the same fingerprint | A proxy, CDN or load balancer ends the TLS connection, and you see its fingerprint. |
| Apache does not start | Run `httpd -t`. Look for a wrong module path, a module loaded twice, an unknown `JA4` directive or a component older than the [minimum](../README.md#requirements). |
| "Cannot load modules/mod_ja4.so" on Windows | The Visual C++ runtime is missing or too old, or the module and Apache are not both x64. |
| An application gets no `X-JA4` header | Is `JA4InjectHeaders On` in that virtual host? |

## Status counters

With mod_status loaded, `/server-status` has a mod_ja4 section. `/server-status?auto` gives the same as plain text for monitoring tools. The page shows totals only, never a fingerprint or an address.

| Line | Meaning |
|---|---|
| `JA4Version`, `JA4State` | The version, and whether the module is on for this virtual host |
| `JA4Fingerprinted` | TLS connections with a fingerprint since Apache started |
| `JA4Missing` | TLS connections without one |
| `JA4StrippedRequests` | Requests that arrived with a forged `X-JA4*` header |
| `JA4BuffersAllocated` | Handshake buffers used since Apache started |
| `JA4BuffersHeld` | Buffers in use now |
| `JA4BufferBytes` | The size of one buffer |

`JA4Missing` also counts connections that close before they send anything, such as health checks that only open the port.

`JA4BuffersHeld` rises and falls with new connections. If it keeps growing while traffic is low, please [report it](../SUPPORT.md).

Limit the page to administrators:

```apache
<Location "/server-status">
    SetHandler server-status
    Require ip 192.0.2.0/24
</Location>
```

After you change `ServerRoot` or `DefaultRuntimeDir` on Windows, stop and start Apache instead of restarting it. Otherwise the counters may be unavailable.

## Log messages

Set the level for this module only, with `LogLevel ja4:debug`.

| Level | Message | Meaning |
|---|---|---|
| notice | `mod_ja4 <version> enabled` | The module started |
| warn | `JA4 capture disabled on default virtual host ...` | The first host on that address has `JA4Enable Off`, so later ones get no fingerprint |
| warn | `JA4Enable has no effect without mod_ssl` | Load mod_ssl |
| warn | `JA4 status counters unavailable` | Shared memory could not be opened. Fingerprints still work |
| debug | `no JA4, closed before a complete ClientHello` | The client left early |
| debug | `no JA4, malformed, oversized or not TLS` | Not a usable handshake |
| debug | `no JA4, SHA-256 failed in OpenSSL` | Check the OpenSSL installation |
| debug | `no JA4, the data could not be read` | A read inside Apache failed |
| debug | `no JA4, handshake buffer allocation failed` | There was no memory |
| debug | `no JA4, connection not captured ...` | The first host is off, or there was no memory |
| trace1 | `TLS client fingerprint computed` | Success, once for each connection |
| trace2 | `handshake buffer allocated`, `freed` | For finding memory leaks |

At the default level nothing is logged for each request, so clients cannot use the module to fill your disk.

## Known limits

- **Very large handshakes.** The module keeps up to 16 KiB of the parts that JA4 uses and skips the rest. A handshake with more than that has no fingerprint, although OpenSSL may still accept it. Normal clients send a few hundred bytes to a few kilobytes. Treat "HTTPS without a fingerprint" as its own case in your rules, and never as a reason to trust a client.
- **HTTP/3.** Apache does not support QUIC, so there is nothing to fingerprint.
