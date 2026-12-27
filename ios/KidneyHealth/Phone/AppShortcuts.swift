// Siri and the Shortcuts app (owner, 2026-12-19: "siri scan my food", "add this receipt or recipe", "add this to pantry"). Each
// action opens the app at that screen, the same as a Home Screen shortcut (Phone/QuickActions.swift): nothing is read, sent or
// saved until the person takes the photo and checks it. Apple asks every spoken phrase to name the app.
//
// The actions that work without opening the app are in VoiceIntents.swift; the phrases for all of them are at the end of this file.
import AppIntents

/// Opens the app at one screen. `openAppWhenRun`: the camera and the check step need the app in front.
protocol OpenScreenIntent: AppIntent {
    static var action: QuickAction { get }
}

extension OpenScreenIntent {
    static var openAppWhenRun: Bool { true }

    @MainActor
    func perform() async throws -> some IntentResult {
        QuickActions.shared.handle(Self.action)
        return .result()
    }
}

struct ScanFoodIntent: OpenScreenIntent {
    static let title: LocalizedStringResource = "Scan food"
    static let action = QuickAction.scan
}

struct MealPhotoIntent: OpenScreenIntent {
    static let title: LocalizedStringResource = "Photo of my meal"
    static let action = QuickAction.meal
}

struct ReceiptIntent: OpenScreenIntent {
    static let title: LocalizedStringResource = "Add a receipt"
    static let action = QuickAction.receipt
}

struct RecipeIntent: OpenScreenIntent {
    static let title: LocalizedStringResource = "Scan a recipe"
    static let action = QuickAction.recipe
}

struct PantryIntent: OpenScreenIntent {
    static let title: LocalizedStringResource = "Add to the pantry"
    static let action = QuickAction.pantry
}

/// "Add this receipt" and "Add this recipe" share one of the ten places Apple gives an app. The two actions above stay for shortcuts
/// people already made.
enum Paper: String, AppEnum {
    case receipt, recipe
    static let typeDisplayRepresentation: TypeDisplayRepresentation = "Paper"
    static let caseDisplayRepresentations: [Paper: DisplayRepresentation] = [.receipt: "receipt", .recipe: "recipe"]
}

struct ScanPaperIntent: AppIntent {
    static let title: LocalizedStringResource = "Scan a receipt or recipe"
    static let openAppWhenRun = true

    @Parameter(title: "Receipt or recipe", requestValueDialog: "A receipt or a recipe?") var paper: Paper

    static var parameterSummary: some ParameterSummary { Summary("Scan a \(\.$paper)") }

    @MainActor
    func perform() async throws -> some IntentResult {
        QuickActions.shared.handle(paper == .receipt ? .receipt : .recipe)
        return .result()
    }
}

/// Apple allows ten, each phrase must name the app, and a phrase can hold one value from a list the app gives (never free words). The
/// page shows these phrases to people (js/views/siri.js); tests/test_voice.py keeps the two the same.
struct FoodShortcuts: AppShortcutsProvider {
    static var appShortcuts: [AppShortcut] {
        AppShortcut(intent: LogFoodIntent(), phrases: ["Log food in \(.applicationName)", "Log what I ate in \(.applicationName)",
                                                       "Log \(\.$food) in \(.applicationName)", "\(.applicationName) log \(\.$food)"],
                    shortTitle: "Log food", systemImageName: "mic")
        AppShortcut(intent: LeftTodayIntent(), phrases: ["What's left today in \(.applicationName)", "What do I have left in \(.applicationName)",
                                                         "How much \(\.$topic) do I have left in \(.applicationName)",
                                                         "How much \(\.$topic) is left in \(.applicationName)"],
                    shortTitle: "What is left today", systemImageName: "chart.bar")
        AppShortcut(intent: LogWaterIntent(), phrases: ["Log water in \(.applicationName)", "Log \(\.$size) of water in \(.applicationName)"],
                    shortTitle: "Log water", systemImageName: "drop")
        AppShortcut(intent: LogMeasureIntent(), phrases: ["Log my \(\.$kind) in \(.applicationName)", "\(.applicationName) log my \(\.$kind)"],
                    shortTitle: "Log a reading", systemImageName: "heart")
        AppShortcut(intent: AddToListIntent(), phrases: ["Add to my shopping list in \(.applicationName)", "Add to my \(.applicationName) shopping list"],
                    shortTitle: "Shopping list", systemImageName: "cart")
        AppShortcut(intent: UndoVoiceIntent(), phrases: ["Undo that in \(.applicationName)", "\(.applicationName) undo that"],
                    shortTitle: "Undo", systemImageName: "arrow.uturn.backward")
        AppShortcut(intent: ScanFoodIntent(), phrases: ["Scan my food in \(.applicationName)", "\(.applicationName) scan my food",
                                                        "Scan food with \(.applicationName)"],
                    shortTitle: "Scan food", systemImageName: "camera.viewfinder")
        AppShortcut(intent: MealPhotoIntent(), phrases: ["Photo of my meal in \(.applicationName)", "\(.applicationName) log my meal from a photo"],
                    shortTitle: "Meal photo", systemImageName: "fork.knife")
        AppShortcut(intent: ScanPaperIntent(), phrases: ["Add this \(\.$paper) to \(.applicationName)", "\(.applicationName) add a \(\.$paper)",
                                                         "\(.applicationName) scan a \(\.$paper)"],
                    shortTitle: "Receipt or recipe", systemImageName: "doc.text.viewfinder")
        AppShortcut(intent: PantryIntent(), phrases: ["Add this to my pantry in \(.applicationName)", "\(.applicationName) add to the pantry"],
                    shortTitle: "Add to the pantry", systemImageName: "archivebox")
    }
}
