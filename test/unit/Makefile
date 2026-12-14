##
## Makefile for mod_ja4 unit tests
##

SSL_CFLAGS  := $(shell pkg-config --cflags openssl 2>/dev/null || echo -I/opt/homebrew/opt/openssl@3/include)
SSL_LDFLAGS := $(shell pkg-config --libs   openssl 2>/dev/null || echo -L/opt/homebrew/opt/openssl@3/lib -lcrypto)

CC          ?= cc
CFLAGS      := -g -Wall -Wextra -DTESTING $(SSL_CFLAGS)
LDFLAGS     := $(SSL_LDFLAGS)

BIN         := test_ja4_unit

.PHONY: all build run clean asan

all: build run

build: $(BIN)

$(BIN): test_ja4_unit.c ../../mod_ja4.c vectors.h
	$(CC) $(CFLAGS) -o $@ $< $(LDFLAGS)

run: $(BIN)
	./$(BIN)

asan: test_ja4_unit.c ../../mod_ja4.c vectors.h
	$(CC) $(CFLAGS) -fsanitize=address -fno-omit-frame-pointer \
		-o test_ja4_asan $< $(LDFLAGS) -fsanitize=address
	./test_ja4_asan

clean:
	rm -f $(BIN) test_ja4_asan *.o
	rm -rf *.dSYM
