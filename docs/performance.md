# Performance

mod_ja4 calculates a fingerprint once for each TLS connection. Each request only gets the stored value.

## Limits

These are the limits the project holds itself to, on a server that handles 1,000 requests and 1,000 new TLS connections a second:

| | Limit |
|---|---:|
| CPU added to a TLS handshake | 100 µs typical, 500 µs at most |
| CPU added to a request | 25 µs on average |
| CPU added to a request with the largest headers Apache accepts | 150 µs |
| Total CPU at that load | 12.5% of one core |
| Memory for each open connection | 64 KB |
| Extra round trips, waiting, disk or network access | None |
| Memory growth over 24 hours | None |

For comparison, a TLS handshake usually takes the server 1,000 µs or more.

## Measurements

From GitHub-hosted Windows Server 2025 machines, in December 2026. The module was compared with the same Apache without it, on the same machine:

| | Result |
|---|---:|
| Reading the handshake and calculating JA4 | 1.7 µs on average, 3.2 µs at the 99th percentile |
| Publishing the value for a request | 0.1 µs on average |
| Removing many forged `X-JA4` headers | 1.0 µs on average |
| CPU added per new connection, with ModSecurity and mod_qos | 10 to 39 µs, depending on the machine |
| Memory added per idle connection | None that could be measured |

The handshake buffer of about 16 KB exists only until the fingerprint is calculated.

These machines are shared and vary from run to run, so read the numbers as a scale, not a promise. Results from your own servers are welcome in an issue.

## Not measured yet

- A 24-hour memory test. Shorter tests with up to 600,000 connections showed no growth, and every handshake buffer was freed.
- Windows Server 2019. The module is built for it, but the hosted machines run a newer version.

## Repeat the tests

The [Performance workflow](../.github/workflows/performance.yml) runs on hosted Windows machines. Start it under Actions. It takes most of an hour and has two parts:

1. **Paired comparison:** short loads with and without the module, in turn, on one machine. Fails if the added CPU or memory is over a limit.
2. **Design load:** ten minutes without a pause at 1,010 new connections a second, with no failed or repeated connections.

A slow machine cannot prove the second part either way. One that does not reach 1,200 connections a second without the module is left out, and the workflow reports "inconclusive" if all of them are.

On a Windows test machine with Go, Python and Apache Lounge in `C:\Apache24`, from a command prompt. `stack.ps1` adds ModSecurity and mod_qos to that Apache, so do not use a live server:

```bat
ci\windows.cmd Release
powershell -ExecutionPolicy Bypass -File ci\stack.ps1
go build -o load.exe ci\load.go
set PATH=C:\Apache24\bin;%PATH%
cd test
python -u measure.py basic
python -u measure.py continuous
```

To compare with and without the module on another system, measure the server's CPU time, not the response time in the access log. Apache starts that clock after the handshake.
