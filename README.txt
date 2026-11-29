# TikTok Gift Tally

**A lightweight, self-hosted TikTok LIVE gift tracker and customizable OBS overlay.**

Gift Tally tracks incoming TikTok LIVE gifts, calculates estimated creator earnings, and displays a real-time leaderboard of top gifters directly on your livestream.

Built for streamers who want control over their overlays without requiring a separate Gift Tally account, hosted dashboard, or subscription.

---

## Features

- **Live gift tracking** — Automatically processes incoming TikTok LIVE gifts.
- **Estimated earnings** — Converts received gifts into an estimated USD total using a configurable conversion rate.
- **Top gifters leaderboard** — Displays up to 10 top contributors.
- **OBS integration** — Add the overlay as a standard browser source.
- **Real-time updates** — WebSocket-powered updates without manually refreshing the overlay.
- **Customizable appearance** — Themes, colors, fonts, text, scaling, custom CSS, and editable HTML.
- **Live preview** — Preview your overlay directly from the configuration dashboard.
- **Demo mode** — Test your overlay using simulated gifts before going live.
- **Automatic reconnection** — Intelligent retry delays and connection recovery.
- **Persistent data** — Gift totals, settings, and customization are saved locally.
- **Manual corrections** — Adjust totals and individual gifter contributions.
- **Gift streak handling** — Prevents intermediate gift streak events from being counted repeatedly.
- **Portable Windows support** — Build a standalone distribution with Python and its dependencies included.

---

## Getting Started

### Option 1 — Portable Windows Build

Gift Tally supports portable Windows distributions that do not require a separate Python installation.

