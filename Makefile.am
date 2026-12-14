ACLOCAL_AMFLAGS = -I m4

SUBDIRS = . test

# mod_ja4 shared module -- built with libtool, installed via apxs
lib_LTLIBRARIES = mod_ja4.la

mod_ja4_la_SOURCES = mod_ja4.c
mod_ja4_la_CFLAGS  = \
	-I@HTTPD_INCLUDEDIR@ \
	@APR_CFLAGS@ @APU_CFLAGS@ \
	@OPENSSL_CFLAGS@ \
	@WERROR_CFLAGS@ \
	-std=c99 -D_GNU_SOURCE
mod_ja4_la_LDFLAGS = \
	-module -avoid-version \
	@APR_LDFLAGS@ @APU_LDFLAGS@ \
	@OPENSSL_LIBS@

# Install the .so into Apache's modules directory
install-exec-local:
	@APXS@ -i -n ja4 mod_ja4.la

# ---------- Unit tests ----------
check_PROGRAMS = test_ja4_unit

test_ja4_unit_SOURCES = test/unit/test_ja4_unit.c
test_ja4_unit_CFLAGS  = \
	-DTESTING @OPENSSL_CFLAGS@
test_ja4_unit_LDADD = @OPENSSL_LIBS@

TESTS = test_ja4_unit

# ---------- Integration / e2e tests via pytest ----------
.PHONY: test test-unit test-itest

test-unit: test_ja4_unit
	./test_ja4_unit

test-itest: mod_ja4.la
	cd test && $(MAKE) pytest

test: test-unit test-itest

# ---------- Dist extras ----------
EXTRA_DIST = \
	buildconf \
	README.md \
	CONTRIBUTING.md \
	SECURITY.md CHANGELOG.md CODE_OF_CONDUCT.md SUPPORT.md \
	docs \
	LICENSE-JA4 NOTICE LICENSE \
	Makefile.apxs \
	test/conftest.py \
	test/pyhttpd/__init__.py \
	test/pyhttpd/config.ini.in \
	test/pyhttpd/env.py \
	test/modules/__init__.py \
	test/modules/ja4/__init__.py \
	test/modules/ja4/conftest.py \
	test/modules/ja4/env.py \
	test/modules/ja4/test_200_ja4.py \
	test/modules/ja4/test_300_server.py \
	test/modules/ja4/test_001_httpd_alive.py \
	test/modules/ja4/htdocs/cgi-bin/env.py \
	test/unit/vectors.h test/unit/Makefile \
	test/measure.py ci windows \
	test/requirements.txt
