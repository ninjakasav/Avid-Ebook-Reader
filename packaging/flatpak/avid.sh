#!/bin/sh
# Avid's launcher inside the Flatpak: the package lives in /app/lib/avid.
export PYTHONPATH="/app/lib/avid${PYTHONPATH:+:$PYTHONPATH}"
# -P: never import from the folder Avid is started in.
exec python3 -P -m avid "$@"
