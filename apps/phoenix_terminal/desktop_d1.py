"""Desktop decisions over the private host connection. Never open a second D1 model."""
import json
import sys
import threading

from contextlib import ExitStack
from transport import channel, exchange, receive, request, send

if __name__ == "__main__":
    if sys.argv[1:] == ["--release"]:
        try:
            print(json.dumps(request("d1_release")))
        except ConnectionError:
            pass
        sys.exit(0)
    queries = (json.loads(line) for line in sys.stdin) if sys.argv[1:] == ["--pipe"] else [json.load(sys.stdin)]
    with ExitStack() as leases:
        held = False
        for query in queries:
            if query == {"preload": True}:
                if not held:
                    sock, reader = leases.enter_context(channel(True))
                    send(sock, {"op": "d1_hold"})
                    if receive(reader).get("type") != "d1_accepted":
                        sys.exit("The shared host could not reserve D1.")
                    held = True
                print('{"accepted":true}', flush=True)
                continue
            result = exchange("d1", {"query": query}, threading.Event(), lambda _: None)
            if not result.get("success"):
                sys.exit(result.get("reply", "The D1 router is unavailable."))
            print(json.dumps(result["data"], ensure_ascii=True), flush=True)
