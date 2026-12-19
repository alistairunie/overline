#!/bin/bash
# Cricsheet's men's T20 files for Overline's BBL research (cricket-bbl.json).
#   full    every league's download and the people register (once a week; the workflow keeps them a week)
#   recent  the matches added in the last seven days (each run)
set -euo pipefail
UA="Overline-Cricket/8.5.14 (+https://overlinestats.com/)"
D=${CRIC_DIR:-cric}
mkdir -p "$D/raw" "$D/zips"
get(){ curl -fsSL --retry 3 --retry-delay 30 -A "$UA" -o "$D/zips/$1.zip" "https://cricsheet.org/downloads/$1.zip"; }
unpack(){ rm -rf "$D/raw/$2"; mkdir -p "$D/raw/$2"; unzip -q -o "$D/zips/$1.zip" -d "$D/raw/$2"; }
if [ "${1:-}" = full ]; then
  for z in bbl_male_json ipl_male_json hnd_male_json sat_male_json ilt_male_json bpl_male_json ntb_male_json etpl_male_json t20s_male_json; do
    get $z; unpack $z $z; sleep 2
  done
  curl -fsSL --retry 3 --retry-delay 30 -A "$UA" -o "$D/people.csv" https://cricsheet.org/register/people.csv
else
  get recently_added_7_male_json; unpack recently_added_7_male_json recent
fi
ls "$D/raw" | while read f; do echo "$f $(ls "$D/raw/$f" | wc -l)"; done
