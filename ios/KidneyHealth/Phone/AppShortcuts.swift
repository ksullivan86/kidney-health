// Siri and the Shortcuts app (owner, 2026-12-19: "siri scan my food", "add this receipt or recipe", "add this to pantry"). Each
// action opens the app at that screen, the same as a Home Screen shortcut (Phone/QuickActions.swift): nothing is read, sent or
// saved until the person takes the photo and checks it. Apple asks every spoken phrase to name the app.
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

struct FoodShortcuts: AppShortcutsProvider {
    static var appShortcuts: [AppShortcut] {
        AppShortcut(intent: ScanFoodIntent(), phrases: ["Scan my food in \(.applicationName)", "\(.applicationName) scan my food",
                                                        "Scan food with \(.applicationName)"],
                    shortTitle: "Scan food", systemImageName: "camera.viewfinder")
        AppShortcut(intent: MealPhotoIntent(), phrases: ["Photo of my meal in \(.applicationName)", "\(.applicationName) log my meal from a photo"],
                    shortTitle: "Meal photo", systemImageName: "fork.knife")
        AppShortcut(intent: ReceiptIntent(), phrases: ["Add this receipt to \(.applicationName)", "\(.applicationName) add a receipt"],
                    shortTitle: "Add a receipt", systemImageName: "doc.text.viewfinder")
        AppShortcut(intent: RecipeIntent(), phrases: ["Add this recipe to \(.applicationName)", "\(.applicationName) scan a recipe"],
                    shortTitle: "Scan a recipe", systemImageName: "book")
        AppShortcut(intent: PantryIntent(), phrases: ["Add this to my pantry in \(.applicationName)", "\(.applicationName) add to the pantry"],
                    shortTitle: "Add to the pantry", systemImageName: "archivebox")
    }
}
