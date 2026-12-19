#!/bin/zsh
# Builds "JLS CNC Box Creator.app", the double-click app for macOS.
#
#   ./make_mac_app.sh            installs it in /Applications
#   ./make_mac_app.sh <folder>   installs it in <folder>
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

# The launcher replaces itself with Python (exec), so the window belongs to this app's own
# Dock icon. The window's title shows the version of the code it started.
cat > "$APP/Contents/MacOS/launcher" <<LAUNCHER
#!/bin/zsh
CODE="$HERE"
PYTHON="$PYTHON"
LOG="\$HOME/Library/Logs/JLS CNC Box Creator.log"
alert() { osascript -e 'on run argv' -e 'display alert "JLS CNC Box Creator" message (item 1 of argv)' -e 'end run' "\$1" >/dev/null 2>&1; }

if [[ ! -d "\$CODE" || ! -x "\$PYTHON" ]]; then
    alert "The project folder was not found at \$CODE. If it was moved or renamed, run make_mac_app.sh in its CNC Plans folder to rebuild this app."
    exit 1
fi
if ! head -c 1 "\$CODE/cnc_generator.py" >/dev/null 2>&1; then
    alert "macOS has not allowed this app to read \$CODE. Allow it under System Settings, Privacy & Security, Files and Folders, then open the app again."
    exit 1
fi
cd "\$CODE"
exec "\$PYTHON" cnc_generator.py > "\$LOG" 2>&1
LAUNCHER
chmod +x "$APP/Contents/MacOS/launcher"

touch "$APP"    # Finder and the Dock pick up the icon
echo "Built $APP"
