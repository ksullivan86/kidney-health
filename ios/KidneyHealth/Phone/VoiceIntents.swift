// What Siri and the Shortcuts app can do without opening the app (design note 67). The words people say are in AppShortcuts.swift.
//
// Logging works on a locked phone and says back only what was just said. Reading the log needs the phone unlocked
// (authenticationPolicy), and is refused while the app's own lock is on (js/mock/voice.js).
import AppIntents

/// A food, saved meal or usual meal the person can name in one sentence. The id carries the name, so the page can check it.
struct FoodName: AppEntity {
    static let typeDisplayRepresentation: TypeDisplayRepresentation = "Food or meal"
    static let defaultQuery = FoodNameQuery()
    let id: String
    let name: String
    let full: String

    var displayRepresentation: DisplayRepresentation {
        full == name ? DisplayRepresentation(title: "\(name)")
            : DisplayRepresentation(title: "\(name)", subtitle: "\(full)", synonyms: ["\(full)"])
    }

    init(_ row: VoiceReply.Name) { id = row.id; name = row.name; full = row.full }
    /// Words that are not on the list: the page looks for the food.
    init(words: String) { id = "say:\(words)"; name = words; full = words }
}

struct FoodNameQuery: EntityStringQuery {
    func entities(for identifiers: [String]) async throws -> [FoodName] {
        let known = VoiceNames.saved()
        return identifiers.compactMap { id in
            if id.hasPrefix("say:") { return FoodName(words: String(id.dropFirst(4))) }
            return known.first { $0.id == id }.map(FoodName.init)
        }
    }

    func entities(matching string: String) async throws -> [FoodName] {
        let known = VoiceNames.saved().filter { $0.name.localizedCaseInsensitiveContains(string) || $0.full.localizedCaseInsensitiveContains(string) }
        return known.map(FoodName.init) + [FoodName(words: string)]
    }

    func suggestedEntities() async throws -> [FoodName] { VoiceNames.saved().map(FoodName.init) }
}

struct LogFoodIntent: AppIntent {
    static let title: LocalizedStringResource = "Log food"
    static let description = IntentDescription("Logs what you ate or drank, and says back what it saved.")
    static let authenticationPolicy: IntentAuthenticationPolicy = .alwaysAllowed

    @Parameter(title: "Food or meal") var food: FoodName?
    @Parameter(title: "What you had", description: "Such as: two eggs and a cup of coffee for breakfast") var words: String?

    static var parameterSummary: some ParameterSummary { Summary("Log \(\.$words)") { \.$food } }

    init() {}

    @MainActor
    func perform() async throws -> some IntentResult & ProvidesDialog {
        var fields: [String: String] = [:]
        if let food {
            if food.id.hasPrefix("say:") { fields["text"] = food.name } else { fields["item"] = food.id }
        } else if let words, !words.isEmpty {
            fields["text"] = words
        } else {
            fields["text"] = try await $words.requestValue("What did you have?")
        }
        let say = try await VoiceTalk.run("log", fields,
            pick: { ask, names in try await $words.requestDisambiguation(among: names, dialog: "\(ask)") },
            confirm: { ask in try await $words.requestConfirmation(for: words ?? "", dialog: "\(ask)") },
            words: { ask in try await $words.requestValue("\(ask)") })
        return .result(dialog: "\(say)")
    }
}

enum LeftTopic: String, AppEnum {
    case calories = "calories_kcal", protein = "protein_g", carbs = "carbs_g", fat = "fat_g", satFat = "sat_fat_g", fiber = "fiber_g"
    case sugar = "sugar_g", sodium = "sodium_mg", potassium = "potassium_mg", phosphorus = "phosphorus_mg", calcium = "calcium_mg", fluid = "fluid_ml"

    static let typeDisplayRepresentation: TypeDisplayRepresentation = "Nutrient"
    static let caseDisplayRepresentations: [LeftTopic: DisplayRepresentation] = [
        .calories: "calories", .protein: "protein", .carbs: DisplayRepresentation(title: "carbs", synonyms: ["carbohydrate", "carbohydrates"]),
        .fat: "fat", .satFat: "saturated fat", .fiber: "fiber", .sugar: "sugar", .sodium: DisplayRepresentation(title: "sodium", synonyms: ["salt"]),
        .potassium: "potassium", .phosphorus: DisplayRepresentation(title: "phosphorus", synonyms: ["phosphate"]), .calcium: "calcium",
        .fluid: DisplayRepresentation(title: "fluid", synonyms: ["fluids"]),
    ]
}

struct LeftTodayIntent: AppIntent {
    static let title: LocalizedStringResource = "What is left today"
    static let description = IntentDescription("Says how much is left of your daily targets.")
    static let authenticationPolicy: IntentAuthenticationPolicy = .requiresAuthentication

    @Parameter(title: "Nutrient") var topic: LeftTopic?

    static var parameterSummary: some ParameterSummary { Summary("What is left today of \(\.$topic)") }

