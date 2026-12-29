import SwiftUI
import WebKit

@main struct Bloodjango: App {
    var body: some Scene { WindowGroup { Workspace() } }
}

struct Workspace: View {
    @State private var domain = ""
    @State private var address: URL?
    @StateObject private var catalog = Catalog()
    @State private var problem = false
    @Environment(\.scenePhase) private var phase
    var body: some View {
        ZStack {
            if let url = address {
                VStack(spacing: 0) {
                    HStack {
                        Text(url.host ?? "").font(.caption).lineLimit(1)
                        Spacer()
                        Button(catalog.show ? "Workspace" : "Records") { catalog.toggle() }
                        Button("Disconnect") { catalog.reset(); address = nil }
                    }.padding()
                    if catalog.error { Text("Sign in to view records, then retry.").font(.caption) }
                    TrustedScreen(origin: url, catalog: catalog)
                        .frame(maxHeight: catalog.show ? 0 : .infinity)
                        .accessibilityHidden(catalog.show)
                    if catalog.show {
                        List {
                            Section(header: Text(catalog.title)) {
                                ForEach(catalog.cards.indices, id: \.self) { i in Text(catalog.cards[i]) }
                            }
                        }
                    }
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
        }.onChange(of: phase) { state in if state != .active { catalog.reset() } }
    }
}

struct TrustedScreen: UIViewRepresentable {
    let origin: URL
    let catalog: Catalog
    func makeCoordinator() -> Coordinator { Coordinator(origin) }
    func makeUIView(context: Context) -> WKWebView {
        let cfg = WKWebViewConfiguration()
        cfg.websiteDataStore = .nonPersistent()
        cfg.preferences.javaScriptCanOpenWindowsAutomatically = false
        let view = WKWebView(frame: .zero, configuration: cfg)
        view.navigationDelegate = context.coordinator
        catalog.view = view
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

// Run only the fixed same-origin read, using the ephemeral web session.
@MainActor final class Catalog: ObservableObject {
    weak var view: WKWebView?
    @Published var show = false
    @Published var error = false
    @Published var title = ""
    @Published var cards: [String] = []
    private var generation = UUID()

    func reset() {
        generation = UUID()
        cards.removeAll()
        title = ""
        show = false
        error = false
    }

    func toggle() {
        let closing = show
        reset()
        guard !closing, let screen = view else { return }
        let request = generation
        Task {
            do {
                let data = try await screen.callAsyncJavaScript("""
                    const r = await fetch("/api/screen", {cache:"no-store",redirect:"error"});
                    if(!r.ok) return null;
                    const data = await r.text();
                    return data.length < 2000000 ? JSON.parse(data) : null;
                    """, arguments: [:], in: nil, contentWorld: .defaultClient)
                guard generation == request else { return }
                guard let json = data as? [String:Any], json["format"] as? String == "bloodjango.screen/1",
                      let schema = json["screen"] as? [String:Any],
                      let fields = schema["fields"] as? [[String:Any]],
                      let layout = schema["layout"] as? [String:Any],
                      let columns = layout["columns"] as? [String],
                      let items = json["items"] as? [String:Any],
                      let rows = items["rows"] as? [[String:Any]] else { error = true; return }
                let money = Set(fields.filter { $0["kind"] as? String == "money" }.compactMap { $0["name"] as? String })
                let labels = layout["labels"] as? [String:[String]] ?? [:]
                let arabic = Locale.preferredLanguages.first?.hasPrefix("ar") == true
                title = layout[arabic ? "title_ar" : "title"] as? String ?? "Records"
                cards = rows.prefix(50).map { row in
                    columns.map { field in
                        let label = labels[field].flatMap { arabic ? $0.last : $0.first } ?? ""
                        var value = String(describing: row[field] ?? "")
                        if money.contains(field), let amount = Decimal(string: value) {
                            value = NSDecimalNumber(decimal: amount / 100).stringValue
                        }
                        return (label.isEmpty ? field : label) + "  " + value
                    }.joined(separator: "\n")
                }
                show = true
            } catch {
                if generation == request { self.error = true }
            }
        }
    }
}
