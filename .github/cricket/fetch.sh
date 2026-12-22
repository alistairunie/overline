#!/bin/bash
# Cricsheet's men's files for Overline's cricket research: T20s for cricket-bbl.json, and Tests and one-dayers with them
# for the internationals (cricket-test.json, cricket-odi.json, cricket-t20i.json).
#   full    every league's download and the people register (once a week; the workflow keeps them a week)
#   recent  the matches added in the last seven days (each run)
set -euo pipefail
UA="Overline-Cricket/8.5.14 (+https://overlinestats.com/)"
D=${CRIC_DIR:-cric}
mkdir -p "$D/raw" "$D/zips"
# a download that isn't a zip (a page in its place; the first run on GitHub got one) is tried once more a minute
# later, then stops the run saying what came back (the next run, twelve hours on, tries again)
get(){
  local w n
  for n in 1 2; do
    w=$(curl -fsSL --retry 3 --retry-delay 30 -A "$UA" -w '%{http_code} %{content_type} %{url_effective}' -o "$D/zips/$1.zip" "https://cricsheet.org/downloads/$1.zip")
    if [ "$(head -c 2 "$D/zips/$1.zip")" = "PK" ]; then return 0; fi
    echo "$1.zip isn't a zip (try $n): $w, $(wc -c < "$D/zips/$1.zip") bytes:"; head -c 400 "$D/zips/$1.zip" | tr -cd '[:print:]\n'; echo
    if [ $n -eq 1 ]; then sleep 60; fi
  done
  exit 3
}
unpack(){ rm -rf "$D/raw/$2"; mkdir -p "$D/raw/$2"; unzip -q -o "$D/zips/$1.zip" -d "$D/raw/$2"; }
if [ "${1:-}" = full ]; then
  for z in bbl_male_json ipl_male_json hnd_male_json sat_male_json ilt_male_json bpl_male_json ntb_male_json etpl_male_json t20s_male_json tests_male_json odis_male_json; do
    get $z; unpack $z $z; sleep 2
  done
  curl -fsSL --retry 3 --retry-delay 30 -A "$UA" -o "$D/people.csv" https://cricsheet.org/register/people.csv
else
  get recently_added_7_male_json; unpack recently_added_7_male_json recent
fi
ls "$D/raw" | while read f; do echo "$f $(ls "$D/raw/$f" | wc -l)"; done
