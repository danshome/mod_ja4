dnl
dnl  configure.ac for mod_ja4 -- JA4 fingerprint module for Apache 2.4
dnl
AC_PREREQ([2.69])
AC_INIT([mod_ja4], [1.0.0-rc2], [https://github.com/danshome/mod_ja4/issues])
AC_CONFIG_AUX_DIR([build])
AC_CONFIG_MACRO_DIR([m4])

AM_INIT_AUTOMAKE([foreign 1.12 -Wall -Werror subdir-objects])
AM_PROG_AR

LT_PREREQ([2.2.6])
LT_INIT([dlopen])

AC_PROG_CC

dnl ---------- Apache httpd via apxs ----------
AC_ARG_WITH([apxs], AS_HELP_STRING([--with-apxs=PATH],
        [Path to apxs binary [[apxs]]]),
    [APXS="$withval"], [APXS="apxs"])
AC_MSG_CHECKING([for apxs])
APXS=`which $APXS 2>/dev/null`
if test "x$APXS" = "x" -o ! -x "$APXS"; then
    AC_MSG_ERROR([apxs not found. Use --with-apxs=/path/to/apxs])
fi
AC_MSG_RESULT([$APXS])
AC_SUBST(APXS)

dnl Query httpd paths from apxs
HTTPD=`$APXS -q SBINDIR`/`$APXS -q progname`
HTTPD_INCLUDEDIR=`$APXS -q INCLUDEDIR`
HTTPD_LIBEXECDIR=`$APXS -q LIBEXECDIR`
HTTPD_SYSCONFDIR=`$APXS -q SYSCONFDIR`
APR_CONFIG=`$APXS -q APR_CONFIG`
APU_CONFIG=`$APXS -q APU_CONFIG`
AC_SUBST(HTTPD)
AC_SUBST(HTTPD_INCLUDEDIR)
AC_SUBST(HTTPD_LIBEXECDIR)
AC_SUBST(HTTPD_SYSCONFDIR)
AC_SUBST(APR_CONFIG)
AC_SUBST(APU_CONFIG)

dnl APR flags
APR_CFLAGS=`$APR_CONFIG --cflags --cppflags --includes 2>/dev/null`
APR_LDFLAGS=`$APR_CONFIG --link-ld --libs 2>/dev/null`
if test -n "$APU_CONFIG" -a -x "$APU_CONFIG"; then
    APU_CFLAGS=`$APU_CONFIG --includes 2>/dev/null`
    APU_LDFLAGS=`$APU_CONFIG --link-ld --libs 2>/dev/null`
fi
AC_SUBST(APR_CFLAGS)
AC_SUBST(APR_LDFLAGS)
AC_SUBST(APU_CFLAGS)
AC_SUBST(APU_LDFLAGS)

dnl ---------- OpenSSL / libcrypto ----------
PKG_CHECK_MODULES([OPENSSL], [openssl >= 3.5.10])

dnl ---------- Optional: curl for tests ----------
AC_CHECK_PROG([CURL], [curl], [curl])
AC_SUBST(CURL)

dnl ---------- Optional: openssl CLI for tests ----------
AC_CHECK_PROG([OPENSSL_BIN], [openssl], [openssl])
AC_SUBST(OPENSSL_BIN)

dnl ---------- Optional: pytest ----------
AC_CHECK_PROG([PYTEST], [pytest], [pytest], [])
if test "x$PYTEST" = "x"; then
    AC_MSG_CHECKING([for python3 -m pytest])
    if python3 -m pytest --version >/dev/null 2>&1; then
        PYTEST="python3 -m pytest"
        AC_MSG_RESULT([yes])
    else
        AC_MSG_RESULT([no])
    fi
fi
AC_SUBST(PYTEST)

dnl ---------- werror option ----------
AC_ARG_ENABLE([werror],
    AS_HELP_STRING([--enable-werror], [Treat warnings as errors]),
    [if test "$enableval" = "yes"; then WERROR_CFLAGS="-Werror"; fi])
AC_SUBST(WERROR_CFLAGS)

dnl ---------- Output ----------
AC_CONFIG_FILES([
    Makefile
    test/Makefile
    test/pyhttpd/config.ini
])
AC_OUTPUT

AC_MSG_RESULT([
    mod_ja4 $PACKAGE_VERSION configuration:
        apxs:       $APXS
        httpd:      $HTTPD
        modules:    $HTTPD_LIBEXECDIR
        OpenSSL:    $OPENSSL_CFLAGS $OPENSSL_LIBS
        curl:       $CURL
        pytest:     $PYTEST
])
