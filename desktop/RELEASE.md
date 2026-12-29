# Bloodjango Desktop · 0.1.1

This update brings a new app icon, clearer first-run instructions and a safeguard against creating a private inventory database with an elevated Windows account. Existing workspaces keep their data and keys.

Use the same English or Arabic inventory, TOTP enrollment, admin permissions and AI-assisted Studio on Windows, Linux and macOS. Connect to a trusted HTTPS Bloodjango deployment or your own local example.

**For a first trial on Windows**, download Bloodjango-Inventory-Windows-x64.zip, extract all files and run StartDesktop.cmd with Python 3.12 or newer installed. Use your regular Windows account. Keep the terminal open and choose an admin password. This package includes the compiled planner. The smaller Windows client requires an existing server.

- Windows x64 desktop client for WebView2, without an Authenticode publisher signature.
- Linux amd64 Debian package tested on Ubuntu 24.04.
- macOS 13+ universal AppKit bundle for Apple silicon and Intel. Ad hoc signed for testing. Apple has not notarized it, so Gatekeeper may block launch.
- SHA256SUMS.txt contains checksums for the four downloads.

Linux and macOS packages use a running Bloodjango server. Inventory and Studio render through the OS web engine. Use your browser for design file transfer. Use synthetic data in this preview.

[Installation, tests and limitations](https://github.com/engbakrmostafa/Bloodjango/blob/desktop-v0.1.1/desktop/README.md) · [Framework 0.3.0 and mobile clients](https://github.com/engbakrmostafa/Bloodjango/releases/tag/v0.3.0)
