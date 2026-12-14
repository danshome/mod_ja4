/* SPDX-License-Identifier: Apache-2.0
 * mod_ja4: passive TLS ClientHello fingerprint for Apache httpd.
 * JA4 specification copyright (c) 2023 FoxIO, BSD-3-Clause. See LICENSE-JA4.
 * JA4 is a trademark of FoxIO. FoxIO does not endorse this module.
 */
#include <stdint.h>
#include <stdlib.h>
#include <string.h>
#include <openssl/evp.h>

#if OPENSSL_VERSION_NUMBER < 0x305000a0L
#error "mod_ja4 requires OpenSSL 3.5.10 or newer"
#endif

#define HELLO_LIMIT 16384u
#define JA4_SIZE 37
static const char digits[] = "0123456789abcdef";

static unsigned int u16(const unsigned char *p)
{
    return ((unsigned int)p[0] << 8) | p[1];
}

static int is_grease(unsigned int v)
{
    if ((v & 0x0F0F) != 0x0A0A) return 0;
    if (((v >> 8) & 0xFF) != (v & 0xFF)) return 0;
    return 1;
}
static const char *map_tls_version(unsigned int v)
{
    switch (v) {
        case 0x0304: return "13";
        case 0x0303: return "12";
        case 0x0302: return "11";
        case 0x0301: return "10";
        case 0x0300: return "s3";
        case 0x0002: return "s2";
        case 0xfeff: return "d1";
        case 0xfefd: return "d2";
        case 0xfefc: return "d3";
        default:     return "00";
    }
}
static void alpn_chars(const unsigned char *s, unsigned int len, char out[3])
{
    unsigned char first, last;
    int first_ok, last_ok;

    out[0] = '0'; out[1] = '0'; out[2] = '\0';
    if (len == 0) return;

    first = s[0];
    last  = s[len - 1];

    first_ok = (first >= '0' && first <= '9') ||
               (first >= 'A' && first <= 'Z') ||
               (first >= 'a' && first <= 'z');
    last_ok  = (last  >= '0' && last  <= '9') ||
               (last  >= 'A' && last  <= 'Z') ||
               (last  >= 'a' && last  <= 'z');

    if (first_ok && last_ok) {
        out[0] = (char)first;
        out[1] = (char)last;
    } else {
        out[0] = digits[first >> 4];
        out[1] = digits[last & 15];
    }
}

/* Two stable byte passes bound sorting time even for long, ordered lists.
 * Short lists use insertion sort to avoid setting up the count tables. */
static void sort_ids(uint16_t *ids, size_t n)
{
    size_t i, j;
    if (n < 32) {
        for (i = 1; i < n; ++i) {
            uint16_t v = ids[i];
            for (j = i; j && ids[j-1] > v; --j) ids[j] = ids[j-1];
            ids[j] = v;
        }
    } else {
        uint16_t tmp[HELLO_LIMIT/2], low[256] = {0}, high[256] = {0};
        for (i = 0; i < n; ++i) {
            ++low[ids[i] & 255];
            ++high[ids[i] >> 8];
        }
        for (i = 1; i < 256; ++i) {
            low[i] += low[i-1];
            high[i] += high[i-1];
        }
        for (i = n; i; --i) tmp[--low[ids[i-1] & 255]] = ids[i-1];
        for (i = n; i; --i) ids[--high[tmp[i-1] >> 8]] = tmp[i-1];
    }
}

/* Stream canonical hex in fixed-size batches. Signature schemes retain
 * their original order. The output is exactly 12 bytes, without a NUL. */
