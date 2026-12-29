import { webview } from '@kit.ArkWeb'
@Entry
@Component
struct Index {
  @State input: string = ''
  @State origin: string = ''
  @State invalid: boolean = false
  private browser: webview.WebviewController = new webview.WebviewController()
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
        Web({src:this.origin+'/',controller:this.browser})
          .javaScriptAccess(true).domStorageAccess(true).fileAccess(false)
          .mixedMode(MixedMode.None)
          .onLoadIntercept((event) => {
            if (!event) { return true }
            return !event.data.getRequestUrl().startsWith(this.origin+'/')
          }).layoutWeight(1).width('100%')
      }
    }.padding(16).height('100%').width('100%').justifyContent(FlexAlign.Center)
  }
}
