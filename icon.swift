import AppKit

let dir = "Downloader.iconset"
try FileManager.default.createDirectory(atPath: dir, withIntermediateDirectories: true)
for n in [16, 32, 128, 256, 512] {
  for scale in [1, 2] {
    let px = n * scale
    let bm = NSBitmapImageRep(
      bitmapDataPlanes: nil, pixelsWide: px, pixelsHigh: px, bitsPerSample: 8, samplesPerPixel: 4,
      hasAlpha: true, isPlanar: false, colorSpaceName: .deviceRGB, bytesPerRow: 0, bitsPerPixel: 0)!
    NSGraphicsContext.current = NSGraphicsContext(bitmapImageRep: bm)
    NSGraphicsContext.current!.cgContext.scaleBy(x: CGFloat(px) / 1024, y: CGFloat(px) / 1024)
    let rect = NSRect(x: 97, y: 97, width: 830, height: 830)
    let base = NSBezierPath(roundedRect: rect, xRadius: 196, yRadius: 196)
    NSGraphicsContext.saveGraphicsState()
    let shadow = NSShadow()
    shadow.shadowOffset = NSSize(width: 0, height: -13)
    shadow.shadowBlurRadius = 22
    shadow.shadowColor = NSColor.black.withAlphaComponent(0.28)
    shadow.set()
    NSColor.systemRed.setFill()
    base.fill()
    NSGraphicsContext.restoreGraphicsState()
    NSGradient(
      starting: NSColor(srgbRed: 1, green: 0.31, blue: 0.39, alpha: 1),
      ending: NSColor(srgbRed: 0.72, green: 0.01, blue: 0.17, alpha: 1))!.draw(in: base, angle: -65)
    NSColor.white.setStroke()
    let p = NSBezierPath()
    p.lineCapStyle = .round
    p.lineJoinStyle = .round
    p.lineWidth = 76
    p.move(to: .init(x: 512, y: 741))
    p.line(to: .init(x: 512, y: 422))
    p.move(to: .init(x: 343, y: 568))
    p.line(to: .init(x: 512, y: 400))
    p.line(to: .init(x: 681, y: 568))
    p.move(to: .init(x: 306, y: 268))
    p.line(to: .init(x: 718, y: 268))
    p.stroke()
    let suffix = scale == 2 ? "@2x" : ""
    try bm.representation(using: .png, properties: [:])!.write(
      to: URL(fileURLWithPath: "\(dir)/icon_\(n)x\(n)\(suffix).png"))
  }
}