static int hash_ids(char *out, uint16_t *ids, size_t n,
                    const unsigned char *sig, size_t nsig)
{
    unsigned char digest[EVP_MAX_MD_SIZE];
    char buf[1024];
    size_t i, used = 0;
    int first_sig = 1, ok = 0;
    EVP_MD_CTX *ctx;
    if (!n) {
        memset(out, '0', 12);
        return 1;
    }
    sort_ids(ids, n);
    ctx = EVP_MD_CTX_new();
    if (!ctx) return 0;
    if (EVP_DigestInit_ex(ctx, EVP_sha256(), NULL) != 1) goto done;
    for (i = 0; i < n + nsig; ++i) {
        unsigned int v = i < n ? ids[i] : u16(sig + 2*(i-n));
        if (i >= n && is_grease(v)) continue;
        if (used + 5 > sizeof(buf)) {
            if (EVP_DigestUpdate(ctx, buf, used) != 1) goto done;
            used = 0;
        }
        if (i) buf[used++] = (i >= n && first_sig) ? '_' : ',';
        if (i >= n) first_sig = 0;
        buf[used++] = digits[v >> 12];
        buf[used++] = digits[(v >> 8) & 15];
        buf[used++] = digits[(v >> 4) & 15];
        buf[used++] = digits[v & 15];
    }
    if (EVP_DigestUpdate(ctx, buf, used) != 1 ||
        EVP_DigestFinal_ex(ctx, digest, NULL) != 1) goto done;
    for (i = 0; i < 6; ++i) {
        out[2*i] = digits[digest[i] >> 4];
        out[2*i+1] = digits[digest[i] & 15];
    }
    ok = 1;
done:
    EVP_MD_CTX_free(ctx);
    return ok;
}

static void count_pair(char *dst, size_t n)
{
    if (n > 99) n = 99;
    dst[0] = digits[n / 10];
    dst[1] = digits[n % 10];
}

/* Returns 1 when done, 0 for a malformed message, -1 if SHA-256 failed.
 * Input begins with the ClientHello body, after the four handshake bytes.
 * Each stored ID requires at least two input bytes. No partial result
 * becomes visible, including on an allocation or crypto failure. */
static int fingerprint(const unsigned char *p, size_t len, char out[JA4_SIZE])
{
    uint16_t ids[HELLO_LIMIT/2];
    const unsigned char *end, *sig = NULL;
    unsigned int ver, size, type, best, k;
    size_t nc = 0, ne = 0, nh = 0, nsig = 0;
    char alpn[3] = "00", sni = 'i';
    if (len < 38 || len > HELLO_LIMIT) return 0;
    end = p + len;
    ver = u16(p);
    p += 34;
    size = *p++;
    if (size > 32 || (size_t)(end-p) < size + 2) return 0;
    p += size;
    size = u16(p);
    p += 2;
    if ((size & 1) || (size_t)(end-p) < size + 1) return 0;
    for (k = 0; k < size; k += 2) {
        unsigned int v = u16(p+k);
        if (!is_grease(v)) ids[nc++] = (uint16_t)v;
    }
    p += size;
    size = *p++;
    if (!size || (size_t)(end-p) < size) return 0;
    p += size;
    if (p < end) {
        if (end-p < 2 || u16(p) != (size_t)(end-p-2)) return 0;
        p += 2;
    }
    while (p < end) {
        if (end-p < 4) return 0;
        type = u16(p);
        size = u16(p+2);
        p += 4;
        if ((size_t)(end-p) < size) return 0;
        if (!is_grease(type)) {
            ++ne;
            if (type != 0 && type != 16) ids[nc + nh++] = (uint16_t)type;
            switch (type) {
            case 0:
                sni = 'd';
                break;
            case 13:
                if (sig || size < 2 || (size & 1) || u16(p) != size-2) return 0;
                sig = p+2;
                nsig = (size-2)/2;
                break;
            case 16:
                if (size < 2 || u16(p) != size-2) return 0;
                for (k = 2; k < size; ) {
                    unsigned int n = p[k++];
                    if (n > size-k) return 0;
                    if (k == 3) alpn_chars(p+k, n, alpn);
                    k += n;
                }
                break;
            case 43:
                if (size < 3 || !(size & 1) || p[0] != size-1) return 0;
                best = 0;
                for (k = 1; k < size; k += 2) {
                    unsigned int v = u16(p+k);
                    if (!is_grease(v) && v > best) best = v;
                }
                if (best) ver = best;
                break;
            }
        }
        p += size;
    }
    /* Transport is determined by the connection, never by an extension. */
    out[0] = 't';
    memcpy(out+1, map_tls_version(ver), 2);
    out[3] = sni;
    count_pair(out+4, nc);
    count_pair(out+6, ne);
    memcpy(out+8, alpn, 2);
    out[10] = out[23] = '_';
    out[36] = 0;
    return hash_ids(out+11, ids, nc, NULL, 0) &&
           hash_ids(out+24, ids+nc, nh, sig, nsig) ? 1 : -1;
}

/* The record limit and the message length are independent. For larger
 * hellos retain only JA4 inputs. The compact copy is private to fingerprint()
 * and never goes back to the TLS stream. */
