/* SPDX-License-Identifier: Apache-2.0
 * Test binary only. Measure work inside the parser and real request hook
 * using APR pools and tables. No instrumentation in deployment builds.
 * QPC includes preemption, so the maximum is an elapsed-time observation.
 */
#include "../../mod_ja4.c"
#include "vectors.h"
#include <windows.h>
#include <stdio.h>
/* Apache redirects exit() for httpd.exe. This standalone test owns its CRT. */
#undef exit

static double frequency;
static volatile unsigned int sink;
static double samples[5000];

static int cmp(const void *a, const void *b)
{
    double x = *(const double *)a, y = *(const double *)b;
    return (x > y)-(x < y);
}

/* Elapsed time bounds CPU time from above. A spike may be preemption,
 * so fail the check as inconclusive rather than claiming a CPU overrun. */
static void report(const char *what, double limit, double ceiling_us)
{
    int i;
    double sum = 0;
    for (i=0; i<5000; i++) sum += samples[i];
    qsort(samples, 5000, sizeof(double), cmp);
    printf("TIMING %s us: mean %.3f p99 %.3f max %.3f\n",
           what, sum / 5000, samples[4949], samples[4999]);
    if (sum / 5000 > limit) {
        printf("OVER THE LIMIT of %.0f us\n", limit);
        exit(5);
    }
    if (samples[4999] > ceiling_us) {
        printf("INCONCLUSIVE: elapsed maximum exceeds %.0f us, "
               "check scheduling and CPU time before accepting\n", ceiling_us);
        exit(5);
    }
}

static void handshake(const char *name, const unsigned char *data, size_t len, int expected)
{
    LARGE_INTEGER a,b;
    int i;
    for (i=-50; i<5000; i++) {
        capture *s;
        char out[JA4_SIZE];
        int result;
        QueryPerformanceCounter(&a);
        s = calloc(1, sizeof(capture));
        if (!s) exit(2);
        result = observe(s, data, len, out);
        if (result == 1) sink += out[11];
        free(s);
        QueryPerformanceCounter(&b);
        if (result != expected) exit(3);
        if (i>=0) samples[i]=(b.QuadPart-a.QuadPart)*1e6/frequency;
    }
    report(name, 100, 500);  /* per handshake */
}

static void request(const char *what, apr_pool_t *pool, int count, int reserved)
{
    LARGE_INTEGER a,b;
    int i, j;
    server_rec server = {0};
    conn_rec conn = {0};
    request_rec req = {0};
    ja4_srv_cfg cfg = {1,0,"X-"};
    connection_data data = {0};
    void *server_cfg[1], *conn_cfg[1];
    static char cookie[8180];
    server_cfg[0]=&cfg;
    conn_cfg[0]=&data;
    ja4_module.module_index=0;
    server.module_config=(ap_conf_vector_t *)server_cfg;
    conn.conn_config=(ap_conf_vector_t *)conn_cfg;
    req.server=&server;
    req.connection=&conn;
    req.pool=pool;
    memcpy(data.value,"t13d1516h2_8daaf6152771_e5627efa2ab1",37);
    memset(cookie,'a',sizeof(cookie)-1);
    for (i=-50; i<5000; i++) {
        apr_pool_clear(pool);
        req.headers_in=apr_table_make(pool,count+1);
        req.subprocess_env=apr_table_make(pool,8);
        apr_table_addn(req.headers_in,"Cookie",cookie);
        for(j=1;j<count;j++) {
            const char *key=apr_psprintf(pool,"%s%d",reserved && j%2?"X-JA4-":"Field-",j);
            apr_table_addn(req.headers_in,key,"test");
        }
        QueryPerformanceCounter(&a);
        ja4_post_read_request(&req);
        QueryPerformanceCounter(&b);
        if (!apr_table_get(req.subprocess_env,"SSL_JA4") ||
            apr_table_get(req.headers_in,"X-JA4-1")) exit(4);
        if (i>=0) samples[i]=(b.QuadPart-a.QuadPart)*1e6/frequency;
    }
    report(what, count > 12 ? 150 : 25, 150);  /* per request */
}

int main(void)
{
    static unsigned char large[66100];
    LARGE_INTEGER f;
    apr_pool_t *pool;
    const unsigned char oversize[] = {22,3,3,255,255};
    QueryPerformanceFrequency(&f);
    frequency=(double)f.QuadPart;
    if (apr_initialize()!=APR_SUCCESS || apr_pool_create(&pool,NULL)!=APR_SUCCESS) return 2;
    handshake("client-hello",example,sizeof(example),1);
    handshake("multi-record",multi,sizeof(multi),1);
    handshake("large-multi-record",large,large_example(large,65400),1);
    handshake("oversized",oversize,sizeof(oversize),-1);
    handshake("truncated",example,sizeof(example)-1,0);
    request("normal",pool,12,0);
    request("large",pool,100,0);
    request("mixed-reserved",pool,100,1);
    apr_pool_destroy(pool);
    apr_terminate();
    return 0;
}
