#!/bin/sh
python seed_corpus.py 2>/dev/null || true
exec "$@"