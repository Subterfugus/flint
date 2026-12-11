#!/usr/bin/env python3
"""Receive the guest's kernel messages from netconsole (UDP) and write them,
each line prefixed with the host's wall-clock time, to FILE.
  kmsg-listen.py PORT FILE"""
import socket, sys, time
port, path = int(sys.argv[1]), sys.argv[2]
s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
s.bind(("127.0.0.1", port))
with open(path, "a", buffering=1) as f:
    while True:
        data = s.recv(65535).decode(errors="replace")
        for line in data.splitlines():
            if line.strip():
                f.write(f"{time.time():.3f} {line}\n")