#define RECORD_LIMIT 16384u
#define BODY_LIMIT 131396u  /* OpenSSL 3.5 CLIENT_HELLO_MAX_LENGTH */

enum part {
    CAP_FIXED, CAP_SESSION, CAP_CIPHERS, CAP_COMPRESSION, CAP_EXT_LENGTH, CAP_EXT_HEADER,
    CAP_EXT_VALUE, CAP_ALPN_LENGTH, CAP_ALPN_NAME, CAP_ALPN_NEXT, CAP_ALPN_SKIP, CAP_DISCARD
};

typedef struct {
    unsigned char header[5], hello[HELLO_LIMIT];
    size_t header_used, remaining, used, target;
    size_t kept, need, ext_offset, alpn_left;
    enum part part;
} capture;

static void write_length(unsigned char *p, size_t len)
{
    p[0] = (unsigned char)(len >> 8);
    p[1] = (unsigned char)len;
}

/* Consume one piece of a large hello. Each state ends at a length field
 * or a payload boundary. Reject incomplete fields even on the final byte. */
static int compact(capture *s, const unsigned char *p, size_t len)
{
    while (len) {
        size_t n = len < s->need ? len : s->need;
        size_t left, size;
        unsigned char *end;
        unsigned int type;
        if (!n) return 0;
        if (s->part != CAP_DISCARD && s->part != CAP_ALPN_SKIP) {
            if (n > sizeof(s->hello) - s->kept) return 0;
            memcpy(s->hello + s->kept, p, n);
            s->kept += n;
        }
        p += n;
        len -= n;
        s->used += n;
        s->need -= n;
        if (s->need) continue;
        left = s->target - s->used;
        end = s->hello + s->kept;
        switch (s->part) {
        case CAP_FIXED: /* legacy version, random, session ID length */
            if (end[-1] > 32) return 0;
            s->part = CAP_SESSION;
            s->need = end[-1] + 2;
            break;
        case CAP_SESSION:
            s->part = CAP_CIPHERS;
            s->need = u16(end-2) + 1;
            break;
        case CAP_CIPHERS:
            if (!end[-1]) return 0;
            s->part = CAP_COMPRESSION;
            s->need = end[-1];
            break;
        case CAP_COMPRESSION:
            if (!left) return 1;
            s->part = CAP_EXT_LENGTH;
            s->need = 2;
            break;
        case CAP_EXT_LENGTH:
            if (u16(end-2) != left) return 0;
            s->ext_offset = s->kept - 2;
            s->part = CAP_EXT_HEADER;
            s->need = 4;
            break;
        case CAP_EXT_HEADER:
            type = u16(end-4);
            size = u16(end-2);
            if (size > left) return 0;
            if (type == 16) {
                if (size < 3) return 0;
                s->alpn_left = size - 3;
                s->part = CAP_ALPN_LENGTH;
                s->need = 3;
            } else if (size) {
                s->need = size;
                if (type == 13 || type == 43) {
                    s->part = CAP_EXT_VALUE;
                } else {
                    /* SNI presence and all other extension IDs suffice. */
                    write_length(end-2, 0);
                    s->part = CAP_DISCARD;
                }
            } else {
                s->need = 4;
            }
            break;
        case CAP_ALPN_LENGTH:
            if (u16(end-3) != s->alpn_left + 1 ||
                !end[-1] || end[-1] > s->alpn_left) return 0;
            s->need = end[-1];
            s->alpn_left -= s->need;
            write_length(end-5, 3 + s->need);
            write_length(end-3, 1 + s->need);
            s->part = CAP_ALPN_NAME;
            break;
        case CAP_ALPN_NEXT:
            /* Only the first name is hashed. Check subsequent lengths
             * without retaining the corresponding names. */
            --s->kept;
            if (!end[-1] || end[-1] > s->alpn_left) return 0;
            s->need = end[-1];
            s->alpn_left -= s->need;
            s->part = CAP_ALPN_SKIP;
            break;
        case CAP_ALPN_NAME:
        case CAP_ALPN_SKIP:
            if (s->alpn_left) {
                --s->alpn_left;
                s->part = CAP_ALPN_NEXT;
                s->need = 1;
                break;
            }
            /* fall through */
        case CAP_DISCARD:
        case CAP_EXT_VALUE:
            s->part = CAP_EXT_HEADER;
            s->need = 4;
            break;
        }
        if (!left && s->part == CAP_EXT_HEADER) {
            write_length(s->hello + s->ext_offset,
                         s->kept - s->ext_offset - 2);
            return 1;
        }
        if (s->need > left) return 0;
    }
    return 1;
}

