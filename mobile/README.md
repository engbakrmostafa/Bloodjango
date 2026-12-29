# One design across platforms

Publish an inventory layout once in Studio. The web page, installable PWA and mobile clients use the same server, account permissions, validation and stock transactions. An HTTPS connection is required. There is no per-screen API to write. A transport still exists, and the phone never connects directly to the database.

| Target | Native surface | Shared surface |
| --- | --- | --- |
| Android 8+ | Java activity, workspace selection, read-only record cards | Android WebView for login, inventory editing and Studio |
| iOS 16+ | SwiftUI workspace and read-only record cards | WKWebView with a nonpersistent data store |
| HarmonyOS 5 project | ArkUI workspace and a native list of visible records | ArkWeb inventory and Studio. This is a source preview awaiting SDK and device verification. |
| PWA | Home-screen launch and offline reconnect page | Responsive English and Arabic UI. Only public static assets use the service-worker cache. |

## Try it

1. Start a private HTTPS staging workspace using the [operations guide](../docs/production.md). Use a trusted domain and valid certificate. Loopback on the phone points to the phone itself.
2. Enter the exact origin on the phone, for example https://inventory.example.org. Complete sign-in. A new account must enroll an authenticator before accessing any data. For a single-phone setup, complete the QR step first in a desktop browser.
3. In Studio, change the heading and column order, save a draft, then publish. Reopen the inventory or refresh the native list. Android and iOS read the published layout and first 50 records via GET /api/screen using the authenticated session. HarmonyOS reads up to 50 visible table rows from the current inventory screen. Return to the web screen to edit or see other pages.
4. To move the design to another deployment, export the saved design, review the JSON and import it into a workspace with the same base model. For missing Studio numeric columns, review the SQL, confirm one name and import again. Each column addition is permanent. An incompatible model is rejected. Check the draft before publishing. The format includes layout, media URLs and business rules. It excludes inventory, media binaries, accounts, sessions and provider credentials.

## Build notes

- Android requires JDK 17, Python 3, Android platform 36 and build tools 36.0.0. Set ANDROID_HOME and run `bash mobile/android/build.sh`. The resulting test APK uses a new disposable certificate on every build. Existing test installs signed with a different key require removal first, which clears local app state. No production signing key is bundled.
- For an iOS simulator on an Apple silicon Mac, extract Bloodjango-Simulator.zip, boot an iPhone simulator, run `xcrun simctl install booted Bloodjango.app` then `xcrun simctl launch booted org.bloodjango.mobile`. For device builds, run `xcodegen generate` inside mobile/ios, open the Xcode project and configure a unique bundle ID, signing team and app icons.
- For Huawei devices running HarmonyOS NEXT, open mobile/harmony in DevEco Studio with the compatible API 12 SDK, sync dependencies and configure signing before building the HAP. Verify WebView navigation, lifecycle and permissions on target devices. An APK is a separate Android artifact.
- These are hybrid development clients. Store distribution, offline database replication, background push, general camera support and fully native editing are outside this preview. Test screen-reader support, privacy on task switching, certificate behavior, keyboard handling and Arabic layout on real phones before shipping.
