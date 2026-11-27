#!/usr/bin/env bash
# Offline build of McRec.jar (no Gradle/Maven, no downloads).
#   recorder/build.sh            -> build/McRec.jar, build/McRec.jar.sha256, build/build_info.json
#   recorder/build.sh --test     -> also compiles + runs test/SelfTest.java
set -euo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"
BENCH="$(cd "$HERE/.." && pwd)"
JDK="${JDK:-/opt/homebrew/opt/openjdk@21/bin}"
LIBS="$BENCH/server/live/libraries"
[ -x "$JDK/javac" ] || { echo "javac not found in $JDK (set JDK=...)" >&2; exit 1; }
[ -d "$LIBS" ] || { echo "missing $LIBS (start the live server once so Paper unpacks its libraries)" >&2; exit 1; }
CP="$(find "$LIBS" -name '*.jar' | sort | paste -sd: -)"
OUT="$HERE/build"
CLS="$OUT/classes"
mkdir -p "$CLS"

SRC=( "$HERE"/src/main/java/bench/mcrec/*.java )
"$JDK/javac" --release 21 -encoding UTF-8 -Xlint:-options -nowarn -cp "$CP" -d "$CLS" "${SRC[@]}"
cp "$HERE/src/main/resources/plugin.yml" "$HERE/src/main/resources/config.yml" "$CLS/"

cat > "$OUT/MANIFEST.MF" <<EOF
Manifest-Version: 1.0
paperweight-mappings-namespace: mojang
Created-By: mc-capacity-bench recorder/build.sh
EOF
# Reproducible jar: fixed file order and a fixed entry date (jar --date), so the same sources always give the same
# sha256 and a run's recorded jar hash identifies the code exactly.
( cd "$CLS" && "$JDK/jar" --create --date="2026-01-01T00:00:02Z" --file "$OUT/McRec.jar" --manifest "$OUT/MANIFEST.MF" \
    plugin.yml config.yml $(find bench -name '*.class' | sort) )

SHA="$(shasum -a 256 "$OUT/McRec.jar" | awk '{print $1}')"
echo "$SHA  McRec.jar" > "$OUT/McRec.jar.sha256"
API_JAR="$(find "$LIBS" -name 'paper-api-*.jar' | head -1)"
API_SHA="$(shasum -a 256 "$API_JAR" | awk '{print $1}')"
SRC_SHA="$(cat "${SRC[@]}" "$HERE/src/main/resources/plugin.yml" | shasum -a 256 | awk '{print $1}')"
JV="$("$JDK/javac" -version 2>&1)"
cat > "$OUT/build_info.json" <<EOF
{"jar":"McRec.jar","sha256":"$SHA","built":"$(date -u +%Y-%m-%dT%H:%M:%SZ)","javac":"$JV","release":21,
 "paper_api":"$(basename "$API_JAR")","paper_api_sha256":"$API_SHA","sources_sha256":"$SRC_SHA",
 "plugin_version":"$(grep '^version:' "$HERE/src/main/resources/plugin.yml" | awk '{print $2}')"}
EOF
echo "built $OUT/McRec.jar sha256=$SHA"

if [ "${1:-}" = "--test" ]; then
  TCLS="$OUT/test-classes"
  mkdir -p "$TCLS"
  "$JDK/javac" --release 21 -encoding UTF-8 -nowarn -cp "$CLS:$CP" -d "$TCLS" "$HERE/test/SelfTest.java"
  "$JDK/java" -cp "$TCLS:$CLS:$CP" bench.mcrec.SelfTest
fi