/* Returns 1 when done, 0 for more data, -1 for a handshake that cannot be
 * used, -2 if SHA-256 failed.
 * Feed only bytes already read by Apache. Allow record and TCP boundaries
 * anywhere, including inside the handshake length. Stop after ClientHello. */
static int observe(capture *s, const unsigned char *p, size_t len, char *out)
{
    while (len) {
        size_t n;
        if (!s->remaining) {
            n = 5 - s->header_used;
            if (n > len) n = len;
            memcpy(s->header + s->header_used, p, n);
            s->header_used += n;
            p += n;
            len -= n;
            if (s->header_used < 5) break;
            s->header_used = 0;
            s->remaining = u16(s->header+3);
            /* TLS forbids an empty handshake (22) or ChangeCipherSpec (20)
             * record here, but OpenSSL accepts both. Stopping at one would
             * let a client hide its fingerprint. */
            if (s->header[1] != 3 || s->remaining > RECORD_LIMIT ||
                (s->header[0] != 22 && (s->header[0] != 20 || s->remaining)))
                return -1;
            if (!s->remaining) continue;
        }
        n = (s->target ? s->target : 4) - s->used;
        if (n > len) n = len;
        if (n > s->remaining) n = s->remaining;
        if (s->target > HELLO_LIMIT) {
            if (!compact(s, p, n)) return -1;
        } else {
            memcpy(s->hello+s->used, p, n);
            s->used += n;
        }
        p += n;
        len -= n;
        s->remaining -= n;
        if (!s->target && s->used == 4) {
            if (s->hello[0] != 1) return -1;
            s->target = 4 + ((size_t)s->hello[1] << 16) + u16(s->hello+2);
            if (s->target > BODY_LIMIT + 4 || s->target <= 4) return -1;
            if (s->target > HELLO_LIMIT) {
                s->kept = 4;
                s->part = CAP_FIXED;
                s->need = 35;
            }
        }
        if (s->target && s->used == s->target) {
            size_t kept = s->target > HELLO_LIMIT ? s->kept : s->target;
            int rv = fingerprint(s->hello+4, kept-4, out);
            return rv > 0 ? 1 : rv < 0 ? -2 : -1;
        }
    }
    return 0;
}

#ifndef TESTING
#include "httpd.h"
#include "http_config.h"
#include "http_connection.h"
#include "http_vhost.h"
#include "http_protocol.h"
#include "http_log.h"
#include "http_core.h"
#include "http_main.h"
#include "apr_atomic.h"
#include "apr_shm.h"
#include "apr_optional_hooks.h"
#include "mod_status.h"
#include "http_request.h"
#include "ap_release.h"
#include "apr_version.h"
#include "apu_version.h"
#include "apr_optional.h"
#include "apr_strings.h"
#include "util_filter.h"

#define VERSION_CODE(a,b,c) ((a)*1000000 + (b)*1000 + (c))
#if VERSION_CODE(AP_SERVER_MAJORVERSION_NUMBER, \
                 AP_SERVER_MINORVERSION_NUMBER, \
                 AP_SERVER_PATCHLEVEL_NUMBER) < VERSION_CODE(2,4,72)
#error "mod_ja4 requires Apache httpd 2.4.72 or newer"
#endif
#if VERSION_CODE(APR_MAJOR_VERSION, APR_MINOR_VERSION, \
                 APR_PATCH_VERSION) < VERSION_CODE(1,7,6)
#error "mod_ja4 requires APR 1.7.6 or newer"
#endif
#if VERSION_CODE(APU_MAJOR_VERSION, APU_MINOR_VERSION, \
                 APU_PATCH_VERSION) < VERSION_CODE(1,6,6)
#error "mod_ja4 requires APR-util 1.6.6 or newer"
#endif

APLOG_USE_MODULE(ja4);
APR_DECLARE_OPTIONAL_FN(int, ssl_is_https, (conn_rec *));
static APR_OPTIONAL_FN_TYPE(ssl_is_https) *ja4_ssl_is_https;

typedef struct {
    int enabled, inject;
    const char *header_prefix;
} ja4_srv_cfg;

