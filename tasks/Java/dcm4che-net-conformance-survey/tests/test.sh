#!/bin/bash
mkdir -p /logs/verifier
python3 "$(dirname "$0")/grade.py"
