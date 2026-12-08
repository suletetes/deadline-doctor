#ifndef DD_MARKERS_H
#define DD_MARKERS_H

#include <sys/trace.h>

/*
 * Emit a user string event into the QNX kernel trace.
 *
 * Deadline Doctor decodes traces with traceprinter and scans user-event
 * strings for JOB_BEGIN / JOB_END / LOCK_BEGIN / LOCK_END tokens. Keeping
 * markers behind this helper means the instrumentation contract lives in
 * exactly one place.
 *
 * If the SDP headers don't expose the user-string command (older SDP), the
 * marker compiles to a no-op so the workload still builds.
 */
static inline void dd_marker(const char *text)
{
#if defined(_NTO_TRACE_INSERTUSRSTREVENT) && defined(_NTO_TRACE_USERFIRST)
    TraceEvent(_NTO_TRACE_INSERTUSRSTREVENT, _NTO_TRACE_USERFIRST, text);
#else
    (void)text;
#endif
}

#define MARKER(text) dd_marker(text)

#endif /* DD_MARKERS_H */
