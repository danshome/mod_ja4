#!/usr/bin/env bash
# Build supported versions in their own prefix on the hosted test runner.
set -euo pipefail
dest="$HOME/ja4-stack"
export PATH="$dest/bin:$PATH" LD_LIBRARY_PATH="$dest/lib:$dest/lib64:${LD_LIBRARY_PATH:-}"
export PKG_CONFIG_PATH="$dest/lib/pkgconfig:$dest/lib64/pkgconfig"
export CPPFLAGS="-I$dest/include" LDFLAGS="-L$dest/lib -L$dest/lib64"
if [[ "$RUNNER_OS" == macOS ]]; then
  brew install apr apr-util pcre2 openssl@3 nghttp2
  apr=$(brew --prefix apr)
  apu=$(brew --prefix apr-util)
  ssl=$(brew --prefix openssl@3)
  export PKG_CONFIG_PATH="$ssl/lib/pkgconfig:$apu/lib/pkgconfig:$PKG_CONFIG_PATH"
  export CPPFLAGS="-I$ssl/include -I$apu/include/apr-1 $CPPFLAGS"
else
  sudo apt-get update -q
  sudo apt-get install -y libapr1-dev libexpat1-dev libpcre2-dev libnghttp2-dev libtool-bin python3-venv
  apr=/usr
  export OPENSSL_CONF=/etc/ssl/openssl.cnf
  apu="$dest"
  ssl="$dest"
fi
apache_source() {
  local url="https://downloads.apache.org/$1/$2.tar.bz2"
  curl --proto '=https' -fsSL --retry 3 "$url" -o "$2.tar.bz2"
  curl --proto '=https' -fsSL --retry 3 "$url.sha256" -o digest
  grep -iq "$(shasum -a 256 "$2.tar.bz2" | cut -d' ' -f1)" digest
  tar -xjf "$2.tar.bz2"
}
if [[ ! -x "$dest/bin/httpd" ]]; then
  mkdir -p "$dest"
  pushd "$RUNNER_TEMP"
  if [[ "$RUNNER_OS" == Linux ]]; then
    url=https://github.com/openssl/openssl/releases/download/openssl-3.5.10/openssl-3.5.10.tar.gz
    curl -fsSL --retry 3 "$url" -o ssl.tar.gz
    curl -fsSL --retry 3 "$url.sha256" -o digest
    grep -iq "$(sha256sum ssl.tar.gz | cut -d' ' -f1)" digest
    tar xzf ssl.tar.gz
    (cd openssl-3.5.10 && ./Configure --prefix="$dest" --libdir=lib no-tests && make -s -j4 build_sw && make -s install_sw)
    apache_source apr apr-util-1.6.6
    (cd apr-util-1.6.6 && ./configure --prefix="$dest" --with-apr=/usr/bin/apr-1-config && make -s -j4 && make -s install)
  fi
  apache_source httpd httpd-2.4.72
  (cd httpd-2.4.72 && ./configure --prefix="$dest" --with-apr="$apr/bin/apr-1-config" --with-apr-util="$apu/bin/apu-1-config" --with-ssl="$ssl" --with-mpm=event --enable-so --enable-ssl --enable-http2 --enable-mods-shared=most --enable-cgi --disable-cgid && make -s -j4 && make -s install)
  popd
fi
export PATH="$dest/bin:$ssl/bin:$apu/bin:$PATH"
httpd -v
openssl version
apxs -c -Wc,"$CPPFLAGS" -Wl,"-L$ssl/lib -lcrypto" mod_ja4.c
make -C test/unit
if [[ "$RUNNER_OS" == Linux ]]; then make -C test/unit asan; fi
python3 -m venv "$RUNNER_TEMP/ja4venv"
source "$RUNNER_TEMP/ja4venv/bin/activate"
pip install -r test/requirements.txt
cd test
python -m pytest -v modules/ja4/