#define JA4_VERSION "1.0.0-rc2"

/* The parent owns the shared segment across child recycling. Windows
 * spawns children, so attach by the parent's runtime name. Unix inherits
 * anonymous shared memory at fork. No thread writes any other shared state. */
typedef struct {
    apr_uint64_t captured, missed, stripped;
    apr_uint64_t allocated, freed;  /* handshake buffers */
} ja4_totals;

static ja4_totals *totals;

#define COUNTERS_KEY "mod_ja4.counters.v1"

/* On Windows the parent starts children with this variable set. It is also
 * how mod_slotmem_shm tells them apart. Unix children never get here. */
static const char *parent_pid(void)
{
#ifdef _WIN32
    return getenv("AP_PARENT_PID");
#else
    return NULL;
#endif
}

static apr_status_t open_counters(server_rec *s)
{
    apr_pool_t *pool = s->process->pool;
    apr_shm_t *mem;
    apr_status_t rv;
    void *data = NULL;
    const char *name = NULL;
    const char *parent = parent_pid();

    apr_pool_userdata_get(&data, COUNTERS_KEY, pool);
    if (data) {
        totals = data;
        return APR_SUCCESS;
    }
#ifdef _WIN32
    name = parent ? apr_pstrcat(pool, "ja4-", parent, ".shm", NULL)
                  : apr_psprintf(pool, "ja4-%lu.shm",
                                 (unsigned long)GetCurrentProcessId());
    name = ap_runtime_dir_relative(pool, name);
    if (!name) return APR_EINVAL;
#endif
    rv = parent ? apr_shm_attach(&mem, name, pool)
                : apr_shm_create(&mem, sizeof(*totals), name, pool);
    if (rv != APR_SUCCESS) return rv;
    totals = apr_shm_baseaddr_get(mem);
    if (!parent) memset(totals, 0, sizeof(*totals));
    return apr_pool_userdata_set(totals, COUNTERS_KEY, NULL, pool);
}

/* Handshake buffers held now, in all children. A leak shows as a number that
 * stays up when traffic stops. A child that crashed leaves its own behind.
 * Read freed first, so that a concurrent change cannot give a negative. */
static apr_uint64_t buffers_held(void)
{
    apr_uint64_t freed = apr_atomic_read64(&totals->freed);
    return apr_atomic_read64(&totals->allocated) - freed;
}

static int ja4_status(request_rec *r, int flags)
{
    ja4_srv_cfg *cfg;
    int brief = flags & AP_STATUS_SHORT;
    cfg = ap_get_module_config(r->server->module_config, &ja4_module);
    if (!brief) ap_rputs("<hr><h2>mod_ja4</h2><pre>\n", r);
    ap_rprintf(r, "JA4Version: %s\nJA4State: %s\n", JA4_VERSION,
               cfg && cfg->enabled ? "enabled" : "disabled");
    if (totals) {
        ap_rprintf(r, "JA4Fingerprinted: %" APR_UINT64_T_FMT "\n"
                   "JA4Missing: %" APR_UINT64_T_FMT "\n"
                   "JA4StrippedRequests: %" APR_UINT64_T_FMT "\n"
                   "JA4BuffersAllocated: %" APR_UINT64_T_FMT "\n"
                   "JA4BuffersHeld: %" APR_UINT64_T_FMT "\n"
                   "JA4BufferBytes: %" APR_SIZE_T_FMT "\n",
                   apr_atomic_read64(&totals->captured),
                   apr_atomic_read64(&totals->missed),
                   apr_atomic_read64(&totals->stripped),
                   apr_atomic_read64(&totals->allocated),
                   buffers_held(), sizeof(capture));
    }
    else {
        ap_rputs("JA4Counters: unavailable\n", r);
    }
    if (!brief) ap_rputs("</pre>\n", r);
    return OK;
}

typedef struct {
    server_rec *server;
    long id;
    capture *pending;
    const char *why;  /* the reason there is no fingerprint */
    char value[JA4_SIZE];
} connection_data;

