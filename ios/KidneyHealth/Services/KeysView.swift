// Settings → This device → Apple Health and server → Keys and services (design note 38, step 2, §5.3).
// Each service is off until the person turns it on, says which host it talks to and what it sends, and a key is never shown again.
import KidneyHealthCore
import SwiftUI

struct KeysView: View {
    @ObservedObject private var services = FoodServices.shared
    @ObservedObject private var pairing = SyncModel.shared
    @State private var key = ""
    @State private var keyMessage: String?
    @State private var testing = false
    @ObservedObject private var own = OwnAI.shared
    @State private var ownProvider: OwnAIProvider = .openai
    @State private var ownModel = ""
    @State private var ownKey = ""
    @State private var ownAddress = ""
    @State private var ownRemoving = false
    @State private var ownMessage: String?
    @State private var ownTesting = false
    @ObservedObject private var devices = Devices.shared
    @State private var deviceIDs: [DeviceCompany: String] = [:]
    @State private var deviceSecrets: [DeviceCompany: String] = [:]
    @State private var deviceMessages: [DeviceCompany: String] = [:]

    var body: some View {
        Form {
            Section {
                // Design note 39 §7: with a token both ways, lookups go through the server, with its keys; no key crosses.
                Text(pairing.hasToken && pairing.tokenKind == .bothWays
                     ? "Using your server's food services while it can be reached. The keys below are used only when it cannot be."
                     : "Using this iPhone's keys.")
                Text("The app's own food list works with nothing turned on. These services find more foods. Each one is off until you turn it on, and sends only the words you type or the barcode you scan, never anything about you. Foods you look up are saved, so they work offline afterwards.")
            }

            Section {
                Toggle("Search USDA FoodData Central", isOn: Binding(get: { services.usdaOn }, set: { services.setOn(.usda, $0) }))
                SecureField(services.hasUsdaKey ? "A key is saved" : "Paste your key from api.data.gov", text: $key)
                    .textInputAutocapitalization(.never)
                    .autocorrectionDisabled()
                Button(services.hasUsdaKey ? "Replace the key" : "Save the key") {
                    keyMessage = services.saveUsdaKey(key) ?? "Saved. The key is kept on this iPhone only and is not shown again."
                    key = ""
                }
                .disabled(key.isEmpty)
                if services.hasUsdaKey {
                    Button(testing ? "Testing…" : "Test the key") {
                        testing = true
                        Task {
                            keyMessage = await services.testUsda()
                            testing = false
                        }
                    }
                    .disabled(testing || !services.usdaOn)
                    Button("Remove the key", role: .destructive) {
                        services.removeUsdaKey()
                        keyMessage = "The key was removed from this iPhone."
                    }
                }
                if let keyMessage {
                    Text(keyMessage)
                }
            } header: {
                Text("USDA FoodData Central")
            } footer: {
                Text("Talks to api.nal.usda.gov. A free key from api.data.gov allows about 1,000 lookups an hour. USDA FoodData Central data is public domain (CC0).")
            }

            Section {
                Toggle("Look up barcodes on Open Food Facts", isOn: Binding(get: { services.offOn }, set: { services.setOn(.openFoodFacts, $0) }))
            } header: {
                Text("Open Food Facts")
            } footer: {
                Text("Talks to world.openfoodfacts.org and sends only the barcode. No key is needed. Product data © Open Food Facts contributors, ODbL. It is written by volunteers, so check it against the package.")
            }
            Section {
                Text(own.ready
                     ? "Using \(ownUsing). Your server's AI is used first when this device is paired with one both ways."
                     : "Add your own AI to use Ask and the other AI features with no server: a key from an AI company, or the address of an AI you run. Your server's AI is used first when this device is paired with one both ways.")
                Picker("Provider", selection: $ownProvider) {
                    ForEach(OwnAIProvider.allCases) { provider in
                        Text(provider.label).tag(provider)
                    }
                }
                .onChange(of: ownProvider) { _, provider in
                    if provider != own.provider { ownModel = provider.defaultModel ?? "" }
                }
                if ownProvider == .custom {
                    TextField("Address, like 192.168.1.20:11434", text: $ownAddress)
                        .textInputAutocapitalization(.never)
                        .autocorrectionDisabled()
                        .keyboardType(.URL)
                }
                TextField(ownProvider == .custom ? "Model, as your AI names it" : "Model, as \(ownProvider.label) names it", text: $ownModel)
                    .textInputAutocapitalization(.never)
                    .autocorrectionDisabled()
                SecureField(ownKeySaved ? "A key is saved" : ownProvider == .custom ? "Key, if your AI needs one" : "Paste your key", text: $ownKey)
                    .textInputAutocapitalization(.never)
                    .autocorrectionDisabled()
                Button("Save") {
                    ownMessage = own.save(provider: ownProvider, model: ownModel, key: ownKey, address: ownAddress)
                        ?? (own.hasKey ? "Saved. The key is kept on this device only and is not shown again." : "Saved.")
                    ownKey = ""
                }
                .disabled(ownModel.isEmpty || (ownProvider == .custom ? ownAddress.isEmpty : ownKey.isEmpty && !ownKeySaved))
                if own.ready {
                    Button(ownTesting ? "Testing…" : "Test it") {
                        ownTesting = true
                        Task {
                            ownMessage = await own.test()
                            ownTesting = false
                        }
                    }
                    .disabled(ownTesting)
                    Toggle("Also send meal and label photos to this AI", isOn: Binding(get: { own.photosOn }, set: { own.setPhotos($0) }))
                    Button("Remove your own AI", role: .destructive) { ownRemoving = true }
                        .confirmationDialog("Remove your own AI from this device?", isPresented: $ownRemoving, titleVisibility: .visible) {
                            Button("Remove", role: .destructive) {
                                own.remove()
                                ownMessage = "Your own AI was removed from this device."
                            }
                        }
                }
                if let ownMessage {
                    Text(ownMessage)
                }
            } header: {
                Text("Your own AI")
            } footer: {
                Text("Talks only to \(ownProvider.host ?? "the address you type"). It is used for Ask, describing a meal, meal ideas and recipes, and for photos of a meal or a label only if you turn that on. Ask sends your questions and what it looks up in your log. Lab reports, and anything with your name or date of birth, are never sent to it. They stay on this device or your own server.\(ownProvider == .custom ? " An address outside your home network must start with https://. An AI at home needs room for about 16,000 tokens to answer in Ask." : "") Turn AI features on in Settings → AI features in the app. \(ownProvider.policy)")
            }
            .onAppear {
                if let saved = own.provider {
                    ownProvider = saved
                    ownModel = own.model
                    ownAddress = own.typedAddress
                } else if ownModel.isEmpty {
                    ownModel = ownProvider.defaultModel ?? ""
                }
            }
            ForEach(DeviceCompany.allCases, id: \.self) { company in
                deviceSection(company)
            }
        }
        .navigationTitle("Keys and services")
    }

    private var ownKeySaved: Bool { own.keepsKey(provider: ownProvider, address: ownAddress) }

    private var ownUsing: String {
        own.provider == .custom ? "your own AI at \(own.status()["host"] as? String ?? "the address you typed")"
            : "\(own.provider?.label ?? "your provider") with your own key"
    }

    /// Withings and Whoop on this iPhone with the person's own developer app (owner, 2026-11-26). The secret is kept in the
    /// Keychain on this iPhone only and never shown again; the page never sees it.
    @ViewBuilder
    private func deviceSection(_ company: DeviceCompany) -> some View {
        Section {
            Text(devices.apps.contains(company)
                 ? "Your \(company.name) developer app is saved. Connect \(company.name) in the app's Settings → Withings and Whoop."
                 : "To connect \(company.name) without a server, make a free developer app at \(company == .withings ? "developer.withings.com" : "developer.whoop.com") and paste its client ID and secret here.")
            TextField("Client ID", text: Binding(get: { deviceIDs[company] ?? "" }, set: { deviceIDs[company] = $0 }))
                .textInputAutocapitalization(.never)
                .autocorrectionDisabled()
            SecureField(devices.apps.contains(company) ? "A secret is saved" : "Client secret",
                        text: Binding(get: { deviceSecrets[company] ?? "" }, set: { deviceSecrets[company] = $0 }))
                .textInputAutocapitalization(.never)
                .autocorrectionDisabled()
            Button(devices.apps.contains(company) ? "Replace" : "Save") {
                deviceMessages[company] = devices.saveApp(company, clientID: deviceIDs[company] ?? "", secret: deviceSecrets[company] ?? "")
                    ?? "Saved. The secret is kept on this iPhone only and is not shown again."
                deviceIDs[company] = ""
                deviceSecrets[company] = ""
            }
            .disabled((deviceIDs[company] ?? "").isEmpty || (deviceSecrets[company] ?? "").isEmpty)
            if devices.apps.contains(company) {
                Button("Remove the \(company.name) app", role: .destructive) {
                    Task {
                        await devices.removeApp(company)
                        deviceMessages[company] = "The \(company.name) app and its sign-in were removed from this iPhone. Readings already in your log stay."
                    }
                }
            }
            if let message = deviceMessages[company] {
                Text(message)
            }
        } header: {
            Text("Your own \(company.name) app")
        } footer: {
            Text("In the developer portal, enter \(DeviceLinks.relayURL) as the callback address, also called the redirect address. That page only sends the sign-in back to this app and keeps nothing. The app talks only to \(company.apiHost) and only reads. If your server has \(company.name) set up, the app uses your server instead while this iPhone can reach it.")
        }
    }
}
