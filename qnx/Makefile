# Deadline Doctor QNX workload
#
# qcc/libtoolchain come from the QNX SDP environment:
#   source ~/qnx800/qnxsdp-env.sh
#
# pthread/semaphore symbols live in QNX's libc, so no extra -l flags are
# needed on a standard SDP. If your SDP errors on undefined pthread symbols,
# add -lpthread.

QCC ?= qcc
CFLAGS ?= -O2 -g -Wall -Wextra -std=gnu11
TARGETS := inversion hog

all: $(TARGETS)

inversion: inversion.c markers.h
	$(QCC) $(CFLAGS) -o $@ inversion.c

hog: hog.c markers.h
	$(QCC) $(CFLAGS) -o $@ hog.c

clean:
	rm -f $(TARGETS)

.PHONY: all clean
