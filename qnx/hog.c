/*
 * hog.c - a CPU-burst thread vs the sporadic scheduler.
 *
 * Two threads on one CPU:
 *   V (priority 30) needs 200 us every 5 ms, deadline 2 ms.
 *   R (priority 40) burns 8 ms then sleeps 2 ms.
 *
 * --policy=fifo      R is plain SCHED_FIFO: V is starved during each burst.
 * --policy=sporadic  R is SCHED_SPORADIC with a 2 ms budget and low priority 5:
 *                    after 2 ms it drops to priority 5 and V runs.
 *
 * V counts its own misses so the trace analysis can be cross-checked.
 *
 * Build: qcc -O2 -g -Wall -o hog hog.c
 * Run:   ./hog --policy=sporadic --seconds=10
 */

#include <errno.h>
#include <pthread.h>
#include <sched.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>
#include <unistd.h>

#include <sys/neutrino.h>

#include "markers.h"

#define PRIO_VICTIM  30
#define PRIO_ROGUE   40
#define PRIO_LOW      5

#define V_PERIOD_US   5000
#define V_DEADLINE_US 2000
#define V_WORK_US      200

#define R_BURN_US     8000
#define R_SLEEP_US    2000

enum policy_mode { POLICY_FIFO, POLICY_SPORADIC };

static enum policy_mode policy = POLICY_FIFO;
static volatile int stop_flag;

static unsigned long v_jobs;
static unsigned long v_misses;
static long v_worst_us;

static long diff_us(const struct timespec *a, const struct timespec *b)
{
    return (b->tv_sec - a->tv_sec) * 1000000L + (b->tv_nsec - a->tv_nsec) / 1000L;
}

static void busy_us(long us)
{
    struct timespec start, now;
    clock_gettime(CLOCK_MONOTONIC, &start);
    do {
        clock_gettime(CLOCK_MONOTONIC, &now);
    } while (diff_us(&start, &now) < us);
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

static void pin_cpu(int cpu)
{
    uintptr_t mask = (uintptr_t)1 << cpu;
    if (ThreadCtl(_NTO_TCTL_RUNMASK, (void *)mask) == -1) {
        perror("ThreadCtl RUNMASK");
    }
}

static void *thread_rogue(void *unused)
{
    struct sched_param param;
    int status;

    (void)unused;
    pin_cpu(0);
    memset(&param, 0, sizeof(param));
    param.sched_priority = PRIO_ROGUE;
    if (policy == POLICY_SPORADIC) {
        /* POSIX sporadic parameters: 2 ms budget every 10 ms, low prio 5. */
        param.sched_ss_init_budget.tv_sec = 0;
        param.sched_ss_init_budget.tv_nsec = 2000000;
        param.sched_ss_low_priority = PRIO_LOW;
        param.sched_ss_repl_period.tv_sec = 0;
        param.sched_ss_repl_period.tv_nsec = 10000000;
        param.sched_ss_max_repl = 1;
    }
    status = pthread_setschedparam(
        pthread_self(), policy == POLICY_SPORADIC ? SCHED_SPORADIC : SCHED_FIFO, &param);
    if (status != 0) {
        fprintf(stderr, "rogue setschedparam: %s\n", strerror(status));
    }

    while (!stop_flag) {
        busy_us(R_BURN_US);
        sleep_us(R_SLEEP_US);
    }
    return NULL;
}

static void *thread_victim(void *unused)
{
    struct sched_param param;
    struct timespec next;

    (void)unused;
    pin_cpu(0);
    memset(&param, 0, sizeof(param));
    param.sched_priority = PRIO_VICTIM;
    pthread_setschedparam(pthread_self(), SCHED_FIFO, &param);

    clock_gettime(CLOCK_MONOTONIC, &next);
    while (!stop_flag) {
        struct timespec release = next;
        struct timespec done;
        long response;

        MARKER("JOB_BEGIN V");
        busy_us(V_WORK_US);
        MARKER("JOB_END V");

        clock_gettime(CLOCK_MONOTONIC, &done);
        response = diff_us(&release, &done);
        v_jobs++;
        if (response > v_worst_us) {
            v_worst_us = response;
        }
        if (response > V_DEADLINE_US) {
            v_misses++;
        }

        next.tv_nsec += V_PERIOD_US * 1000L;
        while (next.tv_nsec >= 1000000000L) {
            next.tv_nsec -= 1000000000L;
            next.tv_sec++;
        }
        clock_nanosleep(CLOCK_MONOTONIC, TIMER_ABSTIME, &next, NULL);
    }
    return NULL;
}

int main(int argc, char **argv)
{
    const char *policy_name = "fifo";
    int seconds = 10;
    pthread_t rogue, victim;

    for (int i = 1; i < argc; i++) {
        if (strncmp(argv[i], "--policy=", 9) == 0) {
            policy_name = argv[i] + 9;
        } else if (strcmp(argv[i], "--policy") == 0 && i + 1 < argc) {
            policy_name = argv[++i];
        } else if (strncmp(argv[i], "--seconds=", 10) == 0) {
            seconds = atoi(argv[i] + 10);
        } else if (strcmp(argv[i], "--seconds") == 0 && i + 1 < argc) {
            seconds = atoi(argv[++i]);
        } else {
            fprintf(stderr, "usage: %s [--policy fifo|sporadic] [--seconds N]\n", argv[0]);
            return 1;
        }
    }
    if (strcmp(policy_name, "sporadic") == 0) {
        policy = POLICY_SPORADIC;
    } else if (strcmp(policy_name, "fifo") != 0) {
        fprintf(stderr, "unknown policy: %s\n", policy_name);
        return 1;
    }

    printf("hog: policy=%s seconds=%d\n", policy_name, seconds);
    if (pthread_create(&rogue, NULL, thread_rogue, NULL) != 0) {
        perror("pthread_create");
        return 1;
    }
    sleep_us(100000);
    if (pthread_create(&victim, NULL, thread_victim, NULL) != 0) {
        perror("pthread_create");
        return 1;
    }

    sleep((unsigned)seconds);
    stop_flag = 1;
    pthread_join(victim, NULL);
    pthread_join(rogue, NULL);

    printf("RESULT policy=%s jobs=%lu misses=%lu worst_us=%ld\n",
           policy_name, v_jobs, v_misses, v_worst_us);
    return 0;
}
