# Hermes Desktop Companion

A Linux desktop add-on for [Hermes Agent](https://hermesagent.com/). It adds a top-center voice overlay, local spoken replies with Pocket TTS, and keyboard-free app and Spotify controls on KDE. Hermes itself handles chat, web search, memory, and phone integrations.

![Voice Island preview](docs/voice-island-preview.png)

The outline and bars react to the loudness of the selected local Hermes playback stream. Listening and thinking use animated indicators. The overlay reads Hermes voice events from the local agent log.

## 1. Install Hermes and select a chat model

Follow the [Hermes quickstart](https://hermesagent.com/docs/getting-started/quickstart) to install Hermes. Then run these in your terminal.

```bash
hermes model
hermes
```

Select your own model provider and confirm that Hermes can answer a text message. The assistant still needs a chat model even when speech recognition and playback run locally.

## 2. Install the companion

The overlay targets **KDE Plasma on Wayland**. The scripts were developed on Fedora and rely on GTK 4, GTK4 Layer Shell, PipeWire with PulseAudio compatibility, Python GObject/Cairo, and a systemd user session. The Pocket TTS installer targets **x86-64 Linux**.

On Fedora, install the desktop dependencies.

```bash
sudo dnf install gtk4 gtk4-layer-shell python3-gobject python3-cairo pipewire-utils pulseaudio-utils curl ffmpeg-free
```

Clone the repo or use GitHub’s **Code → Download ZIP**, then open a terminal in the extracted folder.

```bash
git clone https://github.com/devonecro/hermes-desktop-companion.git
cd hermes-desktop-companion
./install.sh
```

Open **Hermes Voice Island** from the applications menu. To start it directly or use a different top margin, run:

```bash
~/.local/share/hermes-desktop-companion/bin/voice-island
HERMES_ISLAND_TOP_MARGIN=40 ~/.local/share/hermes-desktop-companion/bin/voice-island
```

Press Ctrl+C if you started it from a terminal and want to stop it. For startup on sign-in, use **System Settings → Autostart → Add Application** and add the `voice-island` executable installed above. Use the full path and omit `--demo` for the login entry. The overlay starts collapsed. Its spoken preview is available after Step 3.

## 3. Set up local speech

The optional Pocket TTS installer downloads and verifies the upstream CPU binary, English model, tokenizer, and George voice. Allow roughly 240 MB for downloads. It verifies a real WAV before switching Hermes to the new provider. The model is served on your PC at `127.0.0.1:8769`.

```bash
~/.local/share/hermes-desktop-companion/bin/install-pocket-tts
```

The installer registers a systemd user service so the voice is ready when you sign in. It also generates the audio for the Voice Island demo. Synthesis runs on your CPU without a speech API key after setup. [Pocket TTS upstream](https://github.com/kyutai-labs/pocket-tts)

Run `hermes config set voice.auto_tts true` to have Hermes enable speech when you turn on voice mode. Then run `hermes tools` and select **Speech-to-Text → Local Whisper**. The first transcription downloads the model. In a Hermes chat, run `/voice on`, then `/voice status`. If TTS is off, enter `/voice tts` once. Press Ctrl+B to record a test question. [Hermes voice guide](https://hermesagent.com/docs/user-guide/features/voice-mode)

If you want to switch back, set `tts.provider` to the value you used before the installer. For example:

```bash
hermes config set tts.provider piper
systemctl --user disable --now hermes-companion-pocket.service
```

## 4. Enable “Hey Jarvis”

If your Hermes build has the built-in wake-word preset you want, use the [Hermes wake-word guide](https://hermesagent.com/docs/user-guide/features/wake-word). You can also use a local openWakeWord model file.

```bash
mkdir -p "$HOME/.local/share/hermes-desktop-companion/data"
curl --fail --location \
  https://github.com/dscripka/openWakeWord/releases/download/v0.5.1/hey_jarvis_v0.1.tflite \
  -o "$HOME/.local/share/hermes-desktop-companion/data/hey-jarvis.tflite"
hermes config set wake_word.provider openwakeword
hermes config set wake_word.openwakeword.model "$HOME/.local/share/hermes-desktop-companion/data/hey-jarvis.tflite"
hermes config set wake_word.phrase 'hey jarvis'
```

Open Hermes in the terminal, run `/voice on` and `/wake on`, then say **“Hey Jarvis, give me a short status update.”** The voice island should go through listening, thinking and speaking when it can detect the corresponding events. Use `/wake off` to stop wake-word listening.

With Wake Word and Hermes running, the voice island follows local voice sessions. Open another **Hermes Voice Island** app-menu entry to replay the Pocket TTS preview. The first draft reacts to audio emphasis through volume peaks.

## 5. Add desktop and Spotify commands

Review [the example agent instructions](config/SOUL.example.md) and merge the parts you want into your profile’s `SOUL.md`. The default agent uses `~/.hermes/SOUL.md`. Named profiles use `~/.hermes/profiles/<name>/SOUL.md`. Start a fresh Hermes chat to load the changes.

Test the helpers in your regular terminal.

```bash
~/.local/share/hermes-desktop-companion/bin/open-app Dolphin
~/.local/share/hermes-desktop-companion/bin/spotify-control open
~/.local/share/hermes-desktop-companion/bin/spotify-control status
```

The launcher matches installed desktop entries and asks KDE to activate the target window. Spotify must already be installed. Its playback controls use Linux MPRIS. They cover the current playback session.

## 6. Optional browser and phone setup

- **Chromium.** Install a Chromium-family browser. In your Hermes chat, run `/browser connect` to launch or attach to a local browser if your build supports it. Use `/browser status` to verify the connection and sign into any sites in that window yourself. Browser automation is useful for pages that require sign-in, forms, or buttons. [Hermes browser documentation](https://hermesagent.com/docs/user-guide/features/browser)
- **WhatsApp from your phone.** In a regular terminal, run `hermes whatsapp`, choose self-chat, and scan the QR code under **Linked Devices → Link a Device**. Start the gateway with `hermes gateway install` and `hermes gateway start` if you have not installed its user service. Send a test from **Message yourself**. Hermes uses an unofficial bridge for personal WhatsApp pairing. [Hermes WhatsApp setup](https://hermesagent.com/docs/user-guide/messaging/whatsapp)
- **n8n workflows.** The [n8n example](examples/n8n/) shows a Docker-based test workflow and a Builder-to-Tester handoff. It is optional and works separately from the desktop overlay.

## Troubleshooting

| Symptom | Check |
|---|---|
| No island appears | Confirm that the desktop is on Wayland, that `gtk4-layer-shell` is installed, and that the compositor supports the layer-shell protocol. |
| Wake word works but no speech | Run `/voice status` and confirm TTS is on. For the local voice server, run `systemctl --user status hermes-companion-pocket.service`. |
| Pocket setup finds a port in use | Another local process is using port 8769. Use `ss -ltn 'sport = :8769'` to identify the listener. |
| The island speaks in the demo but bars stay flat in a real chat | The overlay monitors recognized local Hermes audio streams through PipeWire Pulse. External players or audio backends can expose a different stream identity. |
| The overlay never expands | Check whether `~/.hermes/logs/agent.log` is receiving local wake and recording events. Set `HERMES_HOME` when using a non-default log directory. |
| A window opens behind another app | Run `open-app` with the exact app menu name or desktop ID. The helper requires KWin’s WindowsRunner interface. |

The companion scripts are licensed under [MIT](LICENSE). Hermes, Pocket TTS, openWakeWord, and n8n are separate upstream projects with their own licenses. The installer obtains Pocket TTS files from their upstream sources.
