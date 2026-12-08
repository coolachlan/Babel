# iPhone share extension: handoff

**Goal (demo-level):** in Instagram, TikTok, Safari or Photos, tap **Share → Babel**, and the item
lands in Babel on the laptop. Babel does all the work (link previews, embedding, shelf
suggestions). The extension only forwards what was shared.

**You need:** a Mac with Xcode, a free Apple ID, and the demo iPhone with a USB cable.
The paid developer account is not needed. With a free account, the app expires 7 days after
you install it, so reinstall it from Xcode shortly before the demo.

**No Xcode yet?** [ios-shortcut.md](ios-shortcut.md) does the same job with an iOS Shortcut
that calls the same endpoint. It's a good way to check the network and the share code first.

---

## 0. Start here: context

**What Babel is.** A personal library for things you save across apps (reels, links, images,
notes), looked after by a mole librarian. You find things again by describing them vaguely,
e.g. "that purple fish shirt reel from last week". The core feature is a multimodal embedding
model (EmbeddingGemma 2) running locally: text and images go into one vector space. Search,
shelf suggestions, related items and project recommendations all use it. The top-level
[README](../README.md) covers the whole project.

**What already exists.** The whole app is a web app: a Python/FastAPI backend in `backend/`
and a React frontend in `frontend/`, both running on one laptop. Saving works from the web UI
(paste, drag and drop, or the Add button). **What's missing is saving from a phone**, which
is your piece. On the server side it's already built and tested:

* `run.py --lan` makes Babel reachable over Wi-Fi, protected by a share code.
* `POST /api/share` accepts whatever a share sheet hands over.

Your part is the iPhone side only.

**Where things live:**

| Path | What |
|------|------|
| `backend/babel/api.py` | All HTTP routes. `share()` is the endpoint you call. |
| `backend/babel/access.py` | Share-code check and LAN address detection |
| `backend/run.py` | Starts the server (`--lan` for phone mode, `--seed` for sample data) |
| `backend/tests/test_share.py` | Tests for the share endpoint and code check (`pytest -q` in `backend/`) |
| `ios/` *(you create this)* | The Xcode project: app + share extension |

**Rules of the road:**

* Treat `/api/share` and the share code as a fixed contract. If you need something
  different from the server (e.g. another field), add it in `api.py` together with a test
  in `test_share.py`. Don't change what existing fields mean.
* The extension never does any "smart" work: it sends what was shared and shows Babel's reply.

**Done means:**

* On the demo iPhone, **Share → Babel** appears for a Safari link, an Instagram/TikTok reel
  and a photo from Photos.
* After sharing, each one shows up in Babel's **Returns Cart** within a few seconds.
* A wrong code or an unreachable laptop gives a clear message, not a hang.

---

## 1. How the phone talks to Babel

Babel runs on a laptop. Start it in phone mode:

```
backend/.venv/Scripts/python backend/run.py --lan        (Windows)
backend/.venv/bin/python backend/run.py --lan            (Mac)
```

It prints something like:

```
  Babel is reachable from your phone (same Wi-Fi):
    http://192.168.1.23:8000
  Share code: k7mq-p2wx-9tnh
```

* Every request from the phone must send `Authorization: Bearer <share code>`.
  Without it, Babel answers **401**.
* The phone and the laptop must be on the same network (see section 4).
* It's plain `http`, not `https`. That's fine for a demo build (see the Info.plist notes).

### Running Babel on your own Mac (recommended while you build)

You don't need the demo laptop to develop. Run Babel on your Mac with the small stand-in
model, which skips the 1.5 GB download and runs fast without a GPU. You need Python 3.11+.

```
git clone https://github.com/coolachlan/Babel.git && cd Babel/backend
python3 -m venv .venv
.venv/bin/pip install torch torchvision
.venv/bin/pip install -r requirements.txt
.venv/bin/python run.py --seed                      # optional: sample library to look at
BABEL_EMBEDDER=fake .venv/bin/python run.py --lan
```

