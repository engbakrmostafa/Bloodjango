# Bloodjango Desktop 0.1.1

Open a single Inventory and Studio workspace in a desktop window. Changes to published fields, media, layout and rules come from the server. Desktop controls use WinForms on Windows, GTK on Linux and AppKit on macOS. The screens themselves use WebView2, WebKitGTK and WKWebView respectively. All three clients work with the 0.3.0 backend, English and Arabic.

[Download packages and checksums](https://github.com/engbakrmostafa/Bloodjango/releases/tag/desktop-v0.1.1)

| Package | How to start |
| --- | --- |
| Bloodjango-Inventory-Windows-x64.zip | Extract the entire folder. With Python 3.12+ on PATH, run StartDesktop.cmd. The first run installs Python requirements into a private virtual environment. Keep the terminal open. |
| Bloodjango-Windows-x64.zip | Extract and run Bloodjango.exe alongside its DLLs. Requires .NET Framework 4.8 and Microsoft Edge WebView2 Runtime. The client can connect to an existing server. |
| Bloodjango-Linux-amd64.deb | Install on Ubuntu 24.04 x64 with `sudo apt install ./Bloodjango-Linux-amd64.deb`. Start Bloodjango from the application menu or run `bloodjango-desktop`. |
| Bloodjango-macOS-Universal.zip | Extract Bloodjango.app for macOS 13 or newer on Apple silicon or Intel. The test bundle is ad hoc signed. It has no Apple notarization and Gatekeeper may block it. A developer can build from source on a Mac with Xcode. |

## Windows setup and database access

Start the local example from Explorer under your usual Windows account. Keep the extracted project in a private, writable directory. Launching a fresh project as administrator can create a private .state directory that the normal desktop session cannot open. Bloodjango checks for this before first setup.

If an earlier installation reports a database access error, close the app and preserve the entire .state directory, including local.sqlite3 and master.key. Have the owner verify the directory and its contents, then restore Modify access for the intended local account only. Never delete the directory or replace the key to fix a permissions problem. The database and key belong together.

## Connect

1. For a shared deployment, open the client and enter an HTTPS origin you trust, such as `https://inventory.example.org`. Do not include a path, credentials or a query. Use a valid certificate. The public portfolio is a project page, not an inventory server.
2. For a server already running on the same computer, choose **Local inventory**. This connects to `http://127.0.0.1:8877`. Check that your own server is running before entering credentials.
3. At first launch of the local example, choose the admin password in the terminal. On the sign-in screen leave the code empty to enroll. Scan the QR with an authenticator, store your one-time recovery key separately and verify the six-digit code.
4. Use **Inventory** and **Studio** to switch views. Studio requires an administrator. Save a draft before switching pages. Select **Reload** to fetch changes after a separate worker or stdio session writes data. Sign out in the page to revoke your session, then disconnect or close the client.
5. The isolated browser profile is ephemeral. File downloads are disabled in the desktop window. Use a regular browser for design file imports and exports. Your server stores the inventory, not the desktop client. No offline replication or embedded database is provided by the standalone clients.

## Local server lifecycle

For a source checkout, first follow the [framework setup](../README.md) including the Python environment and compiled planner. Install the desktop client on the same machine. On Windows put the extracted Bloodjango-Windows-x64 directory beside manage.py. On Linux install the Debian package. On macOS put Bloodjango.app in /Applications. Run the following inside the Python environment.

```sh
python manage.py launch --desktop
```

This starts the local example with the embedded job worker, binds only to loopback, launches the installed client and releases the server port on exit. It refuses an occupied port. If you already have a running server, open the client independently. The server needs a compatible Blood toolchain when rebuilding. For other machines, use the client with a private HTTPS [deployment](../docs/production.md). Linux and Mac packages contain only the client.

## Build and verify

Use the repository root. The Windows build verifies a pinned NuGet archive and requires the .NET Framework C# compiler. The macOS build requires Xcode command-line tools. The Linux build needs a C compiler, pkg-config, dpkg and WebKitGTK 4.1 development files.

```powershell
.\desktop\windows\build.ps1
python desktop/tests/smoke.py dist/Bloodjango-Windows-x64/Bloodjango.exe
```

```sh
# Linux
bash desktop/linux/build.sh
xvfb-run -a python3 desktop/tests/smoke.py dist/bloodjango-desktop
# macOS
bash desktop/macos/build.sh
python3 desktop/tests/smoke.py dist/Bloodjango.app/Contents/MacOS/Bloodjango
```

Run tests in a desktop session. The smoke test starts a temporary fixture on port 8877, checks origin validation and verifies both navigations. With the framework built, run `python desktop/tests/live.py PATH_TO_CLIENT` to start a temporary six-item database and verify the real signed-out pages and shutdown. Neither test uses your credentials. A successful launch test does not cover every operation, display scaling, device policy or operating system version. These are developer previews. Windows packages lack an Authenticode publisher signature.

## License

The client source uses the project's MIT license. WebView2 is a separate Microsoft dependency and its redistribution terms are included with the Windows binary. GTK, WebKitGTK and Apple system frameworks remain under their respective licenses.
