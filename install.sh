#!/usr/bin/env bash
set -euo pipefail
source_dir=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)
install_dir="$HOME/.local/share/hermes-desktop-companion"
install -d "$install_dir/"{bin,src,config,data} "$HOME/.local/share/applications"
for source_file in "$source_dir"/bin/*; do install -m755 "$source_file" "$install_dir/bin/"; done
install -m644 "$source_dir/src/voice-island.py" "$install_dir/src/"
install -m644 "$source_dir/config/hermes-companion-pocket.service" "$install_dir/config/"
cat > "$HOME/.local/share/applications/local.hermes.VoiceIsland.desktop" <<DESKTOP
[Desktop Entry]
Type=Application
Name=Hermes Voice Island
Comment=Show the voice overlay and play its demo
Exec="$install_dir/bin/voice-island" --demo
Icon=audio-input-microphone
Terminal=false
Categories=Utility;
DESKTOP
printf 'Installed companion tools in %s\n' "$install_dir"
printf 'For optional Pocket TTS setup, run %s/bin/install-pocket-tts\n' "$install_dir"
