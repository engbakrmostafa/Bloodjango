import AppKit
import WebKit

let local = "http://127.0.0.1:8877"
let smoke = CommandLine.arguments.contains("--smoke")

func valid(_ text: String) -> Bool {
    if text == local { return true }
    let part = #"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?"#
    let pattern = "\\Ahttps://(?:" + part + "\\.)*" + part + "(?::[1-9][0-9]{0,4})?\\z"
    guard text.utf8.count <= 255, text.range(of: pattern, options: .regularExpression) != nil,
          let url = URL(string: text), url.host != nil else { return false }
    return (1...65535).contains(url.port ?? 443)
}
@MainActor final class Workspace: NSObject, NSApplicationDelegate, WKNavigationDelegate, WKUIDelegate {
    private var window: NSWindow!
    private var address = NSTextField()
    private var hint = NSTextField(labelWithString: "")
    private var site: URL?
    private var page: WKWebView?
    private var stage = 0

    private func button(_ name: String, _ action: Selector) -> NSButton {
        let b = NSButton(title: name, target: self, action: action)
        b.bezelStyle = .rounded
        b.controlSize = .large
        return b
    }
    private func mount(_ view: NSView, in parent: NSView, centered: Bool = false) {
        view.translatesAutoresizingMaskIntoConstraints = false
        parent.addSubview(view)
        if centered {
            NSLayoutConstraint.activate([view.centerXAnchor.constraint(equalTo: parent.centerXAnchor),
                                          view.centerYAnchor.constraint(equalTo: parent.centerYAnchor)])
        } else {
            NSLayoutConstraint.activate([view.topAnchor.constraint(equalTo: parent.topAnchor),
                view.bottomAnchor.constraint(equalTo: parent.bottomAnchor),
                view.leadingAnchor.constraint(equalTo: parent.leadingAnchor),
                view.trailingAnchor.constraint(equalTo: parent.trailingAnchor)])
        }
    }
    func applicationDidFinishLaunching(_ notification: Notification) {
        window = NSWindow(contentRect: NSRect(x: 0,y: 0,width: 1200,height: 780),
                          styleMask: [.titled,.closable,.miniaturizable,.resizable],
                          backing: .buffered, defer: false)
        window.minSize = NSSize(width: 790,height: 520)
        window.title = "Bloodjango Desktop"
        window.center()
        window.isReleasedWhenClosed = false
        let menu = NSMenu()
        let appMenu = NSMenu()
        appMenu.addItem(withTitle:"Quit Bloodjango",action:#selector(NSApplication.terminate(_:)),keyEquivalent:"q")
        let entry = NSMenuItem()
        menu.addItem(entry)
        entry.submenu = appMenu
        let edit = NSMenu(title:"Edit")
        let editItem = NSMenuItem()
        menu.addItem(editItem)
        editItem.submenu = edit
        for (title, action, key) in [("Cut","cut:","x"),("Copy","copy:","c"),("Paste","paste:","v"),("Select All","selectAll:","a")] {
            edit.addItem(withTitle:title,action:NSSelectorFromString(action),keyEquivalent:key)
        }
        NSApp.mainMenu = menu
        home()
        window.makeKeyAndOrderFront(nil)
        NSApp.activate(ignoringOtherApps:true)
        if smoke || CommandLine.arguments.contains("--local") { openLocal() }
    }
    func applicationShouldTerminateAfterLastWindowClosed(_ sender: NSApplication) -> Bool { true }
    @objc func home() {
        page?.stopLoading()
        page?.navigationDelegate = nil
        page = nil
        site = nil
        let container = NSView()
        window.contentView = container
        let title = NSTextField(labelWithString: "Bloodjango")
        title.font = .systemFont(ofSize: 32, weight: .bold)
        hint = NSTextField(labelWithString: "Enter a trusted HTTPS workspace or start your local inventory server.")
        address = NSTextField()
        address.placeholderString = "https://inventory.example.org"
        address.target = self
        address.action = #selector(connect)
        address.controlSize = .large
        address.widthAnchor.constraint(equalToConstant: 475).isActive = true
        let primary = button("Connect",#selector(connect))
        primary.keyEquivalent = "\r"
        let actions = NSStackView(views: [button("Local inventory",#selector(openLocal)),primary])
        let group = NSStackView(views:[title,hint,address,actions])
        group.orientation = .vertical
        group.spacing = 18
        mount(group,in:container,centered:true)
        window.makeFirstResponder(address)
    }
    @objc func openLocal() { address.stringValue = local; connect() }
    @objc func connect() {
        var input = address.stringValue.trimmingCharacters(in:.whitespacesAndNewlines).lowercased()
        if input.hasSuffix("/") { input.removeLast() }
        guard valid(input), let origin = URL(string:input) else {
            hint.stringValue = "Use an HTTPS address without a path."
            return
        }
        site = origin
        let options = WKWebViewConfiguration()
        options.websiteDataStore = .nonPersistent()
        options.preferences.javaScriptCanOpenWindowsAutomatically = false
        let web = WKWebView(frame:.zero,configuration:options)
        page = web
        web.navigationDelegate = self
        web.uiDelegate = self
        let domain = NSTextField(labelWithString:input)
        domain.lineBreakMode = .byTruncatingMiddle
        domain.setContentCompressionResistancePriority(.defaultLow,for:.horizontal)
        let bar = NSStackView(views:[domain,button("Inventory",#selector(inventory)),button("Studio",#selector(studio)),
                                     button("Reload",#selector(refresh)),button("Disconnect",#selector(home))])
        bar.edgeInsets = NSEdgeInsets(top:8,left:14,bottom:8,right:14)
        let stack = NSStackView(views:[bar,web])
        stack.spacing = 0
        stack.orientation = .vertical
        let container = NSView()
        window.contentView = container
        mount(stack,in:container)
        bar.widthAnchor.constraint(equalTo:stack.widthAnchor).isActive = true
        web.widthAnchor.constraint(equalTo:stack.widthAnchor).isActive = true
        inventory()
    }
    private func go(_ path: String) {
        guard let origin = site, let target = URL(string:path,relativeTo:origin) else { return }
        page?.load(URLRequest(url:target.absoluteURL,cachePolicy:.reloadIgnoringLocalCacheData))
    }
    @objc func inventory() { go("/") }
    @objc func studio() { go("/studio/") }
    @objc func refresh() { page?.reload() }
    private func allowed(_ url: URL?) -> Bool {
        guard let target = url, let origin = site else { return false }
        return target.scheme == origin.scheme && target.host == origin.host &&
            (target.port ?? 443) == (origin.port ?? 443) && target.user == nil && target.password == nil
    }
    func webView(_ webView: WKWebView, decidePolicyFor action: WKNavigationAction,
                 decisionHandler: @escaping (WKNavigationActionPolicy) -> Void) {
        decisionHandler(webView === page && action.targetFrame?.isMainFrame == true &&
                        !action.shouldPerformDownload && allowed(action.request.url) ? .allow : .cancel)
    }
    func webView(_ webView: WKWebView, decidePolicyFor response: WKNavigationResponse,
                 decisionHandler: @escaping (WKNavigationResponsePolicy) -> Void) {
        decisionHandler(response.canShowMIMEType && allowed(response.response.url) ? .allow : .cancel)
    }
    func webView(_ webView: WKWebView, didFailProvisionalNavigation navigation: WKNavigation!, withError error: Error) {
        if (error as NSError).code == NSURLErrorCancelled || webView !== page { return }
        if smoke { exit(3) }
        home()
        hint.stringValue = "Connection failed. Check the server address and certificate."
    }
    func webView(_ webView: WKWebView, didFinish navigation: WKNavigation!) {
        guard smoke, webView === page else { return }
        guard webView.url?.absoluteString == local + (stage == 0 ? "/" : "/studio/") else { exit(4) }
        if stage == 0 { stage += 1; studio() } else { exit(0) }
    }
    func webView(_ webView: WKWebView, runJavaScriptConfirmPanelWithMessage message: String,
                 initiatedByFrame frame: WKFrameInfo, completionHandler: @escaping (Bool) -> Void) {
        guard webView === page, frame.isMainFrame, allowed(webView.url) else { completionHandler(false); return }
        let alert = NSAlert()
        alert.messageText = site?.host ?? "Bloodjango"
        alert.informativeText = String(message.prefix(1200))
        alert.addButton(withTitle:"Cancel")
        alert.addButton(withTitle:"Confirm")
        completionHandler(alert.runModal() == .alertSecondButtonReturn)
    }
}

@main struct DesktopApp {
    @MainActor static func main() {
        if CommandLine.arguments.contains("--check") {
            let bad = ["file:///tmp/a", "http://example.org", "http://127.0.0.1:8878", "https://a.org/b",
                       "https://bad@good.org", "https://example.org:65536", "https://a.org?key=x"]
            exit(valid(local) && valid("https://test.example.org:8443") && !bad.contains(where: valid) ? 0 : 1)
        }
        let app = NSApplication.shared
        let delegate = Workspace()
        app.setActivationPolicy(.regular)
        app.delegate = delegate
        withExtendedLifetime(delegate) { app.run() }
    }
}
