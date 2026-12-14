/* SPDX-License-Identifier: Apache-2.0 */
#ifndef TESTING
#define TESTING 1
#endif
#include "../../mod_ja4.c"
#include <stdio.h>
#include <time.h>
static int checks;
#define CHECK(expr) do { ++checks; if (!(expr)) { fprintf(stderr,"line %d: %s failed\n",__LINE__,#expr); exit(1); } } while (0)

#include "vectors.h"
static void verify(const unsigned char *p, size_t n, const char *expected)
{
    size_t i;
    capture state = {0};
    char out[JA4_SIZE];
    for (i = 0; i < n; ++i)
        CHECK(observe(&state, p+i, 1, out) == (i == n-1 ? 1 : 0));
    CHECK(strcmp(out, expected) == 0);
}
static void verify_large(size_t extra, const char *expected)
{
    static unsigned char wire[66100];
    size_t used = large_example(wire, extra);
    capture state = {0};
    char out[JA4_SIZE];
    verify(wire, used, expected);
    CHECK(observe(&state, wire, used, out) == 1);
    CHECK(!strcmp(out, expected));
    memset(&state, 0, sizeof(state));
    wire[80] ^= 1;
    CHECK(observe(&state, wire, used, out) == -1);
}

int main(void)
{
    static const char *alpn[] = {"\xab"," ","\xab\xcd"," a","0\xab","a ","01\xab\xcd",("0\xab\xcd" "1"),"h2","http/1.1","", "x"};
    static const char *want[] = {"ab","20","ad","21","3b","60","3d","01","h2","h1","00","xx"};
    const char *worked = "t13d1516h2_8daaf6152771_e5627efa2ab1";
    size_t i;
    char out[JA4_SIZE];
    capture state = {0};
    unsigned char bad[sizeof(example)];
    verify_large(RECORD_LIMIT - (sizeof(example)-5), worked);
    verify_large(RECORD_LIMIT + 1 - (sizeof(example)-5), worked);
    verify_large(65400, worked);
    verify(example, sizeof(example), worked);
    verify(multi, sizeof(multi), worked);
    verify(longsig, sizeof(longsig), "t12i010100_0f2cb44170f4_71ca375574a3");
    verify(empty, sizeof(empty), "t12i000000_000000000000_000000000000");
    verify(tcp, sizeof(tcp), "t12i010100_0f2cb44170f4_2cfe23c976cf");
    verify(many, sizeof(many), "t12i990000_23fcf16c6918_000000000000");
    for (i = 0; i < sizeof(alpn)/sizeof(*alpn); ++i) {
        alpn_chars((const unsigned char *)alpn[i], (unsigned)strlen(alpn[i]), out);
        CHECK(!strcmp(out, want[i]));
    }
    for (i = 0; i < sizeof(example); ++i) {
        memset(&state, 0, sizeof(state));
        CHECK(observe(&state, example, i, out) == 0);
        CHECK(observe(&state, example+i, sizeof(example)-i, out) == 1);
        CHECK(!strcmp(out, worked));
    }
    for (i = 0; i < 7; ++i) {
        size_t offsets[] = {0,3,5,6,43,45,80};
        memcpy(bad, example, sizeof(bad));
        bad[offsets[i]] = 255;
        memset(&state, 0, sizeof(state));
        CHECK(observe(&state, bad, sizeof(bad), out) < 0);
    }
    {
        /* Empty records, before and inside the hello, change nothing */
        static const unsigned char none[] = {0x16,3,1,0,0, 0x14,3,1,0,0};
        unsigned char padded[sizeof(multi) + 4*sizeof(none)];
        size_t n = 0, at = 0, step;
        for (i = 0; i < 2; ++i, n += sizeof(none))
            memcpy(padded+n, none, sizeof(none));
        while (at < sizeof(multi)) {
            size_t size = 5 + u16(multi+at+3);
            memcpy(padded+n, multi+at, size);
            n += size;
            at += size;
            if (at < sizeof(multi)) {
                memcpy(padded+n, none, sizeof(none));
                n += sizeof(none);
            }
        }
        CHECK(n == sizeof(padded));
        verify(padded, n, worked);
        /* Many records in one read, and in reads of every other size */
        for (step = 1; step <= n; ++step) {
            int rv = 0;
            memset(&state, 0, sizeof(state));
            for (i = 0; i < n && !rv; i += step)
                rv = observe(&state, padded+i, n-i < step ? n-i : step, out);
            CHECK(rv == 1 && !strcmp(out, worked));
        }
        /* A record over the limit, an empty hello, and one over the limit */
        {
            static const unsigned char wrong[][9] = {
                {0x16,3,1,0x40,1}, {0x16,3,1,0,4, 1,0,0,0},
                {0x16,3,1,0,4, 1,3,0,0}, {0x17,3,1,0,0},
                {0x14,3,1,0,1, 1}};
            for (i = 0; i < 5; ++i) {
                memset(&state, 0, sizeof(state));
                CHECK(observe(&state, wrong[i], sizeof(wrong[i]), out) == -1);
            }
        }
    }
    CHECK(!strcmp(map_tls_version(0x0302), "11"));
    CHECK(!strcmp(map_tls_version(0x0301), "10"));
    CHECK(!strcmp(map_tls_version(0x0300), "s3"));
    CHECK(!strcmp(map_tls_version(0x0002), "s2"));
    CHECK(!strcmp(map_tls_version(0xfeff), "d1"));
    CHECK(!strcmp(map_tls_version(0xfefd), "d2"));
    CHECK(!strcmp(map_tls_version(0xfefc), "d3"));
    CHECK(!strcmp(map_tls_version(0x7f1c), "00"));
    CHECK(fingerprint(example, HELLO_LIMIT+1, out) == 0);
    CHECK(is_grease(0xfafa) && !is_grease(0xfa0a));
    printf("%d assertions passed\n", checks);
    return 0;
}
