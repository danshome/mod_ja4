// SPDX-License-Identifier: Apache-2.0
// Load only the disposable loopback test instance. Only the port can be set.
package main

import (
    "context"
    "crypto/tls"
    "encoding/json"
    "fmt"
    "io"
    "net"
    "net/http"
    "os"
    "strconv"
    "strings"
    "sync"
    "sync/atomic"
    "time"
)

func main() {
    mode:=os.Args[1]
    total,_:=strconv.Atoi(os.Args[2])
    rate,_:=strconv.Atoi(os.Args[3])
    enabled:=os.Args[4]=="on"
    port:="5443"
    if len(os.Args)>5 {port=os.Args[5]}
    fresh:=mode=="new"
    h2:=strings.HasPrefix(mode,"h2")
    config:=&tls.Config{InsecureSkipVerify:true,ServerName:"localhost",
        CurvePreferences:[]tls.CurveID{tls.X25519,tls.CurveP256}}
    var connections, done, failures, redials atomic.Int64
    tr:=&http.Transport{TLSClientConfig:config,ForceAttemptHTTP2:h2,DisableKeepAlives:fresh,
        MaxIdleConnsPerHost:32,DisableCompression:true,
        DialContext:func(ctx context.Context,network,addr string)(net.Conn,error){
            var d net.Dialer
            d.Timeout=4*time.Second
            c,err:=d.DialContext(ctx,"tcp4","127.0.0.1:"+port)
            if err!=nil {
                // The system dropped the connection before httpd saw it.
                redials.Add(1)
                c,err=d.DialContext(ctx,"tcp4","127.0.0.1:"+port)
            }
            if err==nil {
                connections.Add(1)
                // Prevent ephemeral port exhaustion on the loopback generator.
                if fresh {c.(*net.TCPConn).SetLinger(0)}
            }
            return c,err
        }}
    client:=http.Client{Transport:tr,Timeout:8*time.Second}
    cookie:="session=test; prefs=example"
    if strings.HasSuffix(mode,"big"){
        parts:=make([]string,255)
        for i:=range parts {parts[i]=fmt.Sprintf("k%03d=%025d",i,i)}
        if h2 {
            // Exercise many fields below the default count limit. Keep
            // 8158 bytes after cookie reassembly.
            parts=make([]string,80)
            for i:=range parts {parts[i]=fmt.Sprintf("k%03d=%095d",i,i)}
        }
        cookie=strings.Join(parts,"; ")
    }
    // One client sends the same handshake each time, so every reply must carry
    // the same fingerprint: across connections and across HTTP/2 streams.
    var first atomic.Value
    stack:=os.Getenv("JA4_STACK")=="1"
    // The longest time this process itself was not run: a frozen machine.
    var frozen, slowest atomic.Int64
    go func(){
        for last:=time.Now();;{
            time.Sleep(20*time.Millisecond)
            now:=time.Now()
            if d:=now.Sub(last).Milliseconds();d>frozen.Load(){frozen.Store(d)}
            last=now
        }
    }()
    // Count completed, validated replies in fixed windows of one uninterrupted run.
    var minutes [10]atomic.Int64
    var wg sync.WaitGroup
    start:=time.Now()
    var next atomic.Int64
    // A paced run needs enough workers that waiting on replies never sets the rate.
    workers:=16
    if rate>0 {workers=64}
    for i:=0;i<workers;i++ {
        wg.Add(1)
        go func(){
            defer wg.Done()
            for {
                n:=int(next.Add(1))-1
                if n>=total {return}
                if rate>0 {time.Sleep(time.Until(start.Add(time.Duration(n)*time.Second/time.Duration(rate))))}
                req,_:=http.NewRequest("GET","https://127.0.0.1:5443/index.html",nil)
                req.Host="localhost"
                req.Header.Set("User-Agent","Mozilla/5.0 JA4 acceptance")
                req.Header.Set("Accept","text/html,application/xhtml+xml,*/*")
                req.Header.Set("Accept-Language","en-US,en;q=0.9")
                req.Header.Set("Cookie",cookie)
                sent:=time.Now()
                r,err:=client.Do(req)
                for d:=time.Since(sent).Milliseconds();; {
                    old:=slowest.Load()
                    if d<=old || slowest.CompareAndSwap(old,d) {break}
                }
                if err==nil {
                    _,err=io.Copy(io.Discard,r.Body)
                    r.Body.Close()
                    ja4:=r.Header.Get("X-Test-JA4")
                    if len(ja4)==36 {first.CompareAndSwap(nil,ja4)}
                    if r.StatusCode!=200 || (r.ProtoMajor==2)!=h2 || (len(ja4)==36)!=enabled ||
                        (enabled && ja4!=first.Load()) || (enabled && stack && r.Header.Get("X-Phase-One")!=ja4) {
                        err=fmt.Errorf("%s status=%d fingerprint=%q first=%v phase 1=%q",r.Proto,r.StatusCode,ja4,first.Load(),r.Header.Get("X-Phase-One"))
                    }
                }
                if err!=nil{
                    if failures.Add(1)<=2 {fmt.Fprintln(os.Stderr,time.Now().UTC().Format("15:04:05.000"),err)}
                    if failures.Load()>50 {return}
                }else {
                    if rate>0 {
                        minute:=int(time.Since(start)/time.Minute)
                        if minute<len(minutes) {minutes[minute].Add(1)}
                    }
                    done.Add(1)
                }
            }
        }()
    }
    wg.Wait()
    seconds:=time.Since(start).Seconds()
    client.CloseIdleConnections()
    var completed [10]int64
    for i:=range minutes {completed[i]=minutes[i].Load()}
    json.NewEncoder(os.Stdout).Encode(map[string]any{"mode":mode,"requests":done.Load(),
        "connections":connections.Load(),"errors":failures.Load(),"redials":redials.Load(),"slowest_ms":slowest.Load(),"frozen_ms":frozen.Load(),"seconds":seconds,
        "per_minute":completed,"rate":float64(done.Load())/seconds})
}