static apr_status_t release_capture(void *baton)
{
    connection_data *cd = baton;
    if (cd->value[0]) {
        if (totals) apr_atomic_inc64(&totals->captured);
        ap_log_error(APLOG_MARK, APLOG_TRACE1, 0, cd->server,
                     "connection %ld: TLS client fingerprint computed",
                     cd->id);
    }
    else {
        if (totals) apr_atomic_inc64(&totals->missed);
        ap_log_error(APLOG_MARK, APLOG_DEBUG, 0, cd->server,
                     "connection %ld: no JA4, %s", cd->id, cd->why);
    }
    free(cd->pending);
    cd->pending = NULL;
    if (totals) {
        apr_atomic_inc64(&totals->freed);
        ap_log_error(APLOG_MARK, APLOG_TRACE2, 0, cd->server,
                     "connection %ld: handshake buffer freed, %"
                     APR_UINT64_T_FMT " held", cd->id, buffers_held());
    }
    return APR_SUCCESS;
}

static apr_status_t ja4_in_filter(ap_filter_t *f, apr_bucket_brigade *bb,
                                 ap_input_mode_t mode, apr_read_type_e block,
                                 apr_off_t readbytes)
{
    connection_data *cd = f->ctx;
    apr_bucket *b;
    apr_status_t rv = ap_get_brigade(f->next, bb, mode, block, readbytes);
    int result = 0;
    if (rv != APR_SUCCESS || mode != AP_MODE_READBYTES || !cd->pending)
        return rv;
    for (b = APR_BRIGADE_FIRST(bb); b != APR_BRIGADE_SENTINEL(bb);
         b = APR_BUCKET_NEXT(b)) {
        const char *data;
        apr_size_t n;
        if (APR_BUCKET_IS_METADATA(b)) continue;
        if (apr_bucket_read(b, &data, &n, APR_NONBLOCK_READ) != APR_SUCCESS) {
            result = -3;
            break;
        }
        result = observe(cd->pending, (const unsigned char *)data, n,
                         cd->value);
        if (result) break;
    }
    if (result) {
        if (result < 0) {
            cd->value[0] = 0;
            cd->why = result == -1 ? "malformed, oversized or not TLS" :
                      result == -2 ? "SHA-256 failed in OpenSSL" :
                                     "the data could not be read";
        }
        apr_pool_cleanup_run(f->c->pool, cd, release_capture);
        ap_remove_input_filter(f);
    }
    return rv;
}

static int ja4_pre_connection(conn_rec *c, void *csd)
{
    ja4_srv_cfg *cfg;
    connection_data *cd;
    (void)csd;
    if (c->master || c->outgoing || !ja4_ssl_is_https || !ja4_ssl_is_https(c))
        return DECLINED;
    cfg = ap_get_module_config(c->base_server->module_config, &ja4_module);
    if (!cfg || !cfg->enabled) return DECLINED;
    cd = apr_pcalloc(c->pool, sizeof(*cd));
    cd->server = c->base_server;
    cd->id = c->id;
    cd->why = "closed before a complete ClientHello";
    cd->pending = calloc(1, sizeof(capture));
    if (!cd->pending) {
        if (totals) apr_atomic_inc64(&totals->missed);
        ap_log_cerror(APLOG_MARK, APLOG_DEBUG, APR_ENOMEM, c,
                      "no JA4, handshake buffer allocation failed");
        return DECLINED;
    }
    if (totals) {
        apr_atomic_inc64(&totals->allocated);
        ap_log_error(APLOG_MARK, APLOG_TRACE2, 0, cd->server,
                     "connection %ld: handshake buffer allocated, %"
                     APR_UINT64_T_FMT " held", cd->id, buffers_held());
    }
    apr_pool_cleanup_register(c->pool, cd, release_capture,
                              apr_pool_cleanup_null);
    ap_set_module_config(c->conn_config, &ja4_module, cd);
    ap_add_input_filter("JA4_IN", cd, NULL, c);
    return OK;
}

/* Preserve unrelated entries, duplicates and the original table address.
 * Only rebuild when a reserved name is present. */
