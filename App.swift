import SwiftUI
import AppKit

let appName = "youtube premium downloader"
let accent = Color(red: 0.88, green: 0.12, blue: 0.245)
let muted = Color.secondary
let home = FileManager.default.homeDirectoryForCurrentUser
let python = "/opt/homebrew/bin/python3.14"

struct ResultRow: Identifiable {
    var id = UUID()
    var title = "", message = "", path = "", video = "", audio = ""
    var ok = false
}
final class Termination: NSObject, NSApplicationDelegate {
    static var task: Process?
    func applicationShouldTerminateAfterLastWindowClosed(_ sender: NSApplication) -> Bool { true }
    func applicationWillTerminate(_ notification: Notification) {
        if let p = Self.task, p.isRunning { p.terminate(); p.waitUntilExit() }
    }
}
final class Model: ObservableObject {
    @Published var url = ""
    @Published var playlist = false
    @Published var preference = "自動"
    @Published var folder = UserDefaults.standard.string(forKey:"output") ?? home.appendingPathComponent("Downloads").path
    @Published var settings = ""
    @Published var busy = false
    @Published var cancelled = false
    @Published var complete = false
    @Published var message = "動画の URL を入力してください"
    @Published var title = ""
    @Published var standard = ""
    @Published var premium = ""
    @Published var sound = ""
    @Published var variants = ""
    @Published var index = 0
    @Published var total = 0
    @Published var success = 0
    @Published var progress: Double = 0
    @Published var rows = [ResultRow]()
    var downloading = false
    var video = "", audio = "", path = ""
    var runID = UUID()

