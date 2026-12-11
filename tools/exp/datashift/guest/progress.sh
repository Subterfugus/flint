#!/bin/bash
# W0.3: last progress of the running reencrypt (percent), from /run/hx/reenc.log
tac /run/hx/reenc.log 2>/dev/null | grep -m1 '"device_bytes"' | python3 -c 'import json,sys; j=json.loads(sys.stdin.read()); print("%.1f" % (100*int(j["device_bytes"])/int(j["device_size"])))' 2>/dev/null