static void strip_reserved(request_rec *r, const char *prefix)
{
    apr_table_t *headers = r->headers_in;
    const apr_array_header_t *a = apr_table_elts(headers);
    const apr_table_entry_t *items = (const apr_table_entry_t *)a->elts;
    apr_table_t *clean = NULL;
    size_t plen = strlen(prefix);
    int i, j;
    for (i = 0; i < a->nelts; ++i) {
        const char *k = items[i].key;
        if (!k) continue;
        if (ap_cstr_casecmpn(k, "X-JA4", 5) == 0 ||
            (ap_cstr_casecmpn(k, prefix, plen) == 0 &&
             ap_cstr_casecmpn(k+plen, "JA4", 3) == 0)) {
            if (!clean) {
                clean = apr_table_make(r->pool, a->nelts);
                for (j = 0; j < i; ++j)
                    if (items[j].key)
                        apr_table_addn(clean, items[j].key, items[j].val);
            }
        } else if (clean) {
            apr_table_addn(clean, k, items[i].val);
        }
    }
    if (clean) {
        const apr_array_header_t *b = apr_table_elts(clean);
        items = (const apr_table_entry_t *)b->elts;
        /* An internal redirect, such as an ErrorDocument, comes here again
         * with the header this module added. That is not a forged one. */
        if (totals && ap_is_initial_req(r))
            apr_atomic_inc64(&totals->stripped);
        apr_table_clear(headers);
        for (i = 0; i < b->nelts; ++i)
            apr_table_addn(headers, items[i].key, items[i].val);
    }
}

static int ja4_post_read_request(request_rec *r)
{
    ja4_srv_cfg *cfg = ap_get_module_config(r->server->module_config,
                                            &ja4_module);
    conn_rec *c = r->connection;
    connection_data *cd;
    if (!cfg || !cfg->enabled) return DECLINED;
    strip_reserved(r, cfg->header_prefix);
    apr_table_unset(r->subprocess_env, "SSL_JA4");
    while (c->master) c = c->master;
    cd = ap_get_module_config(c->conn_config, &ja4_module);
    if (cd && cd->value[0]) {
        apr_table_setn(r->subprocess_env, "SSL_JA4", cd->value);
        if (cfg->inject) {
            const char *key = apr_pstrcat(r->pool, cfg->header_prefix,
                                          "JA4", NULL);
            apr_table_setn(r->headers_in, key, cd->value);
        }
    }
    else if (!cd && ja4_ssl_is_https && ja4_ssl_is_https(c)) {
        ap_log_rerror(APLOG_MARK, APLOG_DEBUG, 0, r,
                      "no JA4, connection not captured: JA4Enable is Off in "
                      "the default virtual host of this address, or there "
                      "was no memory");
    }
    return DECLINED;
}

static void *create_ja4_srv_cfg(apr_pool_t *p, server_rec *s)
{
    ja4_srv_cfg *cfg = apr_pcalloc(p, sizeof(*cfg));
    cfg->enabled = -1;
    cfg->inject  = -1;
    cfg->header_prefix = NULL;
    return cfg;
}

#define MERGE(field) (a->field != -1 ? a->field : b->field)

static void *merge_ja4_srv_cfg(apr_pool_t *p, void *base_v, void *add_v)
{
    ja4_srv_cfg *b = base_v;
    ja4_srv_cfg *a = add_v;
    ja4_srv_cfg *m = apr_pcalloc(p, sizeof(*m));
    m->enabled = MERGE(enabled);
    m->inject  = MERGE(inject);
    m->header_prefix = a->header_prefix ? a->header_prefix : b->header_prefix;
    return m;
}

#undef MERGE

static const char *cmd_flag(cmd_parms *cmd, void *dummy, int flag)
{
    (void)dummy;
    return ap_set_flag_slot(cmd, ap_get_module_config(
        cmd->server->module_config, &ja4_module), flag);
}

static const char *cmd_header_prefix(cmd_parms *cmd, void *dummy,
                                     const char *name)
{
    ja4_srv_cfg *cfg = ap_get_module_config(cmd->server->module_config,
                                            &ja4_module);
    static const char valid[] = "ABCDEFGHIJKLMNOPQRSTUVWXYZ"
        "abcdefghijklmnopqrstuvwxyz0123456789-_";
    if (!*name || strlen(name) > 120 || strspn(name, valid) != strlen(name))
        return "JA4HeaderPrefix requires 1-120 letters, digits, - or _";
    cfg->header_prefix = apr_pstrdup(cmd->pool, name);
    return NULL;
}

static const command_rec ja4_cmds[] = {
    AP_INIT_FLAG("JA4Enable", cmd_flag,
                 (void *)APR_OFFSETOF(ja4_srv_cfg, enabled), RSRC_CONF,
                 "Enable JA4 fingerprinting (default On)"),
    AP_INIT_FLAG("JA4InjectHeaders", cmd_flag,
                 (void *)APR_OFFSETOF(ja4_srv_cfg, inject), RSRC_CONF,
                 "Inject JA4 as a request header (default Off)"),
    AP_INIT_TAKE1("JA4HeaderPrefix", cmd_header_prefix, NULL, RSRC_CONF,
                  "Prefix for injected headers (default \"X-\")"),
    { NULL }
};

