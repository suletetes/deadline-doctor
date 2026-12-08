/*
 * inversion.c - deliberate priority inversion for Deadline Doctor.
 *
 * Three threads share one CPU:
 *   L (priority 10) holds the lock and does a long critical section
 *   M (priority 20) burns CPU
 *   H (priority 30) needs the lock every 5 ms, deadline 3 ms
 *
 * Lock variants (--lock):
 *   sem         POSIX semaphore              -> no priority inheritance -> inversion
 *   mutex-pi    PI mutex (QNX default)        -> bounded blocking
 *   mutex-none  mutex with PTHREAD_PRIO_NONE  -> inversion with a mutex
 *
 * H counts its own deadline misses and prints them, so the trace-based
 * analysis can be cross-checked against what the program observed itself.
 *
 * Build: qcc -O2 -g -Wall -o inversion inversion.c
 * Run:   ./inversion --lock=sem --seconds=10
 */

#include <errno.h>
#include <pthread.h>
#include <semaphore.h>
#include <sched.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>
#include <unistd.h>

#include <sys/neutrino.h>

#include "markers.h"

#define PRIO_H 30
#define PRIO_M 20
#define PRIO_L 10

#define H_PERIOD_US   5000
#define H_DEADLINE_US 3000
#define H_WORK_US      200

#define L_PERIOD_US   5000
#define L_CRIT_US     1500

#define M_BURN_US    10000
#define M_SLEEP_US    1000

enum lock_mode { LOCK_SEM, LOCK_MUTEX_PI, LOCK_MUTEX_NONE };

static enum lock_mode mode = LOCK_SEM;
static sem_t sem_lock;
static pthread_mutex_t mutex_lock;

static volatile int stop_flag;

static unsigned long h_jobs;
static unsigned long h_misses;
static long h_worst_us;

/* ------------------------------------------------------------------ */
/* helpers                                                             */
/* ------------------------------------------------------------------ */

static long us_since(const struct timespec *start)
{
    struct timespec now;
    clock_gettime(CLOCK_MONOTONIC, &now);
    return (now.tv_sec - start->tv_sec) * 1000000L +
           (now.tv_nsec - start->tv_nsec) / 1000L;
}

static long diff_us(const struct timespec *a, const struct timespec *b)
{
    return (b->tv_sec - a->tv_sec) * 1000000L + (b->tv_nsec - a->tv_nsec) / 1000L;
}

static void busy_us(long us)
{
    struct timespec start;
    clock_gettime(CLOCK_MONOTONIC, &start);
    while (us_since(&start) < us) {
        /* spin */
    }
}

static void sleep_us(long us)
{
    struct timespec ts;
    if (us <= 0) {
        return;
    }
    ts.tv_sec = us / 1000000;
    ts.tv_nsec = (us % 1000000) * 1000;
    nanosleep(&ts, NULL);
}

static void set_realtime(int priority)
{
    struct sched_param param;
    memset(&param, 0, sizeof(param));
    param.sched_priority = priority;
    if (pthread_setschedparam(pthread_self(), SCHED_FIFO, &param) != 0) {
        perror("pthread_setschedparam");
    }
}

static void name_thread(const char *name)
{
    /* Makes the kernel trace readable (PROCTHREAD_NAME). */
    pthread_setname_np(pthread_self(), name);
}

static void pin_cpu(int cpu)
{
    uintptr_t mask = (uintptr_t)1 << cpu;
    if (ThreadCtl(_NTO_TCTL_RUNMASK, (void *)mask) == -1) {
        perror("ThreadCtl RUNMASK");
    }
}

static void lock_acquire(void)
{
    switch (mode) {
    case LOCK_SEM:
        sem_wait(&sem_lock);
        break;
    case LOCK_MUTEX_PI:
    case LOCK_MUTEX_NONE:
        pthread_mutex_lock(&mutex_lock);
        break;
    }
}

static void lock_release(void)
{
    switch (mode) {
    case LOCK_SEM:
        sem_post(&sem_lock);
        break;
    case LOCK_MUTEX_PI:
    case LOCK_MUTEX_NONE:
        pthread_mutex_unlock(&mutex_lock);
        break;
    }
}

/* ------------------------------------------------------------------ */
/* threads                                                             */
/* ------------------------------------------------------------------ */

