import Foundation
import AppKit
import CoreGraphics
import Vision
import ImageIO

func emit(_ value: Any) {
 let data = try! JSONSerialization.data(withJSONObject: value, options: [.sortedKeys])
 print(String(data: data, encoding: .utf8)!)
}
let args = Array(CommandLine.arguments.dropFirst())
guard let action=args.first else { exit(64) }
if action == "windows" {
 let pid=Int(args[1])!
 let list=CGWindowListCopyWindowInfo([.optionAll,.excludeDesktopElements], kCGNullWindowID) as! [[String:Any]]
 let rows=list.filter{($0[kCGWindowOwnerPID as String] as? Int)==pid}.map { x -> [String:Any] in
  ["id":x[kCGWindowNumber as String]!, "pid":pid,"name":x[kCGWindowName as String] ?? "", "owner":x[kCGWindowOwnerName as String] ?? "", "onscreen":x[kCGWindowIsOnscreen as String] ?? false, "bounds":x[kCGWindowBounds as String]!,"layer":x[kCGWindowLayer as String]!]
 }
 emit(["windows":rows,"screenCaptureAllowed":CGPreflightScreenCaptureAccess(),"displayBounds":["width":CGDisplayBounds(CGMainDisplayID()).width,"height":CGDisplayBounds(CGMainDisplayID()).height],"displayPixels":[CGDisplayPixelsWide(CGMainDisplayID()),CGDisplayPixelsHigh(CGMainDisplayID())]])
} else if action == "focus" {
 let pid=pid_t(args[1])!
 guard let app=NSRunningApplication(processIdentifier:pid) else { exit(2) }
 let ok=app.activate(options:[.activateAllWindows,.activateIgnoringOtherApps]); emit(["activated":ok,"pid":Int(pid)])
} else if action == "input" {
 let pid=pid_t(args[1])!
 guard let app=NSRunningApplication(processIdentifier:pid) else { exit(2) }
 _=app.activate(options:[.activateAllWindows,.activateIgnoringOtherApps]);usleep(250_000)
 guard NSWorkspace.shared.frontmostApplication?.processIdentifier == pid else { fputs("Refusing input: target not foreground\n",stderr);exit(3) }
 let source=CGEventSource(stateID:.hidSystemState)
 if args[2] == "key" {
  let code=CGKeyCode(args[3])!
  CGEvent(keyboardEventSource:source,virtualKey:code,keyDown:true)!.post(tap:.cghidEventTap)
  usleep(70_000)
  CGEvent(keyboardEventSource:source,virtualKey:code,keyDown:false)!.post(tap:.cghidEventTap)
 } else if args[2] == "click" {
  let point=CGPoint(x:Double(args[3])!,y:Double(args[4])!)
  CGEvent(mouseEventSource:source,mouseType:.mouseMoved,mouseCursorPosition:point,mouseButton:.left)!.post(tap:.cghidEventTap)
  usleep(70_000)
  CGEvent(mouseEventSource:source,mouseType:.leftMouseDown,mouseCursorPosition:point,mouseButton:.left)!.post(tap:.cghidEventTap)
  usleep(70_000)
  CGEvent(mouseEventSource:source,mouseType:.leftMouseUp,mouseCursorPosition:point,mouseButton:.left)!.post(tap:.cghidEventTap)
 } else {exit(64)}
 emit(["inputPosted":true,"targetPid":Int(pid),"foregroundVerified":true])
} else if action == "ocr" {
 let url=URL(fileURLWithPath:args[1])
 let request=VNRecognizeTextRequest()
 request.recognitionLevel = .accurate
 request.usesLanguageCorrection=false
 request.recognitionLanguages=["en-US"]
 try VNImageRequestHandler(url:url,options:[:]).perform([request])
 let source=CGImageSourceCreateWithURL(url as CFURL,nil)!
 let image=CGImageSourceCreateImageAtIndex(source,0,nil)!
 let rows=(request.results ?? []).compactMap { r -> [String:Any]? in
  guard let t=r.topCandidates(1).first else { return nil }
  return ["text":t.string,"confidence":t.confidence,"x":r.boundingBox.origin.x,"y":r.boundingBox.origin.y,"width":r.boundingBox.width,"height":r.boundingBox.height]
 }
 emit(["width":image.width,"height":image.height,"text":rows])
} else { exit(64) }
