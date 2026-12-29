import { webview } from '@kit.ArkWeb'
@Entry
@Component
struct Index {
  @State input: string = ''
  @State origin: string = ''
  @State invalid: boolean = false
  private browser: webview.WebviewController = new webview.WebviewController()
  @State cards: string[] = []
  @State message: string = ''
  private requestId: number = 0
  private reset(): void {
    this.requestId++
    this.cards = []
    this.message = ''
  }
  onPageHide(): void { this.reset() }
  private async readPage(): Promise<void> {
    if (this.cards.length > 0) { this.reset(); return }
    this.reset()
    const request: number = this.requestId
    try {
      const page: string = await this.browser.runJavaScript(
        "JSON.stringify(Array.from(document.querySelectorAll('#body tr')).slice(0,50).map(row => Array.from(row.querySelectorAll('td[data-label]')).map(c => c.dataset.label+'  '+c.textContent).join('\\n')))"
      )
      if (request !== this.requestId) { return }
      if (page.length > 2000000) { this.message = 'Page too large'; return }
      let data: string = page
      if (page.startsWith('"')) { data = JSON.parse(page) as string }
      const records: string[] = JSON.parse(data) as string[]
      if (!Array.isArray(records) || records.length === 0 || records.length > 50) {
        this.message = 'Open a signed-in inventory page with records first.'
        return
      }
      this.cards = records
    } catch {
      if (request === this.requestId) { this.message = 'Open your inventory and retry.' }
    }
  }
  build() {
    Column({space:12}) {
      if (this.origin.length === 0) {
        Text('Bloodjango').fontSize(30).fontWeight(FontWeight.Bold)
        Text('Connect to a trusted HTTPS workspace.')
        TextInput({placeholder:'https://inventory.example.org', text:this.input})
          .onChange((v:string) => { this.input = v })
        Button('Connect').onClick(() => {
          this.invalid = !/^https:\/\/[a-z0-9][a-z0-9.-]+(:[0-9]{2,5})?$/.test(this.input)
          if (!this.invalid) { this.origin = this.input }
        })
        if (this.invalid) { Text('Use HTTPS without a path') }
      } else {
        Text(this.origin).fontSize(13)
        Row({space:8}) {
          Button(this.cards.length > 0 ? 'Workspace' : 'Native list')
            .onClick(() => { this.readPage() })
        }
        if (this.message.length > 0) { Text(this.message) }
        if (this.cards.length > 0) {
          List({space:12}) {
            ForEach(this.cards, (card: string) => {
              ListItem() { Text(card).fontSize(17).padding(16).width('100%') }
            }, (_card: string, index: number) => index.toString())
          }.layoutWeight(1).width('100%')
        }
        Web({src:this.origin+'/',controller:this.browser})
          .javaScriptAccess(true).domStorageAccess(true).fileAccess(false)
          .mixedMode(MixedMode.None)
          .onLoadIntercept((event) => {
            if (!event) { return true }
            return !event.data.getRequestUrl().startsWith(this.origin+'/')
          }).onPageBegin(() => { this.reset() })
          .visibility(this.cards.length > 0 ? Visibility.None : Visibility.Visible)
          .layoutWeight(1).width('100%')
      }
    }.padding(16).height('100%').width('100%').justifyContent(FlexAlign.Center)
  }
}
