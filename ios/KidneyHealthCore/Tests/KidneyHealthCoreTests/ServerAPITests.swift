// Design note 39 §5.4: the app carries only the gateway requests on its allow-list, to the paired server, and tells the two kinds of
// token apart from GET /push/v1/about.
import Foundation
import XCTest
@testable import KidneyHealthCore

final class ServerAPITests: XCTestCase {
    func testOnlyRoutesOnTheListAreCarried() {
        XCTAssertNotNil(ServerAPI.route(method: "GET", path: "/push/v1/about"))
        XCTAssertNotNil(ServerAPI.route(method: "POST", path: "/push/v1/api/foods/barcode"))
        XCTAssertNotNil(ServerAPI.route(method: "POST", path: "/push/v1/api/ai/read-lab-report-text?dry_run=true"))
        // the front of a pack is the label route with a side (design note 45); the plate route takes no side
        XCTAssertNotNil(ServerAPI.route(method: "POST", path: "/push/v1/api/vision/label?side=front&dry_run=true"))
        XCTAssertNil(ServerAPI.route(method: "POST", path: "/push/v1/api/vision/plate?side=front"))
        // the open scale panel asks for the live weight, and names the scale when there are several (owner, 2026-12-17:
        // "now my phone says scale could not be reached": these were refused here, so the server's scale never answered)
        XCTAssertNotNil(ServerAPI.route(method: "GET", path: "/push/v1/api/scale?live=true"))
        XCTAssertNotNil(ServerAPI.route(method: "GET", path: "/push/v1/api/scale?live=true&scale=2"))
        for action in ["claim", "release", "tare"] {
            XCTAssertNotNil(ServerAPI.route(method: "POST", path: "/push/v1/api/scale/\(action)?scale=2"))
        }
        XCTAssertNil(ServerAPI.route(method: "GET", path: "/push/v1/api/scale?url=http://x"))
        let search = ServerAPI.route(method: "GET", path: "/push/v1/api/foods/usda/search?q=white%20rice")
        XCTAssertEqual(search?.query.first?.value, "white%20rice") // kept as the page encoded it
        for (method, path) in [
            ("GET", "/push/v1/api/me/tokens"), ("POST", "/push/v1/api/me/ai/provider"), ("PUT", "/push/v1/api/me/ai/provider"),
            ("GET", "/push/v1/api/admin/users"), ("POST", "/push/v1/api/auth/login"), ("GET", "/push/v1/api/export.zip"),
            ("DELETE", "/push/v1/api/ai/consent/1"), ("POST", "/push/v1/api/me/import"), ("GET", "/push/v1/api/log"),
            ("DELETE", "/push/v1/about"), ("GET", "/api/ai/status"), ("GET", "https://evil.example/push/v1/about"),
            ("GET", "//evil.example/push/v1/about"), ("GET", "/push/v1/api/ai/../admin/users"), ("GET", "/push/v1/about/"),
            ("GET", "/push/v1/%61bout"), ("GET", "/push/v1/about#x"), ("GET", "/push/v1/about?x=1"),
            ("GET", "/push/v1/api/foods/usda/search?q=a&q=b"), ("POST", "/push/v1/api/ai/parse-meal?debug=1"),
            ("get", "/push/v1/about"),
        ] {
            XCTAssertNil(ServerAPI.route(method: method, path: path), "\(method) \(path)")
        }
        // sync both ways (note 39 steps 6 and 7): the feed with its cursor, the phone's changes, and match
        let feed = ServerAPI.route(method: "GET", path: "/push/v1/changes?after=120&limit=500")
        XCTAssertEqual(feed?.query.map(\.name), ["after", "limit"])
        XCTAssertNotNil(ServerAPI.route(method: "GET", path: "/push/v1/changes"))
        XCTAssertNotNil(ServerAPI.route(method: "POST", path: "/push/v1/changes"))
        XCTAssertNotNil(ServerAPI.route(method: "POST", path: "/push/v1/match"))
        for (method, path) in [
            ("GET", "/push/v1/changes?after=1&since=2"), ("DELETE", "/push/v1/changes"), ("PUT", "/push/v1/changes"),
            ("GET", "/push/v1/match"), ("POST", "/push/v1/match?after=1"), ("GET", "/push/v1/changes?after=1&after=2"),
            ("GET", "/push/v1/changes/"), ("POST", "/push/v1/api/changes"),
        ] {
            XCTAssertNil(ServerAPI.route(method: method, path: path), "\(method) \(path)")
        }
        XCTAssertTrue(ServerAPI.route(method: "POST", path: "/push/v1/changes")!.route.allows(["changes": []]))
        // step 8: the profile, settings and food preferences; a food by its id, digits only
        XCTAssertNotNil(ServerAPI.route(method: "GET", path: "/push/v1/api/profile"))
        XCTAssertNotNil(ServerAPI.route(method: "PUT", path: "/push/v1/api/profile"))
        XCTAssertNotNil(ServerAPI.route(method: "GET", path: "/push/v1/api/me/settings"))
        XCTAssertNotNil(ServerAPI.route(method: "PUT", path: "/push/v1/api/guidance/preferences/42"))
        XCTAssertNotNil(ServerAPI.route(method: "DELETE", path: "/push/v1/api/guidance/preferences/42"))
        XCTAssertNotNil(ServerAPI.route(method: "GET", path: "/push/v1/api/foods/7"))
        XCTAssertNotNil(ServerAPI.route(method: "GET", path: "/push/v1/api/foods/checks"))
        XCTAssertNotNil(ServerAPI.route(method: "PUT", path: "/push/v1/api/foods/checks/00049000028911"))
        XCTAssertEqual(ServerAPI.route(method: "GET", path: "/push/v1/api/foods?q=rice&source=builtin&limit=25")?.query.map(\.name), ["q", "source", "limit"])
        let settings = ServerAPI.route(method: "PATCH", path: "/push/v1/api/me/settings")!.route
        XCTAssertTrue(settings.allows(["body.bp_goal": ["systolic": 130]]))
        XCTAssertFalse(settings.allows(["ui.theme": "dark"]))
        XCTAssertFalse(settings.allows(["ai": [:]]))
        for (method, path) in [
            ("PUT", "/push/v1/api/foods/7"), ("PUT", "/push/v1/api/foods/checks/x"), ("DELETE", "/push/v1/api/foods/7"), ("POST", "/push/v1/api/foods"),
            ("GET", "/push/v1/api/foods/usda"), ("GET", "/push/v1/api/foods/7/copy"), ("GET", "/push/v1/api/foods/-1"),
            ("PUT", "/push/v1/api/guidance/preferences/x"), ("PUT", "/push/v1/api/guidance/preferences/"),
            ("PUT", "/push/v1/api/guidance/preferences/1/2"), ("GET", "/push/v1/api/profile/suggested-targets"),
            ("PATCH", "/push/v1/api/profile"), ("GET", "/push/v1/api/foods/1234567890123456789"),
        ] {
            XCTAssertNil(ServerAPI.route(method: method, path: path), "\(method) \(path)")
        }
        // step 9: recipe pages, Instacart and the list app; never the list app's set-up, and pasted text stays on the phone
        XCTAssertNotNil(ServerAPI.route(method: "POST", path: "/push/v1/api/recipe-import/page"))
        XCTAssertNotNil(ServerAPI.route(method: "POST", path: "/push/v1/api/instacart/send"))
        XCTAssertNotNil(ServerAPI.route(method: "GET", path: "/push/v1/api/list-sync"))
        for (method, path) in [
            ("PUT", "/push/v1/api/list-sync"), ("DELETE", "/push/v1/api/list-sync"), ("POST", "/push/v1/api/list-sync/test"),
            ("POST", "/push/v1/api/recipe-import/text"), ("GET", "/push/v1/api/instacart?x=1"),
        ] {
            XCTAssertNil(ServerAPI.route(method: method, path: path), "\(method) \(path)")
        }
        // the pantry is the server's while paired: item ids are digits; Grocy and Tandoor are used but never set up from here
        XCTAssertNotNil(ServerAPI.route(method: "PUT", path: "/push/v1/api/pantry/12"))
        XCTAssertNotNil(ServerAPI.route(method: "POST", path: "/push/v1/api/pantry/use"))
        XCTAssertEqual(ServerAPI.route(method: "GET", path: "/push/v1/api/pantry/photos?ids=ab,cd")?.query.map(\.name), ["ids"])
        XCTAssertNotNil(ServerAPI.route(method: "PUT", path: "/push/v1/api/pantry/12/photo"))
        XCTAssertNil(ServerAPI.route(method: "PUT", path: "/push/v1/api/pantry/x/photo"))
        XCTAssertNotNil(ServerAPI.route(method: "POST", path: "/push/v1/api/pantry/links/grocy/import"))
        // batches, preps and pots are the server's too: every id is digits
        XCTAssertNotNil(ServerAPI.route(method: "POST", path: "/push/v1/api/batches/3/serve"))
        XCTAssertNotNil(ServerAPI.route(method: "POST", path: "/push/v1/api/preps/3/eat"))
        XCTAssertEqual(ServerAPI.route(method: "PUT", path: "/push/v1/api/cooks/3/items/14")?.route.path, "/push/v1/api/cooks/3/items/14")
        XCTAssertNil(ServerAPI.route(method: "PUT", path: "/push/v1/api/cooks/3/items/x"))
        XCTAssertNil(ServerAPI.route(method: "POST", path: "/push/v1/api/cooks/x/finish"))
        // and shopping lists
        XCTAssertEqual(ServerAPI.route(method: "PATCH", path: "/push/v1/api/shopping-lists/3/items/14")?.route.path, "/push/v1/api/shopping-lists/3/items/14")
        XCTAssertEqual(ServerAPI.route(method: "GET", path: "/push/v1/api/shopping-lists/suggest?q=mi")?.route.path, "/push/v1/api/shopping-lists/suggest")
        XCTAssertNil(ServerAPI.route(method: "PATCH", path: "/push/v1/api/shopping-lists/3/items/-1"))
        // report a problem or suggest something: the person's own side; an item id is digits; never the admin's routes
        XCTAssertNotNil(ServerAPI.route(method: "POST", path: "/push/v1/api/feedback"))
        XCTAssertNotNil(ServerAPI.route(method: "POST", path: "/push/v1/api/feedback/12/vote"))
        XCTAssertNil(ServerAPI.route(method: "POST", path: "/push/v1/api/feedback/x/vote"))
        XCTAssertNotNil(ServerAPI.route(method: "POST", path: "/push/v1/api/feedback/12/screenshots"))
        XCTAssertNil(ServerAPI.route(method: "PATCH", path: "/push/v1/api/admin/feedback/12"))
        for (method, path) in [
            ("PUT", "/push/v1/api/pantry/links/grocy"), ("DELETE", "/push/v1/api/pantry/links/tandoor"),
            ("PUT", "/push/v1/api/pantry/x"), ("POST", "/push/v1/api/pantry/links/other/test"),
        ] {
            XCTAssertNil(ServerAPI.route(method: method, path: path), "\(method) \(path)")
        }
        // the Care team's notes and suggestions for the person: ids are digits; never sharing itself, never writing a note
        XCTAssertEqual(ServerAPI.route(method: "GET", path: "/push/v1/api/me/notes?before=12&limit=50")?.query.map(\.name), ["before", "limit"])
        XCTAssertNotNil(ServerAPI.route(method: "POST", path: "/push/v1/api/me/notes/12/read"))
        XCTAssertNotNil(ServerAPI.route(method: "DELETE", path: "/push/v1/api/me/notes/12"))
        XCTAssertNotNil(ServerAPI.route(method: "POST", path: "/push/v1/api/me/notes/12/replies"))
        XCTAssertNotNil(ServerAPI.route(method: "PUT", path: "/push/v1/api/me/notes/12/replies/13"))
        XCTAssertNotNil(ServerAPI.route(method: "DELETE", path: "/push/v1/api/me/notes/12/replies/13"))
        XCTAssertNotNil(ServerAPI.route(method: "GET", path: "/push/v1/api/me/suggestions"))
        XCTAssertNotNil(ServerAPI.route(method: "POST", path: "/push/v1/api/me/suggestions/3/accept"))
        XCTAssertNotNil(ServerAPI.route(method: "POST", path: "/push/v1/api/me/suggestions/3/decline"))
        for (method, path) in [
            ("GET", "/push/v1/api/me/notes?q=x"), ("POST", "/push/v1/api/me/notes/x/read"), ("PUT", "/push/v1/api/me/notes/12"),
            ("POST", "/push/v1/api/me/notes"), ("DELETE", "/push/v1/api/me/notes/12/read"), ("GET", "/push/v1/api/me/shares"),
            ("POST", "/push/v1/api/me/notes/12/replies/13"), ("PUT", "/push/v1/api/me/notes/12/replies/x"), ("GET", "/push/v1/api/me/notes/alerts"),
            ("PUT", "/push/v1/api/me/notes/alerts"), ("POST", "/push/v1/api/shared/1/notes/2/replies/3/read"),
            ("GET", "/push/v1/api/shared"), ("POST", "/push/v1/api/shared/1/notes"), ("POST", "/push/v1/api/me/suggestions/3"),
            ("POST", "/push/v1/api/me/suggestions/-3/accept"), ("GET", "/push/v1/api/me/suggestions/3/accept"),
        ] {
            XCTAssertNil(ServerAPI.route(method: method, path: path), "\(method) \(path)")
        }
        XCTAssertEqual(ServerAPI.routes.filter(\.photo).map(\.path),
                       ["/push/v1/api/ai/read-lab-report", "/push/v1/api/vision/label", "/push/v1/api/vision/plate", "/push/v1/api/vision/recipe",
                        "/push/v1/api/vision/menu", "/push/v1/api/vision/pantry", "/push/v1/api/vision/receipt"])
        // recipes from the person's recipe app: a Mealie slug or a number; never a link's set-up, never anything but these four apps
        XCTAssertNotNil(ServerAPI.route(method: "GET", path: "/push/v1/api/recipe-apps"))
        XCTAssertEqual(ServerAPI.route(method: "GET", path: "/push/v1/api/recipe-apps/mealie/recipes?q=rice")?.query.map(\.name), ["q"])
        XCTAssertNotNil(ServerAPI.route(method: "GET", path: "/push/v1/api/recipe-apps/mealie/recipes/chicken-and-rice"))
        XCTAssertNotNil(ServerAPI.route(method: "GET", path: "/push/v1/api/recipe-apps/tandoor/recipes/12"))
        for (method, path) in [
            ("GET", "/push/v1/api/recipe-apps/paprika/recipes"), ("GET", "/push/v1/api/recipe-apps/mealie/recipes/bad.slug"),
            ("GET", "/push/v1/api/recipe-apps/mealie/recipes/" + String(repeating: "a", count: 101)),
            ("POST", "/push/v1/api/recipe-apps/mealie/recipes"), ("GET", "/push/v1/api/recipe-apps/mealie/recipes?search=x"),
            ("GET", "/push/v1/api/recipe-apps/mealie/recipes/a/b"),
        ] {
            XCTAssertNil(ServerAPI.route(method: method, path: path), "\(method) \(path)")
        }
        // a settings route takes only its own keys
        let consent = ServerAPI.route(method: "PATCH", path: "/push/v1/api/me/settings")!.route
        XCTAssertTrue(consent.allows(["food.off_consent": true]))
        XCTAssertFalse(consent.allows(["food.off_consent": true, "auth.two_step": false]))
        XCTAssertFalse(consent.allows([:]))
        let ai = ServerAPI.route(method: "PATCH", path: "/push/v1/api/me/ai")!.route
        XCTAssertTrue(ai.allows(["opt_in": true]))
        XCTAssertFalse(ai.allows(["provider": "own"]))
        XCTAssertTrue(ServerAPI.route(method: "POST", path: "/push/v1/api/ai/chat")!.route.allows(["messages": []]))
        // no route that needs the password, holds keys or tokens, or is an admin's
        for route in ServerAPI.routes {
            for word in ["/admin", "/auth", "/tokens", "/sessions", "/provider", "/me/import", "/export", "/keys"] {
                XCTAssertFalse(route.path.contains(word), route.path)
            }
        }
    }

