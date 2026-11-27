#!/usr/bin/env python3
"""Records every connection to 127.0.0.1:<port> (LM Studio's 1234) during a mock scenario (validate_api_mock.sh
no_embedding), so the check can prove that nothing of the run connected to it.

  python port_watch.py <out.txt> [port]

If the port is free, it listens there and writes one "CONNECTION ..." line per accepted connection (closed at once, no
reply). If something already listens (LM Studio is running), it does not touch it and instead polls
`lsof -nP -iTCP:<port> -sTCP:ESTABLISHED` every 0.2 s, writing "LSOF ..." for every connection it sees. Runs until
killed.
"""
import socket
import subprocess
import sys
import time

out = sys.argv[1]
port = int(sys.argv[2]) if len(sys.argv) > 2 else 1234
f = open(out, "a", buffering=1)
s = socket.socket()
try:
    s.bind(("127.0.0.1", port))
    s.listen(64)
except OSError as e:
    s.close()
    f.write(f"MODE lsof (127.0.0.1:{port} is in use: {e}); polling established connections\n")
    seen = set()
    while True:
        r = subprocess.run(["lsof", "-nP", f"-iTCP:{port}", "-sTCP:ESTABLISHED"], capture_output=True, text=True)
        for ln in r.stdout.splitlines()[1:]:
            key = " ".join(ln.split()[:2] + ln.split()[-2:])
            if key not in seen:
                seen.add(key)
                f.write(f"LSOF {time.time():.1f} {ln}\n")
        time.sleep(0.2)
f.write(f"MODE listen on 127.0.0.1:{port}\n")
while True:
    c, addr = s.accept()
    f.write(f"CONNECTION {time.time():.1f} from {addr}\n")
    c.close()