    @MainActor
    func perform() async throws -> some IntentResult & ProvidesDialog {
        let say = try await VoiceTalk.run("left", ["topic": topic?.rawValue ?? "all"], pick: { _, _ in "" }, confirm: { _ in false }, words: { _ in "" })
        return .result(dialog: "\(say)")
    }
}

enum WaterSize: String, AppEnum {
    case sip, glass, large = "large_glass", bottle

    static let typeDisplayRepresentation: TypeDisplayRepresentation = "Amount of water"
    static let caseDisplayRepresentations: [WaterSize: DisplayRepresentation] = [
        .glass: DisplayRepresentation(title: "a glass", subtitle: "8 fluid ounces", synonyms: ["a cup"]),
        .sip: DisplayRepresentation(title: "half a glass", subtitle: "4 fluid ounces", synonyms: ["half a cup", "a small glass"]),
        .large: DisplayRepresentation(title: "a large glass", subtitle: "12 fluid ounces", synonyms: ["a big glass"]),
        .bottle: DisplayRepresentation(title: "a bottle", subtitle: "16.9 fluid ounces"),
    ]
}

struct LogWaterIntent: AppIntent {
    static let title: LocalizedStringResource = "Log water"
    static let description = IntentDescription("Logs a glass or a bottle of water.")
    static let authenticationPolicy: IntentAuthenticationPolicy = .alwaysAllowed

    @Parameter(title: "Amount", requestValueDialog: "How much water?") var size: WaterSize

    static var parameterSummary: some ParameterSummary { Summary("Log \(\.$size) of water") }

    @MainActor
    func perform() async throws -> some IntentResult & ProvidesDialog {
        let say = try await VoiceTalk.run("water", ["item": size.rawValue], pick: { _, _ in "" }, confirm: { _ in false }, words: { _ in "" })
        return .result(dialog: "\(say)")
    }
}

enum BodyMeasure: String, AppEnum {
    case weight, pressure

    static let typeDisplayRepresentation: TypeDisplayRepresentation = "Reading"
    static let caseDisplayRepresentations: [BodyMeasure: DisplayRepresentation] = [.weight: "weight", .pressure: "blood pressure"]
}

struct LogMeasureIntent: AppIntent {
    static let title: LocalizedStringResource = "Log weight or blood pressure"
    static let description = IntentDescription("Logs your weight or a blood pressure reading, and says back the numbers.")
    static let authenticationPolicy: IntentAuthenticationPolicy = .alwaysAllowed

    @Parameter(title: "Reading") var kind: BodyMeasure
    @Parameter(title: "Numbers", description: "Such as: 181 pounds, or 120 over 80") var words: String?

    static var parameterSummary: some ParameterSummary { Summary("Log my \(\.$kind): \(\.$words)") }

    @MainActor
    func perform() async throws -> some IntentResult & ProvidesDialog {
        let said: String
        if let words, !words.isEmpty { said = words } else {
            said = try await $words.requestValue(kind == .weight ? "What is your weight?" : "What are the two numbers? Say it like 120 over 80.")
        }
        let say = try await VoiceTalk.run("measure", ["kind": kind.rawValue, "text": said],
            pick: { ask, names in try await $words.requestDisambiguation(among: names, dialog: "\(ask)") },
            confirm: { ask in try await $words.requestConfirmation(for: said, dialog: "\(ask)") },
            words: { ask in try await $words.requestValue("\(ask)") })
        return .result(dialog: "\(say)")
    }
}

struct AddToListIntent: AppIntent {
    static let title: LocalizedStringResource = "Add to the shopping list"
    static let description = IntentDescription("Adds one or more things to your shopping list.")
    static let authenticationPolicy: IntentAuthenticationPolicy = .alwaysAllowed

    @Parameter(title: "Items", requestValueDialog: "What should I add?") var words: String

    static var parameterSummary: some ParameterSummary { Summary("Add \(\.$words) to the shopping list") }

    @MainActor
    func perform() async throws -> some IntentResult & ProvidesDialog {
        let say = try await VoiceTalk.run("list", ["text": words], pick: { _, _ in "" }, confirm: { _ in false }, words: { _ in "" })
        return .result(dialog: "\(say)")
    }
}

struct UndoVoiceIntent: AppIntent {
    static let title: LocalizedStringResource = "Undo the last thing saved by voice"
    static let description = IntentDescription("Takes back the last thing saved by voice. It asks first.")
    static let authenticationPolicy: IntentAuthenticationPolicy = .requiresAuthentication

    /// Only for the question: an action asks yes or no through one of its parameters.
    @Parameter(title: "Entry") var entry: String?

    static var parameterSummary: some ParameterSummary { Summary("Undo the last thing saved by voice") }

    @MainActor
    func perform() async throws -> some IntentResult & ProvidesDialog {
        let say = try await VoiceTalk.run("undo", [:], pick: { _, _ in "" },
            confirm: { ask in try await $entry.requestConfirmation(for: "", dialog: "\(ask)") }, words: { _ in "" })
        return .result(dialog: "\(say)")
    }
}