    func testTheURLIsOnThePairedServerOnly() {
        let about = ServerAPI.url("https://kidney.example.org/", route: ServerAPI.about)
        XCTAssertEqual(about?.absoluteString, "https://kidney.example.org/push/v1/about")
        let found = ServerAPI.route(method: "GET", path: "/push/v1/api/foods/usda/search?q=rice")!
        XCTAssertEqual(ServerAPI.url("https://example.org:8443/kidney", route: found.route, query: found.query)?.absoluteString,
                       "https://example.org:8443/kidney/push/v1/api/foods/usda/search?q=rice")
        let plus = ServerAPI.route(method: "GET", path: "/push/v1/api/foods/usda/search?q=a%2Bb%20c")!
        XCTAssertEqual(ServerAPI.url("https://kidney.example.org", route: plus.route, query: plus.query)?.absoluteString,
                       "https://kidney.example.org/push/v1/api/foods/usda/search?q=a%2Bb%20c")
        XCTAssertNil(ServerAPI.url("http://kidney.example.org", route: ServerAPI.about))
        // a row's id goes in the address (owner, 2026-12-22: "item_id: Input should be a valid integer" on every pantry save)
        for (method, path) in [("PUT", "/push/v1/api/pantry/12"), ("DELETE", "/push/v1/api/me/notes/7"), ("GET", "/push/v1/api/foods/396"),
                               ("GET", "/push/v1/api/recipe-apps/mealie/recipes/chicken-and-rice")] {
            let row = ServerAPI.route(method: method, path: path)!
            XCTAssertEqual(ServerAPI.url("https://kidney.example.org", route: row.route, query: row.query)?.absoluteString, "https://kidney.example.org" + path)
        }
        for path in ["ai/next-meal", "ai/parse-meal", "ai/recipes", "ai/chat", "vision/menu"] {
            XCTAssertNotNil(ServerAPI.route(method: "POST", path: "/push/v1/api/\(path)?ai=cloud&dry_run=true"), path)
        }
    }

    func testTheTokenKindComesFromAbout() async {
        XCTAssertEqual(ServerAPI.tokenKind(HTTPReply(status: 200, body: Data(#"{"account": "a1", "api_version": 1}"#.utf8))), .bothWays)
        XCTAssertEqual(ServerAPI.tokenKind(HTTPReply(status: 401)), .addOnly)
        XCTAssertEqual(ServerAPI.tokenKind(HTTPReply(status: 404)), .oldServer)
        XCTAssertEqual(ServerAPI.tokenKind(HTTPReply(status: 200, body: Data("<html>".utf8))), .unknown)
        XCTAssertEqual(ServerAPI.tokenKind(nil), .unknown)
        XCTAssertNil(ServerAPI.text(.unknown))
        XCTAssertTrue(ServerAPI.text(.addOnly)!.contains("both ways"))
        let fake = FakeTransport([.success(HTTPReply(status: 401))])
        let reply = try? await fake.get(ServerAPI.url("https://kidney.example.org", route: ServerAPI.about)!, token: "khd_x")
        XCTAssertEqual(ServerAPI.tokenKind(reply), .addOnly)
        XCTAssertEqual(fake.checked.first?.url.path, "/push/v1/about")
    }
}
