"""Copies stdin to stdout and writes the wall-clock time of the first byte to the file named in argv[1]."""
import sys, time
i, o = sys.stdin.buffer, sys.stdout.buffer
b = i.read1(1 << 20)
open(sys.argv[1], "w").write(repr(time.time()))
while b:
    o.write(b); o.flush(); b = i.read1(1 << 20)
