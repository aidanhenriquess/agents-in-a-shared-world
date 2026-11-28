#!/usr/bin/env bash
# Rebuilds the pinned Flashback Server plugin jar from src/ (Zeffut/FlashbackServer at COMMIT, unmodified) plus
# bench-build.patch (build files only: the 1.21.11 adapter only, pinned snapshot versions, reproducible archives).
#   recorder/third_party/flashback/build.sh            # online: Gradle may download what is not cached yet
#   OFFLINE=1 recorder/third_party/flashback/build.sh  # offline: only _build/gradle-home (the first build fills it)
# Each build runs in a new folder _build/work-<stamp>/ (nothing is deleted). The result is compared with
# FlashbackServer-<VERSION>-<SHORT>.jar.sha256: the same sha256 means the pinned jar was reproduced. The pinned jar is
# written only if it does not exist yet; a different build is left in its work folder.
set -euo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"
COMMIT=2a1549593b78b4bce3cb3f9d48f9869d4e39c513
SHORT=2a15495
VERSION=1.2.4
JDK="${JDK:-/opt/homebrew/opt/openjdk@21/libexec/openjdk.jdk/Contents/Home}"
GRADLE="${GRADLE:-/opt/homebrew/bin/gradle}"
NAME="FlashbackServer-$VERSION-$SHORT.jar"
[ -x "$JDK/bin/javac" ] || { echo "JDK 21 not found at $JDK (set JDK=...)" >&2; exit 1; }
[ -x "$GRADLE" ] || { echo "gradle not found at $GRADLE (set GRADLE=...)" >&2; exit 1; }
[ -f "$HERE/src/settings.gradle.kts" ] || { echo "missing $HERE/src (see SOURCE.md: git archive of $COMMIT)" >&2; exit 1; }

WORK="$HERE/_build/work-$(date +%Y%m%d-%H%M%S)"
mkdir -p "$HERE/_build"
cp -R "$HERE/src" "$WORK"
patch -s -d "$WORK" -p1 < "$HERE/bench-build.patch"
echo "building in $WORK (JDK $("$JDK/bin/java" -version 2>&1 | head -1), $("$GRADLE" --version 2>/dev/null | grep '^Gradle'))"
( cd "$WORK" && JAVA_HOME="$JDK" GRADLE_USER_HOME="$HERE/_build/gradle-home" \
    "$GRADLE" --no-daemon --max-workers=2 --console=plain ${OFFLINE:+--offline} shadowJar ) > "$WORK.log" 2>&1 \
  || { tail -30 "$WORK.log"; echo "build failed; log $WORK.log" >&2; exit 1; }
JAR="$WORK/build/libs/FlashbackServer-$VERSION.jar"
SHA="$(shasum -a 256 "$JAR" | awk '{print $1}')"
echo "built $JAR"
echo "sha256 $SHA"
WANT="$(awk '{print $1}' "$HERE/$NAME.sha256" 2>/dev/null || true)"
if [ -n "$WANT" ]; then
  if [ "$SHA" = "$WANT" ]; then echo "OK: reproduces the pinned $NAME"; else echo "DIFFERS from the pinned $NAME ($WANT)" >&2; exit 2; fi
fi
if [ ! -e "$HERE/$NAME" ]; then
  cp "$JAR" "$HERE/$NAME"
  [ -n "$WANT" ] || echo "$SHA  $NAME" > "$HERE/$NAME.sha256"
  echo "wrote $HERE/$NAME"
fi
