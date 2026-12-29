import AppKit

// All examples are ephemeral. No preferences, chat history, files, or service clients.
struct Example {
    var number: Int
    let name: String
    let steps: [String]
    var round = 0
    var paused = false

    var next: String { steps[round % steps.count] }
    var latest: String {
        if round == 0 { return "尚未完成首轮" }
        return steps[(round - 1) % steps.count] + " · 刚刚"
    }
}

struct SampleBoard {
    var projects = [
        Example(number: 1, name: "海岸图鉴", steps: ["核对潮间带条目", "复查地图标记", "挑选下期主题"]),
        Example(number: 2, name: "街角放映室", steps: ["整理下周片单", "校对海报日期", "核对下场安排"])
    ]
    var tasks = [
        Example(number: 1, name: "校对邀请函", steps: ["检查时间和地点", "整理新一轮校对项"]),
        Example(number: 2, name: "挑选封面图", steps: ["对比两张构图", "准备下一组候选图"])
    ]
    var finished = 0
    var privateMode = true
    var showingProjects = true
    var expanded = true
    var feedback = ""

    var rows: [Example] { showingProjects ? projects : tasks }
    var activeProjects: Int { projects.filter { !$0.paused }.count }
    func title(_ i: Int) -> String {
        privateMode ? (showingProjects ? "项目 " : "任务 ") + String(format: "%02d", rows[i].number) : rows[i].name
    }
    func detail(_ i: Int) -> String {
        if privateMode { return "下一步已隐藏" }
        return "下一步  " + rows[i].next
    }

    mutating func finish(_ i: Int) {
        if showingProjects {
            guard projects.indices.contains(i), !projects[i].paused else { return }
            projects[i].round += 1
            feedback = "已完成一轮，项目继续保留"
        } else {
            guard tasks.indices.contains(i) else { return }
            tasks.remove(at: i)
            finished += 1
            feedback = "已从活跃任务移除，项目数不变"
        }
    }
    mutating func togglePause(_ i: Int) {
        guard projects.indices.contains(i) else { return }
        projects[i].paused.toggle()
        feedback = projects[i].paused ? "项目已暂停，进度保留" : "项目已恢复"
    }
    mutating func promote(_ i: Int) {
        guard tasks.indices.contains(i) else { return }
        var item = tasks.remove(at: i)
        item.number = projects.count + 1
        projects.append(item)
        showingProjects = true
        feedback = "已转为长期项目，保留原来的下一步"
    }
}

func checkExamples() {
    var b = SampleBoard()
    precondition(b.expanded && b.showingProjects && b.privateMode && b.activeProjects == 2)
    precondition(!b.title(0).contains(b.projects[0].name) && !b.detail(0).contains(b.projects[0].next))
    b.privateMode = false
    let old = b.detail(0)
    b.finish(0)
    precondition(b.projects.count == 2 && b.projects[0].round == 1 && b.detail(0) != old)
    b.togglePause(0)
    b.finish(0)
    precondition(b.activeProjects == 1 && b.projects[0].round == 1)
    b.togglePause(0)
    precondition(b.activeProjects == 2)
    b.showingProjects = false
    b.privateMode = true
    let remainingTitle = b.title(1)
    b.finish(0)
    precondition(b.title(0) == remainingTitle)
    precondition(b.projects.count == 2 && b.tasks.count == 1 && b.finished == 1)
    let promoted = b.tasks[0]
    b.promote(0)
    precondition(b.projects.count == 3 && b.tasks.isEmpty && b.projects[2].next == promoted.next)
    precondition(b.showingProjects && b.finished == 1 && b.title(2) == "项目 03")
    print("PASS — 模拟任务、转为长期、轮次、暂停与恢复、隐私")
}

private let mint = NSColor(srgbRed: 0.46, green: 0.92, blue: 0.78, alpha: 1)
private let ash = NSColor(white: 0.70, alpha: 1)
private let ink = NSColor(white: 0.042, alpha: 1)
private let slate = NSColor(white: 0.16, alpha: 1)
private let pearl = NSColor(white: 0.97, alpha: 1)

final class ActionButton: NSButton {
    var handler: (() -> Void)?
    private var hovered = false
    private var tracking: NSTrackingArea?
    private let fill: NSColor
    private let textColor: NSColor
    private let size: CGFloat

