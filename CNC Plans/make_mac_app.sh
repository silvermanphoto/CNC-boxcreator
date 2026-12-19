#!/bin/zsh
# Builds "JLS CNC Box Creator.app", the double-click app for macOS.
#
#   ./make_mac_app.sh            installs it in /Applications
#   ./make_mac_app.sh <folder>   installs it in <folder>
#
# Needs Apple's command-line developer tools (xcrun clang).
#
# The app is a launcher: it starts cnc_generator.py from this folder with the project's own
# Python environment, so it always runs the current code and never needs rebuilding after a
# change. Rebuild it only if the project folder is moved or renamed, or the icon changes.
set -euo pipefail

HERE="${0:A:h}"                 # the "CNC Plans" folder
PROJECT="${HERE:h}"
DEST="${1:-/Applications}"
APP="$DEST/JLS CNC Box Creator.app"
PYTHON="$PROJECT/venv/bin/python3"
ICON="$HERE/JLS CNC Box Creator.icns"

[[ -x "$PYTHON" ]] || { echo "No Python environment at $PYTHON (see README: Running it)."; exit 1; }
[[ -f "$ICON" ]] || { echo "Icon not found: $ICON"; exit 1; }
[[ -d "$DEST" ]] || { echo "Folder not found: $DEST"; exit 1; }

rm -rf "$APP"
mkdir -p "$APP/Contents/MacOS" "$APP/Contents/Resources"
cp "$ICON" "$APP/Contents/Resources/AppIcon.icns"

cat > "$APP/Contents/Info.plist" <<PLIST
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
    <key>CFBundleName</key><string>JLS CNC Box Creator</string>
    <key>CFBundleDisplayName</key><string>JLS CNC Box Creator</string>
    <key>CFBundleIdentifier</key><string>com.joelsilverman.jls-cnc-box-creator</string>
    <key>CFBundleExecutable</key><string>launcher</string>
    <key>CFBundleIconFile</key><string>AppIcon</string>
    <key>CFBundlePackageType</key><string>APPL</string>
    <key>CFBundleInfoDictionaryVersion</key><string>6.0</string>
    <key>NSHighResolutionCapable</key><true/>
</dict>
</plist>
PLIST

# The launcher is a small compiled program. A shell script cannot do this job: macOS would
# treat the app as /bin/zsh, which may not read the Desktop folder and cannot ask to.
# The launcher checks the project is reachable, then runs Python inside itself (it loads
# Python's library and calls its main function). Starting the python3 program instead would
# hand the window to a second Dock icon named "Python". This way the window belongs to this
# app's own Dock icon, and macOS asks for folder access in this app's name. The window's
# title shows the version of the code it started.
PYTHON_LIB="$("$PYTHON" -c "import sys, sysconfig; print(sys.base_prefix + '/' + sysconfig.get_config_var('LDLIBRARY').split('/')[-1])")"
[[ -f "$PYTHON_LIB" ]] || { echo "Python's library was not found: $PYTHON_LIB"; exit 1; }
BUILD="$(mktemp -d)"
trap 'rm -rf "$BUILD"' EXIT
c_string() { printf '%s' "$1" | sed -e 's/\\/\\\\/g' -e 's/"/\\"/g'; }
cat > "$BUILD/launcher.c" <<LAUNCHER
#include <CoreFoundation/CoreFoundation.h>
#include <dlfcn.h>
#include <errno.h>
#include <fcntl.h>
#include <stdio.h>
#include <stdlib.h>
#include <unistd.h>

#define CODE_DIR "$(c_string "$HERE")"
#define PYTHON "$(c_string "$PYTHON")"
#define PYTHON_LIB "$(c_string "$PYTHON_LIB")"

typedef int (*python_main)(int, char **);

static void alert(const char *text) {
    CFStringRef message = CFStringCreateWithCString(NULL, text, kCFStringEncodingUTF8);
    CFUserNotificationDisplayAlert(0, kCFUserNotificationStopAlertLevel, NULL, NULL, NULL,
                                   CFSTR("JLS CNC Box Creator"), message, NULL, NULL, NULL, NULL);
}

int main(void) {
    char log_path[1024];
    int fd = open(CODE_DIR "/cnc_generator.py", O_RDONLY);   /* macOS asks for folder access here */
    if (fd < 0) {
        if (errno == EPERM || errno == EACCES)
            alert("macOS has not allowed this app to read its project folder:\n\n" CODE_DIR
                  "\n\nAllow it under System Settings, Privacy & Security, Files and Folders, then open the app again.");
        else
            alert("The project folder was not found:\n\n" CODE_DIR
                  "\n\nIf it was moved or renamed, run make_mac_app.sh in its CNC Plans folder to rebuild this app.");
        return 1;
    }
    close(fd);
    if (chdir(CODE_DIR) != 0) { alert("Could not open the project folder:\n\n" CODE_DIR); return 1; }

    const char *home = getenv("HOME");
    snprintf(log_path, sizeof log_path, "%s/Library/Logs/JLS CNC Box Creator.log", home ? home : "/tmp");
    fd = open(log_path, O_WRONLY | O_CREAT | O_TRUNC, 0644);
    if (fd >= 0) { dup2(fd, 1); dup2(fd, 2); close(fd); }

    /* Tells Python which environment it is, as the python3 program in venv/bin would. */
    setenv("__PYVENV_LAUNCHER__", PYTHON, 1);
    void *lib = access(PYTHON, X_OK) == 0 ? dlopen(PYTHON_LIB, RTLD_NOW | RTLD_GLOBAL) : NULL;
    python_main run = lib ? (python_main)dlsym(lib, "Py_BytesMain") : NULL;
    if (!run) {
        alert("The project's Python environment could not be started:\n\n" PYTHON
              "\n\nSee README, Running it, to create it again, then run make_mac_app.sh.");
        return 1;
    }
    char *args[] = { PYTHON, "cnc_generator.py", NULL };
    return run(2, args);
}
LAUNCHER
xcrun clang -O1 -arch arm64 -arch x86_64 -mmacosx-version-min=11.0 -framework CoreFoundation \
    -o "$APP/Contents/MacOS/launcher" "$BUILD/launcher.c"

# A local (ad-hoc) signature seals the bundle. macOS remembers the folder permission for
# this exact build, so it asks once more after each rebuild.
codesign --force --sign - "$APP"

touch "$APP"    # Finder and the Dock pick up the icon
echo "Built $APP"
