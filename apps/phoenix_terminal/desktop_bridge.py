"""Adapt the desktop's existing JSON-lines voice/chat protocol to the shared host."""
from queue import Queue
from threading import Event, Thread

from transport import channel, exchange, receive, send


def run(emit, read_jobs):
    jobs, shutdown = Queue(), Event()
    # The Windows app starts the host outside its lifetime job. A desktop
    # worker must never start a competing host that its own shutdown could kill.
    with channel(wait_for_host=True) as (sock, reader):
        send(sock, {"op": "desktop"})
        first = receive(reader)
        if first.get("type") != "bridge_ready":
            raise RuntimeError(first.get("reply", "Shared gatekeeper failed to start."))
        emit(**first["data"])
        Thread(target=read_jobs, args=(jobs, shutdown), daemon=True).start()
        for job, stop, cancel in iter(jobs.get, None):
            if shutdown.is_set():
                return
            def report(event):
                if event["type"] == "bridge":
                    emit(**event["data"])
            reply = exchange("bridge_job", {"job": job}, cancel, report, stop=stop)
            if not reply.get("success") and not cancel.is_set():
                emit("error", id=job.get("id"), text=reply.get("reply", "Phoenix bridge failed."))