    init(_ rect: NSRect, _ caption: String, _ color: NSColor, _ fg: NSColor, _ size: CGFloat, _ action: @escaping () -> Void) {
        fill = color
        textColor = fg
        self.size = size
        handler = action
        super.init(frame: rect)
        title = caption
        isBordered = false
        focusRingType = .none
        target = self
        self.action = #selector(runAction)
        setAccessibilityLabel(caption)
    }
    required init?(coder: NSCoder) { fatalError() }
    @objc private func runAction() { handler?() }
    override func acceptsFirstMouse(for event: NSEvent?) -> Bool { true }
    override func updateTrackingAreas() {
        super.updateTrackingAreas()
        if let area = tracking { removeTrackingArea(area) }
        let area = NSTrackingArea(rect: bounds, options: [.mouseEnteredAndExited, .activeAlways, .inVisibleRect], owner: self, userInfo: nil)
        addTrackingArea(area)
        tracking = area
    }
    override func mouseEntered(with event: NSEvent) { hovered = true; needsDisplay = true }
    override func mouseExited(with event: NSEvent) { hovered = false; needsDisplay = true }
    override func resetCursorRects() { if isEnabled { addCursorRect(bounds, cursor: .pointingHand) } }
    override func draw(_ dirtyRect: NSRect) {
        let tone = (hovered && isEnabled) ? fill.blended(withFraction: 0.12, of: .white) ?? fill : fill
        tone.withAlphaComponent(isEnabled ? 1 : 0.48).setFill()
        let r = min(11, bounds.height / 2)
        NSBezierPath(roundedRect: bounds, xRadius: r, yRadius: r).fill()
        let label = NSAttributedString(string: title, attributes: [
            .font: NSFont.systemFont(ofSize: size, weight: .medium),
            .foregroundColor: isEnabled ? textColor : NSColor(white: 0.53, alpha: 1)
        ])
        let s = label.size()
        label.draw(at: NSPoint(x: (bounds.width - s.width)/2, y: (bounds.height - s.height)/2))
    }
}

final class Canvas: NSView {
    override var isFlipped: Bool { true }
    override func acceptsFirstMouse(for event: NSEvent?) -> Bool { true }
    override func mouseDown(with event: NSEvent) { window?.performDrag(with: event) }
    override func hitTest(_ point: NSPoint) -> NSView? {
        guard let child = super.hitTest(point) else { return nil }
        return child is ActionButton ? child : self
    }
}

final class DemoWindow: NSPanel {
    var board = SampleBoard()
    private let canvas = Canvas()
    override var canBecomeKey: Bool { true }
    override var canBecomeMain: Bool { false }

    init() {
        super.init(contentRect: .zero, styleMask: [.borderless, .nonactivatingPanel],
                   backing: .buffered, defer: false)
        isReleasedWhenClosed = false
        isFloatingPanel = true
        level = .floating
        hidesOnDeactivate = false
        hasShadow = true
        isOpaque = false
        backgroundColor = .clear
        appearance = NSAppearance(named: .darkAqua)
        animationBehavior = .none
        acceptsMouseMovedEvents = true
        contentView = canvas
        canvas.wantsLayer = true
        canvas.layer?.backgroundColor = ink.cgColor
        canvas.layer?.borderColor = NSColor(white: 1, alpha: 0.15).cgColor
        canvas.layer?.borderWidth = 1
        canvas.layer?.cornerCurve = .continuous
        redraw(initial: true)
    }
    override func cancelOperation(_ sender: Any?) { NSApp.terminate(nil) }
    override func performKeyEquivalent(with event: NSEvent) -> Bool {
        if event.modifierFlags.contains(.command), ["w","q"].contains(event.charactersIgnoringModifiers ?? "") {
            NSApp.terminate(nil)
            return true
        }
        return super.performKeyEquivalent(with: event)
    }