Check the [Releases page](https://github.com/JosephJSON/Tiktok-Gift-Tally/releases) for available builds.

If a portable build is available:

1. Download the Windows ZIP.
2. Extract it to a folder of your choice.
3. Double-click `Start Gift Tally.bat`.
4. Your browser will automatically open the setup dashboard.
5. Enter the TikTok username you want to track.
6. Save your settings and test the connection.

Keep the application window running while using the overlay.

### Option 2 — Run From Source

Python 3.12 is recommended, as it is the version used by the portable build.

Clone the repository:

```bash
git clone https://github.com/JosephJSON/Tiktok-Gift-Tally.git
cd Tiktok-Gift-Tally
```

Install the dependencies:

```bash
python -m pip install -r requirements.txt
```

Start the application:

```bash
python tally.py
```

The setup dashboard will automatically open in your default browser.

| Service | Default address |
|---|---|
| Configuration dashboard | http://localhost:8765/setup |
| Stream overlay | http://localhost:8765/ |

If the default port is occupied, Gift Tally will attempt to use another available port nearby.

---

## OBS Studio Integration

1. Launch Gift Tally.
2. Open the setup dashboard.
3. Copy the provided overlay URL.
4. Open OBS Studio.
5. Under Sources, click **+**.
6. Select **Browser**.
7. Paste the overlay URL.
8. Set the width to `900` and height to `620`.
9. Click OK.

The overlay supports transparent backgrounds and can be repositioned and resized within your OBS scene.

Other streaming applications that support browser sources may also be compatible.

---

## Customization

Gift Tally includes four built-in visual themes.

| Theme | Description |
|---|---|
| Classic | Traditional transparent streaming overlay |
| Neon | Glowing accents with a modern aesthetic |
| Minimal | Compact and unobtrusive presentation |
| Holiday | Festive styling with a decorative border |

The Appearance tab allows you to customize:

- Accent and text colors
- Font family
- Overlay scale
- Titles and subtitles
- Leaderboard size
- Footer messages
- Background visibility
- Custom CSS
- Custom overlay HTML

Advanced users can create an editable copy of the overlay HTML for complete control over its layout and presentation.

Customizations are stored separately from the application files, allowing you to update the software without overwriting your personal designs.

---

## Demo Mode

Want to configure or test your overlay without connecting to a livestream?

Run:

```bash
python tally.py --demo
```

For portable Windows builds:

```bat
"Start Gift Tally.bat" --demo
```

Demo mode generates simulated gifts and gift streaks so you can test the overlay, animations, leaderboard, and estimated earnings display.

Demo totals are stored separately from real gift totals. Appearance and configuration settings are shared between modes.

---

## Command-Line Options

| Argument | Description |
|---|---|
| `--demo` | Generate simulated gift events using a separate tally |
| `--no-browser` | Start without automatically opening the dashboard |

Example:

```bash
python tally.py --demo --no-browser
```

---

## Architecture

Gift Tally uses a locally hosted Python backend with a lightweight web-based frontend.

```text
TikTok LIVE
     |
     v
TikTokLive Client
     |
     v
Gift Tally Backend
     |
     +---- Gift Processing
     +---- Earnings Estimation
     +---- Local Data Storage
     +---- Connection Management
     |
     v
Local HTTP / WebSocket Server
     |
     +---- Configuration Dashboard
     +---- Live Overlay Preview
     +---- OBS Browser Source
```

### Technology Stack

- Python
- aiohttp
- TikTokLive
- WebSockets
- HTML5
- CSS3
- Vanilla JavaScript
- JSON-based local storage

No database server or additional hosted Gift Tally infrastructure is required.

---

## Project Structure

```text
Tiktok-Gift-Tally/
|
|-- tally.py             Application backend
|-- setup.html           Configuration dashboard
|-- overlay.html         Streaming overlay
|-- overlay.css          Default overlay styling
|-- build_portable.py    Portable distribution builder
|-- requirements.txt     Python dependencies
|-- start.bat            Windows launcher
|-- README.txt           Quick-start instructions
|-- README.md            Project documentation
|-- LICENSE              Software license
|-- .gitignore           Git exclusions
|
+-- data/                Generated local user data
    |-- config.json
    |-- tally.json
    |-- tally.demo.json
    |-- custom.css
    |-- overlay.html
    +-- tally.log
```

The `data/` directory and its contents are generated locally as needed and are not intended to be committed to version control.

---

## Building a Portable Distribution

A portable Windows build can be generated on Windows, Linux, or macOS using the included build script.

```bash
python build_portable.py
```

The build script:

- Downloads the official embeddable Python distribution.
- Bundles the required Windows-compatible dependencies.
- Packages the application and launcher.
- Generates a distributable ZIP archive.
- Generates a SHA-256 integrity checksum.

Output:

```text
dist/
|-- GiftTally-v2.0.0-win64.zip
+-- GiftTally-v2.0.0-win64.zip.sha256
```

An internet connection is required to download Python and dependencies during the build process.

---

## Privacy and Security

Gift Tally is designed to operate locally.

- No separate Gift Tally account required.
- No built-in analytics or telemetry.
- Local configuration and gift history.
- Localhost-only web server.
- Masked credentials in configuration API responses.
- Origin and host validation for incoming web requests.

Internet access is required for live gift tracking through TikTokLive and its associated connection and signing services.

Optional TikTok session credentials and signing API keys are stored locally in the configuration file. Treat these credentials as sensitive information and never share your configuration file publicly.

---

## Troubleshooting

**The streamer is offline**

Gift Tally automatically retries the connection until the account becomes live.

**The connection is blocked**

The application uses increasing retry delays to reduce repeated connection attempts. TikTok access restrictions or signing-service limitations may temporarily affect connectivity.

**The overlay is not updating**

Ensure Gift Tally is still running and the OBS browser source is using the correct URL.

**The gift total is incorrect**

Use the Numbers tab to manually correct the estimated total or individual gifter contributions.

**The application encounters an unexpected error**

Check the generated `data/tally.log` file for diagnostic information. Review and redact sensitive information before sharing logs.

---

## Updating Gift Tally

Replace the existing application files with the updated version while preserving the `data/` directory.

Your saved configuration, gift totals, custom CSS, and custom overlay HTML will remain available.

Backing up the data directory before updating is recommended.

---

## Disclaimer

Gift Tally is an independent project and is not affiliated with, endorsed by, or officially supported by TikTok or OBS Studio.

Estimated earnings are calculated using a configurable coin conversion rate and may differ from actual creator payouts.

Gift Tally relies on an unofficial TikTok LIVE library. Changes to TikTok's services, access restrictions, or third-party dependencies may affect functionality.

Users are responsible for complying with applicable platform terms and policies.

---

## Contributing

Contributions, bug reports, feature suggestions, and improvements are welcome.

- [Report an issue](https://github.com/JosephJSON/Tiktok-Gift-Tally/issues)
- Submit a pull request
- Fork the repository
- Share your custom overlay designs

## License

See the [LICENSE](LICENSE) file for licensing information.

---

**Developed by [JosephJSON](https://github.com/JosephJSON)**