Search quality is worse with the stand-in model, but saving works exactly the same. Point the
phone at the address your Mac prints. If macOS asks whether Python may accept incoming network
connections, click **Allow**.

**Seeing what arrived:**

* With the web UI: install Node 20+, run `cd frontend && npm install && npm run build` once,
  then open http://localhost:8000 on the Mac and look in the **Returns Cart**.
* Without the UI: `curl "http://localhost:8000/api/items?status=cart&limit=5"`. Requests from
  the Mac itself don't need the share code.

**Keep the code fixed.** The share code is generated per machine (in `data/share-code.txt`).
To avoid rebuilding the app for each machine, set the same code everywhere, e.g.
`BABEL_SHARE_CODE=mole-demo-2026 … run.py --lan`. On the Windows demo laptop that's
`$env:BABEL_SHARE_CODE = "mole-demo-2026"` before starting. Pick your own code rather than
reusing this example.

---

## 2. The one endpoint you need: `POST /api/share`

Send a `multipart/form-data` request. Every field is optional, but send at least one:

| Field   | What to put in it |
|---------|-------------------|
| `url`   | A shared web link (Instagram/TikTok/YouTube/Safari) |
| `text`  | Shared plain text. If it contains a link (e.g. TikTok's "Check out this video https://…"), Babel saves the link. |
| `note`  | What the user typed in the share sheet ("why I saved this"). Optional. |
| `files` | One part per image, JPEG. Repeat the field name for several images. |
| `screenshot` | One image of what was on screen when sharing (e.g. the reel). It becomes the link's picture, tags and title when the site gives no preview (Instagram without a login). With no link, it's saved as a picture. An empty field is ignored. |
| `screen_text` | Text read off that screenshot (iOS Live Text). It's searchable with the link. |

**Images:** Babel reads JPEG, PNG and iPhone HEIC photos (HEIC needs `pillow-heif`, which is in
`requirements.txt`). Re-encoding with `UIImage(...).jpegData(compressionQuality: 0.85)` still
works, and keeps the extension safe on a Babel that's missing that package.

### Try it from a terminal before writing any Swift

```
curl -H "Authorization: Bearer k7mq-p2wx-9tnh" http://192.168.1.23:8000/api/health

curl -H "Authorization: Bearer k7mq-p2wx-9tnh" \
     -F "url=https://en.wikipedia.org/wiki/Embroidery" -F "note=for the zine" \
     http://192.168.1.23:8000/api/share

curl -H "Authorization: Bearer k7mq-p2wx-9tnh" \
     -F "files=@photo.jpg;type=image/jpeg" \
     http://192.168.1.23:8000/api/share
```

### Response (200)

```json
{
  "message": "Saved! It's waiting in the Returns Cart.",
  "saved": [
    {
      "item": { "id": "c3c4…", "kind": "link", "title": "Embroidery - Wikipedia",
                "source": "web", "thumb_url": "/media/thumbs/…webp", "…": "…" },
      "duplicate": false,
      "auto_shelved": [],
      "suggestions": [ { "shelf": { "id": "…", "name": "Crafts" }, "score": 1.8, "suggested": true } ]
    }
  ],
  "errors": []
}
```

Show **`message`** to the user. It's already written for a person. The possible messages are:

* "Saved! It's waiting in the Returns Cart."
* "Saved and shelved on Recipes."
* "Already in your library."
* "Babel couldn't save that."

The rest is there in case you want it.

Other status codes:

| Code | Meaning | What to show |
|------|---------|--------------|
| 401  | Wrong or missing share code | "Check the share code" |
| 400  | Nothing was sent | — |
| timeout / no connection | Not on the same network, or Babel isn't running | "Can't reach Babel. Is the laptop on the same Wi-Fi?" |

A link can take a few seconds, because Babel fetches the page preview. Use a timeout of about 60 s.

---

## 3. Xcode setup

1. **New project:** iOS → App (SwiftUI is fine). Name it `Babel`. The app itself can be one
   screen that says "Share things to Babel from any app".
2. **Add the extension:** File → New → Target → **Share Extension**. Name it `BabelShare`.
   Click "Activate" when asked.
3. **Signing:** in *Signing & Capabilities*, choose your Personal Team for **both** targets.
   If the bundle ID is taken, change it (e.g. `edu.yourname.babel`).
4. **The extension's Info.plist** (`BabelShare/Info.plist`):

   * Choose what the extension shows up for. Replace `NSExtensionActivationRule`
     (normally the string `TRUEPREDICATE`) with a dictionary:

     ```xml
     <key>NSExtensionActivationRule</key>
     <dict>
         <key>NSExtensionActivationSupportsWebURLWithMaxCount</key><integer>1</integer>
         <key>NSExtensionActivationSupportsImageWithMaxCount</key><integer>10</integer>
         <key>NSExtensionActivationSupportsText</key><true/>
     </dict>
     ```

   * Allow plain-`http` requests. This is fine for a demo build, but don't ship it:

     ```xml
     <key>NSAppTransportSecurity</key>
     <dict>
         <key>NSAllowsArbitraryLoads</key><true/>
     </dict>
     ```

   * Explain local network access (add this to the **app's** Info.plist too):

     ```xml
     <key>NSLocalNetworkUsageDescription</key>
     <string>Babel sends what you share to your library on your laptop.</string>
     ```

5. **Local network permission.** iOS asks once before an app can talk to devices on the Wi-Fi.
   The prompt may not show up properly from inside a share extension. If requests silently fail,
   add a "Test connection" button to the main app that calls `/api/health`. Tap it once and
   accept the prompt, then try sharing again.
6. **Run:** plug in the iPhone, select it as the run destination, and press Run.
   * The first time, the iPhone will refuse to open the app until you trust it: go to
     Settings → General → VPN & Device Management → your Apple ID → Trust.
   * The iPhone may also need **Developer Mode** turned on (Settings → Privacy & Security).

---

## 4. Network gotchas (most demo failures happen here)

* **Campus Wi-Fi usually blocks device-to-device traffic**, so the phone can't reach the
  laptop even on the same network. Two workarounds:
  * Use the **iPhone's Personal Hotspot**: the laptop joins the phone's hotspot. This usually
    works, but test it beforehand.
  * Use a home router.
* **The laptop's address changes** when it joins a different network. Run `run.py --lan`
  again and use the address it prints.
* **Windows firewall:** the first `--lan` start pops up "Allow Python to communicate…". Tick
  **Private networks** and allow. The Wi-Fi network should be set to *Private* in Windows.
* **Address and code in one place:** for the demo, hard-coding them in one Swift constant
  is fine. A nicer option is two text fields in the main app saved to a shared App Group,
  but that needs the App Groups capability, which free accounts may not offer.
* **Rehearse on the real setup.** Do one dry run with the actual demo laptop, on the actual
  network, a day or two before the demo. That confirms the address, the firewall and the
  local network permission. If you hard-code the address, bring the Mac so you can rebuild
  if the address changes.

---

## 5. Starting point for the extension (untested sketch)

This is a sketch, not tested code: it was written without a Mac, so expect to fix small
compile errors. It replaces the body of the template's `ShareViewController.swift`. The
template's compose sheet already has a text box; whatever the user types there becomes `note`.

```swift
import UIKit
import Social
import UniformTypeIdentifiers

// Printed by `run.py --lan` on the laptop.
let BABEL_URL = "http://192.168.1.23:8000"
let SHARE_CODE = "k7mq-p2wx-9tnh"

struct Shared {
    var url: String?
    var text: String?
    var images: [Data] = []
}

class ShareViewController: SLComposeServiceViewController {

    override func isContentValid() -> Bool { true }

    override func didSelectPost() {
        let note = contentText
        Task {
            let shared = await collectShared()
            let message = await send(shared, note: note)
            print("Babel:", message)
            extensionContext?.completeRequest(returningItems: [], completionHandler: nil)
        }
    }

    override func configurationItems() -> [Any]! { [] }

    // Pull the link / text / images out of whatever the other app shared.
    func collectShared() async -> Shared {
        var out = Shared()
        let items = extensionContext?.inputItems as? [NSExtensionItem] ?? []
        for provider in items.flatMap({ $0.attachments ?? [] }) {
            if provider.hasItemConformingToTypeIdentifier(UTType.image.identifier) {
                let item = try? await provider.loadItem(forTypeIdentifier: UTType.image.identifier)
                var raw: Data?
                if let fileURL = item as? URL { raw = try? Data(contentsOf: fileURL) }
                else if let image = item as? UIImage { raw = image.jpegData(compressionQuality: 0.85) }
                else if let data = item as? Data { raw = data }
                // Re-encode as JPEG so HEIC photos work.
                if let raw, let jpeg = UIImage(data: raw)?.jpegData(compressionQuality: 0.85) {
                    out.images.append(jpeg)
                }
            } else if provider.hasItemConformingToTypeIdentifier(UTType.url.identifier) {
                if let url = try? await provider.loadItem(forTypeIdentifier: UTType.url.identifier) as? URL,
                   !url.isFileURL {
                    out.url = url.absoluteString
                }
            } else if provider.hasItemConformingToTypeIdentifier(UTType.plainText.identifier) {
                if let text = try? await provider.loadItem(forTypeIdentifier: UTType.plainText.identifier) as? String {
                    out.text = text
                }
            }
        }
        return out
    }

    // POST everything to /api/share as multipart/form-data; returns a message for the user.
    func send(_ shared: Shared, note: String?) async -> String {
        var request = URLRequest(url: URL(string: BABEL_URL + "/api/share")!)
        request.httpMethod = "POST"
        request.timeoutInterval = 60
        let boundary = "babel-\(UUID().uuidString)"
        request.setValue("multipart/form-data; boundary=\(boundary)", forHTTPHeaderField: "Content-Type")
        request.setValue("Bearer \(SHARE_CODE)", forHTTPHeaderField: "Authorization")

        var body = Data()
        func add(_ string: String) { body.append(string.data(using: .utf8)!) }
        func field(_ name: String, _ value: String?) {
            guard let value, !value.isEmpty else { return }
            add("--\(boundary)\r\nContent-Disposition: form-data; name=\"\(name)\"\r\n\r\n\(value)\r\n")
        }
        field("url", shared.url)
        field("text", shared.text)
        field("note", note)
        for (i, jpeg) in shared.images.enumerated() {
            add("--\(boundary)\r\nContent-Disposition: form-data; name=\"files\"; filename=\"shared-\(i).jpg\"\r\n")
            add("Content-Type: image/jpeg\r\n\r\n")
            body.append(jpeg)
            add("\r\n")
        }
        add("--\(boundary)--\r\n")

        do {
            let (data, response) = try await URLSession.shared.upload(for: request, from: body)
            let status = (response as? HTTPURLResponse)?.statusCode ?? 0
            if status == 401 { return "Check the share code" }
            let json = try? JSONSerialization.jsonObject(with: data) as? [String: Any]
            return json?["message"] as? String ?? "Babel answered \(status)"
        } catch {
            return "Can't reach Babel. Is the laptop on the same Wi-Fi?"
        }
    }
}
```

**Nice-to-have if there's time:** show `message` to the user before the sheet closes, e.g. an
alert or a small custom view. Doing that reliably is easier with a plain `UIViewController`
than with the template's compose sheet.

---

## 6. Demo checklist

- [ ] Laptop and iPhone on the same network (hotspot or home Wi-Fi, not campus Wi-Fi)
- [ ] `run.py --lan` running. Address and share code match what's in the app.
- [ ] App installed within the last 7 days
- [ ] Local network permission accepted on the phone
- [ ] Test once with a link (Safari), a reel (Instagram) and a photo (Photos). Each should
      appear in Babel's **Returns Cart** within a few seconds.

Keep the Xcode project in an `ios/` folder of this repo. Add `xcuserdata/` and `DerivedData/`
to `.gitignore`.