/* Use httpd's own address selection, including wildcard listeners. This
 * lookup needs only local_addr and the fallback base_server. No sockets. */
static void check_capture_scope(server_rec *main_server)
{
    server_rec *v;
    for (v = main_server->next; v; v = v->next) {
        server_addr_rec *addr;
        ja4_srv_cfg *cfg = ap_get_module_config(v->module_config, &ja4_module);
        if (!cfg || !cfg->enabled) continue;
        for (addr = v->addrs; addr; addr = addr->next) {
            conn_rec probe = {0};
            ja4_srv_cfg *base;
            probe.local_addr = addr->host_addr;
            probe.base_server = main_server;
            ap_update_vhost_given_ip(&probe);
            if (probe.base_server == v) continue;
            base = ap_get_module_config(probe.base_server->module_config,
                                        &ja4_module);
            if (base && !base->enabled) {
                ap_log_error(APLOG_MARK, APLOG_WARNING, 0, v,
                             "JA4 capture disabled on default virtual host "
                             "%s:%u. For TLS on %s enable JA4Enable On "
                             "on the default host before SNI selection",
                             probe.base_server->server_hostname,
                             (unsigned)addr->host_port, v->server_hostname);
                break;
            }
        }
    }
}

static int ja4_post_config_finalize(apr_pool_t *pconf, apr_pool_t *plog,
                                    apr_pool_t *ptemp, server_rec *s)
{
    server_rec *sr;
    for (sr = s; sr; sr = sr->next) {
        ja4_srv_cfg *cfg = ap_get_module_config(sr->module_config,
                                                &ja4_module);
        if (!cfg) continue;
        if (cfg->enabled == -1) cfg->enabled = 1;
        if (cfg->inject == -1) cfg->inject = 0;
        if (!cfg->header_prefix) cfg->header_prefix = "X-";
    }
    ja4_ssl_is_https = APR_RETRIEVE_OPTIONAL_FN(ssl_is_https);
    if (ap_state_query(AP_SQ_MAIN_STATE) != AP_SQ_MS_CREATE_PRE_CONFIG) {
        ja4_srv_cfg *cfg = ap_get_module_config(s->module_config,
                                                &ja4_module);
        apr_status_t rv = open_counters(s);
        if (!parent_pid()) check_capture_scope(s);
        if (rv != APR_SUCCESS)
            ap_log_error(APLOG_MARK, APLOG_WARNING, rv, s,
                         "JA4 status counters unavailable");
        if (!ja4_ssl_is_https && cfg->enabled)
            ap_log_error(APLOG_MARK, APLOG_WARNING, 0, s,
                         "JA4Enable has no effect without mod_ssl");
        if (!parent_pid())
            ap_log_error(APLOG_MARK, APLOG_NOTICE, 0, s,
                         "mod_ja4 %s %s", JA4_VERSION,
                         cfg->enabled ? "enabled" : "disabled");
    }
    return OK;
}

static void ja4_register_hooks(apr_pool_t *p)
{
    static const char *const before[] = {
        "mod_security2.c", "mod_headers.c", "mod_setenvif.c", "mod_qos.c", NULL
    };
    APR_OPTIONAL_HOOK(ap, status_hook, ja4_status, NULL, NULL,
                      APR_HOOK_MIDDLE);
    /* Directly below mod_ssl (+ 5) and above the PROXY protocol filter of
     * mod_remoteip (+ 7). */
    ap_register_input_filter("JA4_IN", ja4_in_filter, NULL,
                             AP_FTYPE_CONNECTION + 6);
    ap_hook_pre_connection(ja4_pre_connection, NULL, NULL, APR_HOOK_LAST);
    ap_hook_post_read_request(ja4_post_read_request, NULL, before,
                              APR_HOOK_REALLY_FIRST);
    ap_hook_post_config(ja4_post_config_finalize, NULL, NULL, APR_HOOK_LAST);
}

module AP_MODULE_DECLARE_DATA ja4_module = {
    STANDARD20_MODULE_STUFF, NULL, NULL,
    create_ja4_srv_cfg, merge_ja4_srv_cfg, ja4_cmds, ja4_register_hooks
};
#endif
