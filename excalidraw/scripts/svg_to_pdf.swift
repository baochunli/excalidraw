import AppKit
import PDFKit

// Usage: svg_to_pdf.swift INPUT.(svg|pdf) OUTPUT.pdf [TARGET_WIDTH_PT]
//
// Converts an SVG to PDF via Quartz, or rescales an existing PDF (every
// page), optionally to a target page width in big points -- useful when a
// figure must be committed at its true placed size so \includegraphics
// never rescales content. PDF input is drawn via CGPDFPage, so vector
// content stays vector.

guard CommandLine.arguments.count == 3 || CommandLine.arguments.count == 4 else {
    fatalError("usage: svg_to_quartz_pdf.swift INPUT.(svg|pdf) OUTPUT.pdf [TARGET_WIDTH_PT]")
}

let input = URL(fileURLWithPath: CommandLine.arguments[1])
let output = URL(fileURLWithPath: CommandLine.arguments[2])
var outputIsDir: ObjCBool = false
if FileManager.default.fileExists(atPath: output.path, isDirectory: &outputIsDir),
   outputIsDir.boolValue {
    fatalError("OUTPUT is an existing directory; refusing to replace it")
}
if input.resolvingSymlinksInPath().standardizedFileURL.path ==
   output.resolvingSymlinksInPath().standardizedFileURL.path {
    fatalError("INPUT and OUTPUT are the same path; refusing to overwrite the source")
}
// Remove any previous output now: a failed conversion must not leave a
// stale PDF behind.
if FileManager.default.fileExists(atPath: output.path) {
    do { try FileManager.default.removeItem(at: output) } catch {
        fatalError("could not remove existing OUTPUT (\(error)); " +
                   "a stale PDF would survive a failed conversion")
    }
}
let targetWidth: CGFloat? = {
    guard CommandLine.arguments.count == 4 else { return nil }
    guard let value = Double(CommandLine.arguments[3]),
          value.isFinite, value > 0 else {
        fatalError("TARGET_WIDTH_PT must be a positive finite number")
    }
    return CGFloat(value)
}()

let pdfData = NSMutableData()

func pageSize(natural: NSSize) -> NSSize {
    guard natural.width > 0, natural.height > 0 else {
        fatalError("source page has nonpositive size " +
                   "(\(natural.width) x \(natural.height))")
    }
    guard let tw = targetWidth else { return natural }
    let scale = tw / natural.width
    return NSSize(width: tw, height: natural.height * scale)
}

if input.pathExtension.lowercased() == "pdf" {
    guard let doc = CGPDFDocument(input as CFURL), doc.numberOfPages > 0 else {
        fatalError("could not load PDF")
    }
    // The visible size honors the page's CropBox (what viewers show)
    // and its /Rotate entry (90/270 swap axes).
    func displaySize(of page: CGPDFPage) -> NSSize {
        let box = page.getBoxRect(.cropBox)
        let rot = ((Int(page.rotationAngle) % 360) + 360) % 360
        return rot == 90 || rot == 270
            ? NSSize(width: box.height, height: box.width)
            : NSSize(width: box.width, height: box.height)
    }
    let size = pageSize(natural: displaySize(of: doc.page(at: 1)!))
    var mediaBox = CGRect(origin: .zero, size: size)
    guard let consumer = CGDataConsumer(data: pdfData as CFMutableData),
          let context = CGContext(consumer: consumer, mediaBox: &mediaBox, nil) else {
        fatalError("could not create PDF context")
    }
    for pageIndex in 1...doc.numberOfPages {
        guard let page = doc.page(at: pageIndex) else { continue }
        let pageOut = pageSize(natural: displaySize(of: page))
        var pageBox = CGRect(origin: .zero, size: pageOut)
        let info = [kCGPDFContextMediaBox as String: NSData(
            bytes: &pageBox, length: MemoryLayout<CGRect>.size)]
        context.beginPDFPage(info as CFDictionary)
        context.saveGState()
        // getDrawingTransform applies the page's /Rotate for us.
        let transform = page.getDrawingTransform(
            .cropBox, rect: pageBox, rotate: 0, preserveAspectRatio: true)
        context.concatenate(transform)
        context.drawPDFPage(page)
        context.restoreGState()
        context.endPDFPage()
    }
    context.closePDF()
} else {
    guard let image = NSImage(contentsOf: input) else {
        fatalError("could not load SVG")
    }
    guard image.size.width > 0, image.size.height > 0 else {
        fatalError("SVG has zero size; refusing to emit a blank page")
    }
    let pointsPerPixel = 72.0 / 96.0
    let natural = NSSize(
        width: image.size.width * pointsPerPixel,
        height: image.size.height * pointsPerPixel
    )
    let size = pageSize(natural: natural)
    var mediaBox = CGRect(origin: .zero, size: size)
    guard let consumer = CGDataConsumer(data: pdfData as CFMutableData),
          let context = CGContext(consumer: consumer, mediaBox: &mediaBox, nil) else {
        fatalError("could not create PDF context")
    }
    context.beginPDFPage(nil)
    NSGraphicsContext.saveGraphicsState()
    NSGraphicsContext.current = NSGraphicsContext(cgContext: context, flipped: false)
    image.draw(
        in: mediaBox,
        from: NSRect(origin: .zero, size: image.size),
        operation: .sourceOver,
        fraction: 1
    )
    NSGraphicsContext.restoreGraphicsState()
    context.endPDFPage()
    context.closePDF()
}

// PDFKit normalizes Quartz's unused xref entries when it serializes the final
// document. This keeps the generated PDF clean under strict validators.
guard let document = PDFDocument(data: pdfData as Data),
      document.write(to: output) else {
    fatalError("could not write PDF")
}