    func reset() {
        guard !busy else { return }
        rows=[]; complete=false; index=0; total=0; success=0; progress=0
        title=""; standard=""; premium=""; sound=""; variants=""
        video=""; audio=""; path=""; message=url.isEmpty ? "動画の URL を入力してください" : "形式を確認してから保存できます"
    }
    func choose(_ dir: Bool) {
        let panel=NSOpenPanel()
        panel.canChooseDirectories=dir; panel.canChooseFiles = !dir
        panel.canCreateDirectories=dir
        panel.prompt=dir ? "選択" : "設定を使用"
        panel.message=dir ? "保存先を選択" : "自分の yt-dlp 設定ファイルを選択してください。ログイン設定のみを使います。"
        panel.showsHiddenFiles = !dir
        guard panel.runModal() == .OK, let value=panel.url?.path else {return}
        if dir {folder=value; UserDefaults.standard.set(value,forKey:"output")}
        else {settings=value; reset()}
    }
    func cancel() {
        cancelled=true; message="停止中…"
        if let p=Termination.task,p.isRunning {p.terminate()}
    }
    func receive(_ d:[String:Any]) {
        if let n=d["index"] as? Int {index=n; path=""}
        if let n=d["total"] as? Int {total=n}
        if let f=d["progress"] as? Double {progress=f}
        title=d["title"] as? String ?? title
        standard=d["normal"] as? String ?? standard
        premium=d["premium"] as? String ?? premium
        sound=d["audio"] as? String ?? sound
        variants=d["variants"] as? String ?? variants
        message=d["message"] as? String ?? message
        video=d["vhash"] as? String ?? video
        audio=d["ahash"] as? String ?? audio
        path=d["path"] as? String ?? path
        if let ok=d["passed"] as? Bool {
            if ok {success += 1}
            rows.append(ResultRow(title:title,message:message,path:path,video:video,audio:audio,ok:ok))
        }
        if let err=d["error"] as? String {message=err;complete=true}
        if d["done"] != nil {
            complete=true
            if total>1 {message="全 \(total) 件中 \(success) 件を" + (downloading ? "保存しました" : "検出しました")}
        }
    }
    func run(_ download: Bool) {
        guard !busy, !url.isEmpty else {return}
        reset()
        guard FileManager.default.isExecutableFile(atPath:python),
              let script=Bundle.main.path(forResource:"engine",ofType:"py") else {
            message="Python 3.14 または処理ファイルが見つかりません"; complete=true; return
        }
        downloading=download; busy=true; cancelled=false; message="YouTube に接続中…"
        let payload:[String:Any]=["url":url,"playlist":playlist,"folder":folder,"preference":preference,"settings":settings,"download":download]
        let task=Process(), input=Pipe(), output=Pipe()
        task.executableURL=URL(fileURLWithPath:python)
        task.arguments=["-IB",script]
        task.environment=["PATH":"/opt/homebrew/bin:/usr/bin:/bin:/usr/sbin:/sbin","HOME":home.path,"LANG":"en_US.UTF-8","TMPDIR":NSTemporaryDirectory()]
        task.currentDirectoryURL=home
        task.standardInput=input; task.standardOutput=output; task.standardError=FileHandle.nullDevice
        let token=UUID(); runID=token
        do {
            var data=try JSONSerialization.data(withJSONObject:payload); data.append(10)
            try task.run(); Termination.task=task
            input.fileHandleForWriting.write(data); input.fileHandleForWriting.closeFile()
        } catch {busy=false;complete=true;message="起動失敗  "+error.localizedDescription;return}
        DispatchQueue.global(qos:.userInitiated).async {
            var buffer=Data()
            while true {
                let bytes=output.fileHandleForReading.availableData
                if bytes.isEmpty {break}
                buffer.append(bytes)
                while let e=buffer.firstIndex(of:10) {
                    let line=Data(buffer[..<e]); buffer.removeSubrange(...e)
                    DispatchQueue.main.async {
                        if token==self.runID,let data=try? JSONSerialization.jsonObject(with:line) as? [String:Any] { self.receive(data) }
                    }
                }
            }
            task.waitUntilExit()
            DispatchQueue.main.async {
                guard token==self.runID else {return}
                Termination.task=nil; self.busy=false
                if self.cancelled {self.message="停止しました。保存済みのファイルは残ります。"}
                else if !self.complete {self.message="処理が中断されました（終了コード \(task.terminationStatus)）";self.complete=true}
            }
        }
    }
}
struct Mark: View {
    var body: some View {
        ZStack {
            RoundedRectangle(cornerRadius:13).fill(LinearGradient(colors:[.pink,accent,Color(red:0.73,green:0.02,blue:0.14)],startPoint:.topLeading,endPoint:.bottomTrailing))
            Image(systemName:"arrow.down.to.line.compact").font(.system(size:26,weight:.bold)).foregroundStyle(.white)
        }.frame(width:48,height:48)
    }
}
struct Summary: View {
    var label:String, value:String, symbol:String
    var highlight=false
    var body:some View {
        VStack(alignment:.leading,spacing:9) {
            Label(label,systemImage:symbol).font(.system(size:12,weight:.semibold)).foregroundStyle(highlight ? accent : muted)
            Text(value.isEmpty ? "—" : value).font(.system(size:13,weight:.medium,design:.rounded)).monospacedDigit().lineLimit(1).minimumScaleFactor(0.7)
        }.frame(maxWidth:.infinity,alignment:.leading)
    }
}
struct Results: View {
    @ObservedObject var m: Model
    @Environment(\.dismiss) var dismiss
    var body:some View {
        VStack {
            HStack { Text("処理結果").font(.title2.bold()); Spacer(); Button("閉じる"){dismiss()}.keyboardShortcut(.cancelAction) }.padding(16)
            List(m.rows) { row in
                HStack(alignment:.top) {
                    Image(systemName:row.ok ? "checkmark.circle.fill" : "minus.circle").foregroundStyle(row.ok ? Color.green : muted)
                    VStack(alignment:.leading,spacing:6) {
                        Text(row.title).fontWeight(.semibold)
                        Text(row.message).foregroundStyle(.secondary)
                        if !row.path.isEmpty {
                            Text("SHA-256  映像・音声ともに結合前後で一致").font(.caption)
                            Text("V  "+row.video+"\nA  "+row.audio).font(.system(size:11,design:.monospaced)).textSelection(.enabled)
                        }
                    }
                    Spacer()
                    if !row.path.isEmpty { Button("表示"){NSWorkspace.shared.activateFileViewerSelecting([URL(fileURLWithPath:row.path)])} }
                }.padding(.vertical,8)
            }
        }.frame(width:680,height:420)
    }
}
struct Main: View {
    @StateObject var m=Model()
    @State var history=false
    @State var detail=false
    @FocusState var focus:Bool
    var body:some View {
        VStack(alignment:.leading,spacing:20) {
            HStack(spacing:14) {
                Mark()
                VStack(alignment:.leading,spacing:4) {
                    Text(appName).font(.system(size:23,weight:.bold,design:.rounded))
                    Text("1080p Premium  /  MKV  /  再エンコードなし").font(.subheadline).foregroundStyle(.secondary)
                }
                Spacer()
                Button {detail.toggle()} label:{Image(systemName:"gearshape").font(.title3)}.buttonStyle(.plain).help("ログイン設定・動作条件")
                    .popover(isPresented:$detail){settings}
            }
            VStack(alignment:.leading,spacing:12) {
                HStack {
                    Picker("",selection:$m.playlist) {Text("動画").tag(false);Text("再生リスト").tag(true)}.labelsHidden().pickerStyle(.segmented).frame(width:178)
                    Spacer()
                    Picker("優先形式",selection:$m.preference) {
                        ForEach(["自動","VP9","AV1"],id:\.self){Text($0)}
                    }.frame(width:152).help("自動は推定ビットレート順です。指定形式がない場合は別の Premium 形式を使います。")
                }
                HStack(spacing:10) {
                    Image(systemName:"link").foregroundStyle(.secondary)
                    TextField(m.playlist ? "YouTube の再生リスト URL" : "YouTube の動画 URL",text:$m.url)
                        .focused($focus).textFieldStyle(.plain).font(.body).onSubmit{m.run(false)}
                    if !m.url.isEmpty {Button{m.url=""}label:{Image(systemName:"xmark.circle.fill")}.buttonStyle(.plain).foregroundStyle(.secondary)}
                    Button("貼り付け"){if let s=NSPasteboard.general.string(forType:.string){m.url=s.trimmingCharacters(in:.whitespacesAndNewlines)}}
                }.padding(12).background(.background,in:RoundedRectangle(cornerRadius:12))
                    .overlay(RoundedRectangle(cornerRadius:12).stroke(focus ? accent.opacity(0.65) : muted.opacity(0.2)))
                HStack {
                    Image(systemName:"folder").foregroundStyle(.secondary)
                    Button((m.folder as NSString).abbreviatingWithTildeInPath){NSWorkspace.shared.open(URL(fileURLWithPath:m.folder))}.buttonStyle(.plain).lineLimit(1).truncationMode(.middle)
                    Button("変更…"){m.choose(true)}.buttonStyle(.link)
                    Spacer()
                    Button {detail=true} label:{Label(m.settings.isEmpty ? "ログイン設定なし" : "yt-dlp 設定あり",systemImage:"person.crop.circle")}.buttonStyle(.plain).foregroundStyle(.secondary)
                }.font(.callout)
            }.disabled(m.busy)
            VStack(alignment:.leading,spacing:16) {
                Text(m.title.isEmpty ? "配信フォーマット" : m.title).font(.headline).lineLimit(1).textSelection(.enabled)
                HStack(spacing:16) {
                    Summary(label:"1080p Premium",value:m.premium,symbol:"sparkles",highlight:true)
                    Divider()
                    Summary(label:"通常の 1080p",value:m.standard,symbol:"rectangle")
                    Divider()
                    Summary(label:"音声",value:m.sound,symbol:"waveform")
                }.frame(height:44)
                if !m.variants.isEmpty {Text("ほかの Premium 形式   "+m.variants).font(.caption).foregroundStyle(.secondary).lineLimit(2)}
                Divider()
                HStack(spacing:9) {
                    if m.busy {ProgressView().controlSize(.small)}
                    else {Image(systemName:m.complete && m.success>0 ? "checkmark.circle.fill" : "info.circle").foregroundStyle(m.success>0 ? Color.green : muted)}
                    Text(m.message).font(.callout).lineLimit(2).fixedSize(horizontal:false,vertical:true)
                    Spacer()
                    if m.total>1 {Text("\(m.index) / \(m.total)").monospacedDigit()}
                    if !m.rows.isEmpty {Button("結果 \(m.rows.count) 件"){history=true}.buttonStyle(.link)}
                }
                if m.busy {ProgressView(value:m.progress).tint(accent)}
            }.padding(18).background(.background.opacity(0.75),in:RoundedRectangle(cornerRadius:16))
                .overlay(RoundedRectangle(cornerRadius:16).stroke(muted.opacity(0.15)))
            HStack {
                VStack(alignment:.leading,spacing:4) {
                    Text("Premium 版のみ保存").font(.callout.bold())
                    Text("通常版への切り替えなし・SHA-256 照合付き").foregroundStyle(.secondary).font(.caption)
                }
                Spacer()
                if m.busy {Button("中止"){m.cancel()}.disabled(m.cancelled).controlSize(.large)}
                else {
                    Group {
                        Button("形式を確認"){m.run(false)}
                        Button {m.run(true)} label:{Label(m.playlist ? "一括保存" : "保存",systemImage:"arrow.down.to.line").frame(minWidth:84)}
                            .buttonStyle(.borderedProminent).tint(accent)
                    }.controlSize(.large).disabled(m.url.trimmingCharacters(in:.whitespacesAndNewlines).isEmpty)
                }
            }
        }.padding(.horizontal,28).padding(.bottom,26).padding(.top,14)
            .frame(minWidth:695,idealWidth:740,maxWidth:1024)
            .onChange(of:m.url){m.reset()}
            .onChange(of:m.playlist){m.reset()}
            .onChange(of:m.preference){m.reset()}
            .sheet(isPresented:$history){Results(m:m)}
    }
    var settings:some View {
        VStack(alignment:.leading,spacing:12) {
            Text("アカウントと保存条件").font(.headline)
            Text("Premium 会員でも拡張版を取得できない場合があります。既存の yt-dlp のログイン設定を使う場合は、自分の設定ファイルを選択してください。")
            Text(m.settings.isEmpty ? "未設定（ログインなしで確認）" : (m.settings as NSString).lastPathComponent).foregroundStyle(.secondary)
            HStack {
                Button("yt-dlp 設定を選択…"){m.choose(false)}
                if !m.settings.isEmpty {Button("解除"){m.settings="";m.reset()}}
            }.disabled(m.busy)
            Divider()
            Text("設定ファイルの指定は今回の起動中のみ有効です。動画ごとに形式を確認し、拡張版を取得できない動画をスキップします。表示ビットレートは推定値です。")
            Text("保存が許可されている動画にのみご利用ください。").font(.caption).foregroundStyle(.secondary)
        }.fixedSize(horizontal:false,vertical:true).padding(20).frame(width:350)
    }
}
@main struct Downloader: App {
    @NSApplicationDelegateAdaptor(Termination.self) var delegate
    var body:some Scene {
        Window(appName,id:"primary") { Main().onAppear{NSApp.activate(ignoringOtherApps:true)} }
        .windowStyle(.hiddenTitleBar).windowResizability(.contentSize)
    }
}