static void *thread_l(void *unused)
{
    (void)unused;
    pin_cpu(0);
    name_thread("L");
    set_realtime(PRIO_L);
    while (!stop_flag) {
        lock_acquire();
        MARKER("LOCK_BEGIN");
        busy_us(L_CRIT_US);
        MARKER("LOCK_END");
        lock_release();
        sleep_us(L_PERIOD_US - L_CRIT_US);
    }
    return NULL;
}

static void *thread_m(void *unused)
{
    (void)unused;
    pin_cpu(0);
    name_thread("M");
    set_realtime(PRIO_M);
    while (!stop_flag) {
        busy_us(M_BURN_US);
        sleep_us(M_SLEEP_US);
    }
    return NULL;
}

static void *thread_h(void *unused)
{
    struct timespec next;
    (void)unused;
    pin_cpu(0);
    name_thread("H");
    set_realtime(PRIO_H);
    clock_gettime(CLOCK_MONOTONIC, &next);
    while (!stop_flag) {
        struct timespec release;
        struct timespec done;

        /* Measure from the job's own begin marker so the trace-based analysis
         * and this counter use identical semantics. */
        MARKER("JOB_BEGIN H");
        clock_gettime(CLOCK_MONOTONIC, &release);
        lock_acquire();
        busy_us(H_WORK_US);
        lock_release();
        MARKER("JOB_END H");

        clock_gettime(CLOCK_MONOTONIC, &done);
        long response = diff_us(&release, &done);
        h_jobs++;
        if (response > h_worst_us) {
            h_worst_us = response;
        }
        if (response > H_DEADLINE_US) {
            h_misses++;
        }

        next.tv_nsec += H_PERIOD_US * 1000L;
        while (next.tv_nsec >= 1000000000L) {
            next.tv_nsec -= 1000000000L;
            next.tv_sec++;
        }
        clock_nanosleep(CLOCK_MONOTONIC, TIMER_ABSTIME, &next, NULL);
    }
    return NULL;
}

/* ------------------------------------------------------------------ */
/* main                                                                */
/* ------------------------------------------------------------------ */

static void usage(const char *argv0)
{
    fprintf(stderr,
            "usage: %s [--lock sem|mutex-pi|mutex-none] [--seconds N]\n", argv0);
}

int main(int argc, char **argv)
{
    const char *lock_name = "sem";
    int seconds = 10;
    pthread_t th_l, th_m, th_h;
    pthread_mutexattr_t attr;

    for (int i = 1; i < argc; i++) {
        if (strncmp(argv[i], "--lock=", 7) == 0) {
            lock_name = argv[i] + 7;
        } else if (strcmp(argv[i], "--lock") == 0 && i + 1 < argc) {
            lock_name = argv[++i];
        } else if (strncmp(argv[i], "--seconds=", 10) == 0) {
            seconds = atoi(argv[i] + 10);
        } else if (strcmp(argv[i], "--seconds") == 0 && i + 1 < argc) {
            seconds = atoi(argv[++i]);
        } else {
            usage(argv[0]);
            return 1;
        }
    }

    if (strcmp(lock_name, "sem") == 0) {
        mode = LOCK_SEM;
    } else if (strcmp(lock_name, "mutex-pi") == 0) {
        mode = LOCK_MUTEX_PI;
    } else if (strcmp(lock_name, "mutex-none") == 0) {
        mode = LOCK_MUTEX_NONE;
    } else {
        usage(argv[0]);
        return 1;
    }

    sem_init(&sem_lock, 0, 1);
    pthread_mutexattr_init(&attr);
    pthread_mutexattr_setprotocol(
        &attr, mode == LOCK_MUTEX_NONE ? PTHREAD_PRIO_NONE : PTHREAD_PRIO_INHERIT);
    pthread_mutex_init(&mutex_lock, &attr);

    printf("inversion: lock=%s seconds=%d\n", lock_name, seconds);

    if (pthread_create(&th_l, NULL, thread_l, NULL) != 0 ||
        pthread_create(&th_m, NULL, thread_m, NULL) != 0) {
        perror("pthread_create");
        return 1;
    }
    /* Give L and M time to set their priorities before H starts. */
    sleep_us(100000);
    if (pthread_create(&th_h, NULL, thread_h, NULL) != 0) {
        perror("pthread_create");
        return 1;
    }

    sleep((unsigned)seconds);
    stop_flag = 1;

    pthread_join(th_h, NULL);
    pthread_join(th_m, NULL);
    pthread_join(th_l, NULL);

    printf("RESULT lock=%s jobs=%lu misses=%lu worst_us=%ld\n",
           lock_name, h_jobs, h_misses, h_worst_us);
    return 0;
}