    private func text(_ str: String, _ x: CGFloat, _ y: CGFloat, _ w: CGFloat, _ size: CGFloat,
                      _ fg: NSColor = pearl, _ weight: NSFont.Weight = .regular) {
        let label = NSTextField(labelWithString: str)
        label.font = .systemFont(ofSize: size, weight: weight)
        label.textColor = fg
        label.lineBreakMode = .byTruncatingTail
        label.frame = NSRect(x: x, y: y, width: w, height: ceil(size * 1.5))
        canvas.addSubview(label)
    }
    private func shape(_ x: CGFloat, _ y: CGFloat, _ w: CGFloat, _ h: CGFloat, _ r: CGFloat, _ fill: NSColor) {
        let v = NSView(frame: NSRect(x: x, y: y, width: w, height: h))
        v.wantsLayer = true
        v.layer?.cornerRadius = r
        v.layer?.backgroundColor = fill.cgColor
        canvas.addSubview(v)
    }
    private func button(_ str: String, _ x: CGFloat, _ y: CGFloat, _ w: CGFloat,
                        _ fill: NSColor = slate, _ fg: NSColor = pearl, enabled: Bool = true,
                        _ action: @escaping (DemoWindow) -> Void) {
        let b = ActionButton(NSRect(x: x, y: y, width: w, height: 28), str, fill, fg, 12) { [weak self] in
            guard let self else { return }
            action(self)
            self.redraw()
        }
        b.isEnabled = enabled
        canvas.addSubview(b)
    }
    private func redraw(initial: Bool = false) {
        let open = board.expanded
        let width: CGFloat = open ? 460 : 310
        let rows = max(1, board.rows.count)
        let gap: CGFloat = board.showingProjects ? 100 : 78
        let height: CGFloat = open ? 150 + gap * CGFloat(rows) : 48
        let visible = (screen ?? NSScreen.main)?.visibleFrame ?? NSRect(x: 0, y: 0, width: 1000, height: 700)
        let mid = initial ? visible.midX : frame.midX
        let top = initial ? visible.maxY - 12 : frame.maxY
        let x = max(visible.minX, min(mid - width/2, visible.maxX - width))
        let y = max(visible.minY, min(top - height, visible.maxY - height))
        canvas.subviews.forEach { $0.removeFromSuperview() }
        setFrame(NSRect(x: x.rounded(), y: y.rounded(), width: width, height: height), display: true)
        canvas.layer?.cornerRadius = open ? 25 : 24
        shape(19, 20, 8, 8, 4, mint)
        button("×", width - 42, 10, 28) { _ in NSApp.terminate(nil) }
        canvas.subviews.last?.setAccessibilityLabel("关闭模拟并退出")
        button(open ? "收起" : "展开", width - 98, 10, 50) { $0.board.expanded.toggle() }
        invalidateShadow()
        guard open else {
            text("模拟    项目 \(board.projects.count)   ·   一次任务 \(board.tasks.count)", 35, 15, 174, 12, pearl, .medium)
            return
        }
        text("Rainbell · 雨铃", 35, 13, 135, 15, pearl, .semibold)
        text("本地模拟", 168, 15, 75, 12, mint, .medium)
        button(board.privateMode ? "显示详情" : "匿名显示", 275, 10, 80) { $0.board.privateMode.toggle() }

        for (i, label) in ["长期项目  \(board.projects.count)", "一次任务  \(board.tasks.count)"].enumerated() {
            let selected = board.showingProjects == (i == 0)
            button(label, 16 + 217 * CGFloat(i), 54, 211, selected ? mint : slate, selected ? ink : ash) { w in
                w.board.showingProjects = i == 0
                w.board.feedback = ""
            }
        }
        let summary = board.showingProjects
            ? "推进中 \(board.activeProjects)   ·   暂停 \(board.projects.count - board.activeProjects)    完成一轮后仍保留项目"
            : "活跃 \(board.tasks.count)   ·   已完成 \(board.finished)    仅手动转为长期才计入项目"
        text(summary, 20, 92, 424, 12, ash)
        if board.rows.isEmpty {
            text("没有活跃的一次任务", 22, 138, 388, 14, pearl, .medium)
        }
        for (i, row) in board.rows.enumerated() {
            let yy = 117 + CGFloat(i) * gap
            shape(14, yy, 432, gap - 8, 15, NSColor(white: 0.105, alpha: 1))
            text(board.title(i), 26, yy + 12, 130, 14, pearl, .medium)
            let status = row.paused ? "已暂停" : (board.showingProjects ? (row.round == 0 ? "待开始" : "已完成 \(row.round) 轮") : "活跃")
            text(status, 162, yy + 14, 87, 11, row.paused ? ash : mint)
            if board.showingProjects {
                text(board.privateMode ? "上次进展已隐藏" : "上次  " + row.latest, 26, yy+36, 231, 12, ash)
            }
            text(board.detail(i), 26, yy + (board.showingProjects ? 59 : 38), 231, 12, board.privateMode ? ash : pearl)
            if board.showingProjects {
                button(row.paused ? "恢复" : "暂停", 267, yy + 32, 62) { $0.board.togglePause(i) }
                button("完成一轮", 337, yy + 32, 96, slate, mint, enabled: !row.paused) { $0.board.finish(i) }
            } else {
                button("转为长期", 267, yy + 21, 88) { $0.board.promote(i) }
                button("完成", 363, yy + 21, 70, slate, mint) { $0.board.finish(i) }
            }
        }
        let hint = board.privateMode ? "匿名模式 · 点「显示详情」看虚构名称和下一步" : "拖动空白处移动 · 关闭后清空模拟记录"
        text(board.feedback.isEmpty ? hint : board.feedback, 20, height - 30, 420, 12, board.feedback.isEmpty ? ash : mint)
    }
}

if CommandLine.arguments.contains("--self-test") {
    checkExamples()
} else {
    let app = NSApplication.shared
    app.setActivationPolicy(.accessory)
    let demo = DemoWindow()
    demo.orderFrontRegardless()
    withExtendedLifetime(demo) { app.run() }
}
