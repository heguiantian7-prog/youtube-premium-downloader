import SwiftUI
import AppKit

private func tr(_ key: String) -> String {
    Bundle.main.localizedString(forKey: key, value: key, table: nil)
}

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
    @Published var preference = "Auto"
    @Published var folder = UserDefaults.standard.string(forKey:"output") ?? home.appendingPathComponent("Downloads").path
    @Published var settings = ""
    @Published var busy = false
    @Published var cancelled = false
    @Published var complete = false
    @Published var message = tr("Enter a YouTube URL")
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
        video=""; audio=""; path=""; message=url.isEmpty ? tr("Enter a YouTube URL") : tr("Check the available formats or start saving")
    }
    func choose(_ dir: Bool) {
        let panel=NSOpenPanel()
        panel.canChooseDirectories=dir; panel.canChooseFiles = !dir
        panel.canCreateDirectories=dir
        panel.prompt=dir ? tr("Select") : tr("Use Settings")
        panel.message=dir ? tr("Choose a destination folder") : tr("Choose your own yt-dlp config file. Only the sign-in setting will be used.")
        panel.showsHiddenFiles = !dir
        guard panel.runModal() == .OK, let value=panel.url?.path else {return}
        if dir {folder=value; UserDefaults.standard.set(value,forKey:"output")}
        else {settings=value; reset()}
    }
    func cancel() {
        cancelled=true; message=tr("Stopping…")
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
            if total>1 {message=String(format: tr(downloading ? "Saved %d of %d" : "Premium available for %d of %d"), success, total)}
        }
    }
    func run(_ download: Bool) {
        guard !busy, !url.isEmpty else {return}
        reset()
        guard FileManager.default.isExecutableFile(atPath:python),
              let script=Bundle.main.path(forResource:"engine",ofType:"py") else {
            message=tr("Python 3.14 or the download engine is missing."); complete=true; return
        }
        downloading=download; busy=true; cancelled=false; message=tr("Connecting to YouTube…")
        let payload:[String:Any]=["url":url,"playlist":playlist,"folder":folder,"preference":preference,"settings":settings,"download":download,
            "language":Bundle.main.preferredLocalizations.first ?? "en"]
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
        } catch {busy=false;complete=true;message=tr("Could not start the engine. ")+error.localizedDescription;return}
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
                if self.cancelled {self.message=tr("Stopped. Completed downloads are still in the destination folder.")}
                else if !self.complete {self.message=String(format: tr("Stopped with exit code %d"), task.terminationStatus);self.complete=true}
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
            HStack { Text(tr("Results")).font(.title2.bold()); Spacer(); Button(tr("Close")){dismiss()}.keyboardShortcut(.cancelAction) }.padding(16)
            List(m.rows) { row in
                HStack(alignment:.top) {
                    Image(systemName:row.ok ? "checkmark.circle.fill" : "minus.circle").foregroundStyle(row.ok ? Color.green : muted)
                    VStack(alignment:.leading,spacing:6) {
                        Text(row.title).fontWeight(.semibold)
                        Text(row.message).foregroundStyle(.secondary)
                        if !row.path.isEmpty {
                            Text(tr("Video and audio SHA-256 hashes match after merging.")).font(.caption)
                            Text("V  "+row.video+"\nA  "+row.audio).font(.system(size:11,design:.monospaced)).textSelection(.enabled)
                        }
                    }
                    Spacer()
                    if !row.path.isEmpty { Button(tr("Show in Finder")){NSWorkspace.shared.activateFileViewerSelecting([URL(fileURLWithPath:row.path)])} }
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
                    Text(tr("1080p Premium  /  MKV  /  No re-encoding")).font(.subheadline).foregroundStyle(.secondary)
                }
                Spacer()
                Button {detail.toggle()} label:{Image(systemName:"gearshape").font(.title3)}.buttonStyle(.plain).help(tr("Account and download settings"))
                    .popover(isPresented:$detail){settings}
            }
            VStack(alignment:.leading,spacing:12) {
                HStack {
                    Picker("",selection:$m.playlist) {Text(tr("Video")).tag(false);Text(tr("Playlist")).tag(true)}.labelsHidden().pickerStyle(.segmented).frame(width:178)
                    Spacer()
                    Picker(tr("Preferred codec"),selection:$m.preference) {
                        ForEach(["Auto","VP9","AV1"],id:\.self){Text(tr($0))}
                    }.frame(width:210).help(tr("Auto selects the highest estimated bitrate. If your preferred codec is unavailable, the app tries another Premium format."))
                }
                HStack(spacing:10) {
                    Image(systemName:"link").foregroundStyle(.secondary)
                    TextField(m.playlist ? tr("YouTube playlist URL") : tr("YouTube video URL"),text:$m.url)
                        .focused($focus).textFieldStyle(.plain).font(.body).onSubmit{m.run(false)}
                    if !m.url.isEmpty {Button{m.url=""}label:{Image(systemName:"xmark.circle.fill")}.buttonStyle(.plain).foregroundStyle(.secondary)}
                    Button(tr("Paste")){if let s=NSPasteboard.general.string(forType:.string){m.url=s.trimmingCharacters(in:.whitespacesAndNewlines)}}
                }.padding(12).background(.background,in:RoundedRectangle(cornerRadius:12))
                    .overlay(RoundedRectangle(cornerRadius:12).stroke(focus ? accent.opacity(0.65) : muted.opacity(0.2)))
                HStack {
                    Image(systemName:"folder").foregroundStyle(.secondary)
                    Button((m.folder as NSString).abbreviatingWithTildeInPath){NSWorkspace.shared.open(URL(fileURLWithPath:m.folder))}.buttonStyle(.plain).lineLimit(1).truncationMode(.middle)
                    Button(tr("Change…")){m.choose(true)}.buttonStyle(.link)
                    Spacer()
                    Button {detail=true} label:{Label(m.settings.isEmpty ? tr("No sign-in settings") : tr("yt-dlp config selected"),systemImage:"person.crop.circle")}.buttonStyle(.plain).foregroundStyle(.secondary)
                }.font(.callout)
            }.disabled(m.busy)
            VStack(alignment:.leading,spacing:16) {
                Text(m.title.isEmpty ? tr("Available formats") : m.title).font(.headline).lineLimit(1).textSelection(.enabled)
                HStack(spacing:16) {
                    Summary(label:"1080p Premium",value:m.premium,symbol:"sparkles",highlight:true)
                    Divider()
                    Summary(label:tr("Standard 1080p"),value:m.standard,symbol:"rectangle")
                    Divider()
                    Summary(label:tr("Audio"),value:m.sound,symbol:"waveform")
                }.frame(height:44)
                if !m.variants.isEmpty {Text(tr("Other Premium formats    ")+m.variants).font(.caption).foregroundStyle(.secondary).lineLimit(2)}
                Divider()
                HStack(spacing:9) {
                    if m.busy {ProgressView().controlSize(.small)}
                    else {Image(systemName:m.complete && m.success>0 ? "checkmark.circle.fill" : "info.circle").foregroundStyle(m.success>0 ? Color.green : muted)}
                    Text(m.message).font(.callout).lineLimit(2).fixedSize(horizontal:false,vertical:true)
                    Spacer()
                    if m.total>1 {Text("\(m.index) / \(m.total)").monospacedDigit()}
                    if !m.rows.isEmpty {Button(String(format: tr("Results (%d)"), m.rows.count)){history=true}.buttonStyle(.link)}
                }
                if m.busy {ProgressView(value:m.progress).tint(accent)}
            }.padding(18).background(.background.opacity(0.75),in:RoundedRectangle(cornerRadius:16))
                .overlay(RoundedRectangle(cornerRadius:16).stroke(muted.opacity(0.15)))
            HStack {
                VStack(alignment:.leading,spacing:4) {
                    Text(tr("1080p Premium only")).font(.callout.bold())
                    Text(tr("No standard fallback. SHA-256 checks run on save.")).foregroundStyle(.secondary).font(.caption)
                }
                Spacer()
                if m.busy {Button(tr("Stop")){m.cancel()}.disabled(m.cancelled).controlSize(.large)}
                else {
                    Group {
                        Button(tr("Check formats")){m.run(false)}
                        Button {m.run(true)} label:{Label(m.playlist ? tr("Save playlist") : tr("Save"),systemImage:"arrow.down.to.line").frame(minWidth:84)}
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
            Text(tr("Account and downloads")).font(.headline)
            Text(tr("Some videos offer no enhanced stream, even with Premium. To use your existing yt-dlp sign-in settings, select your own configuration file."))
            Text(m.settings.isEmpty ? tr("No config selected (signed out)") : (m.settings as NSString).lastPathComponent).foregroundStyle(.secondary)
            HStack {
                Button(tr("Choose yt-dlp config…")){m.choose(false)}
                if !m.settings.isEmpty {Button(tr("Clear")){m.settings="";m.reset()}}
            }.disabled(m.busy)
            Divider()
            Text(tr("The selection lasts until you quit. The app checks each video and skips those without an available Premium stream. Bitrates are estimates."))
            Text(tr("Only save videos you have permission to download.")).font(.caption).foregroundStyle(.secondary)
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
