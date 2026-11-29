# Source this file: keeps every tool, cache and temp file of the environment under
# ../.runtimes/livecraft, next to this checkout.
_PRO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
export LIVECRAFT_ROOT="$_PRO_ROOT"
export LIVECRAFT_RUNTIME="$(dirname "$_PRO_ROOT")/.runtimes/livecraft"
# The game runs on Java 21; Gradle/Loom need Java 25 (mod bytecode still targets 21).
export LIVECRAFT_JAVA="$LIVECRAFT_RUNTIME/jdk21/bin/java"
export JAVA_HOME="$LIVECRAFT_RUNTIME/jdk25"
export PATH="$JAVA_HOME/bin:$PATH"
export GRADLE_USER_HOME="$LIVECRAFT_RUNTIME/gradle-home"
export TMPDIR="$LIVECRAFT_RUNTIME/tmp"
mkdir -p "$TMPDIR" "$GRADLE_USER_HOME"

_PRO_JAVA_OPTS="-Djava.io.tmpdir=$TMPDIR -XX:-UsePerfData"
export JAVA_TOOL_OPTIONS="$_PRO_JAVA_OPTS"
unset _PRO_ROOT _PRO_JAVA_OPTS
