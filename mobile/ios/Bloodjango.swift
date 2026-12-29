import SwiftUI
import WebKit

@main struct Bloodjango: App {
    var body: some Scene { WindowGroup { Workspace() } }
}

struct Workspace: View {
    @State private var domain = ""
    @State private var address: URL?
    @State private var problem = false
    @Environment(\.scenePhase) private var phase
    var body: some View {
        ZStack {
            if let url = address {
                VStack(spacing: 0) {
                    HStack {
                        Text(url.host ?? "").font(.caption).lineLimit(1)
                        Spacer()
                        Button("Disconnect") { address = nil }
                    }.padding()
                    TrustedScreen(origin: url)
                }
            } else {
                VStack(spacing: 18) {
                    Text("Bloodjango").font(.largeTitle.bold())
                    Text("Connect to your trusted HTTPS workspace.")
                    TextField("https://inventory.example.org", text: $domain)
                        .keyboardType(.URL).textInputAutocapitalization(.never)
                        .autocorrectionDisabled().textFieldStyle(.roundedBorder)
                    Button("Connect") {
                        guard domain.range(of: "^https://[a-z0-9][a-z0-9.-]+(:[0-9]{2,5})?/?$", options: .regularExpression) != nil,
                              let url = URL(string: domain), url.host != nil else { problem = true; return }
                        problem = false; address = url
                    }.buttonStyle(.borderedProminent)
                    if problem { Text("Enter an HTTPS origin without a path.").foregroundColor(.red) }
                }.padding()
            }
            if phase != .active { Color.black.ignoresSafeArea() }
        }
    }
}

struct TrustedScreen: UIViewRepresentable {
    let origin: URL
    func makeCoordinator() -> Coordinator { Coordinator(origin) }
    func makeUIView(context: Context) -> WKWebView {
        let cfg = WKWebViewConfiguration()
        cfg.websiteDataStore = .nonPersistent()
        cfg.preferences.javaScriptCanOpenWindowsAutomatically = false
        let view = WKWebView(frame: .zero, configuration: cfg)
        view.navigationDelegate = context.coordinator
        view.load(URLRequest(url: origin))
        return view
    }
    func updateUIView(_ uiView: WKWebView, context: Context) {}
    final class Coordinator: NSObject, WKNavigationDelegate {
        let origin: URL
        init(_ origin: URL) { self.origin = origin }
        func webView(_ webView: WKWebView, decidePolicyFor action: WKNavigationAction,
                     decisionHandler: @escaping (WKNavigationActionPolicy) -> Void) {
            guard let dest = action.request.url, dest.scheme == "https", dest.host == origin.host,
                  (dest.port ?? 443) == (origin.port ?? 443), dest.user == nil, dest.password == nil
            else { decisionHandler(.cancel); return }
            decisionHandler(.allow)
        }
    }
}
