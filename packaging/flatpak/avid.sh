#!/bin/sh
# Avid's launcher inside the Flatpak: the package lives in /app/lib/avid.
export PYTHONPATH="/app/lib/avid${PYTHONPATH:+:$PYTHONPATH}"
exec python3 -m avid "$@"
