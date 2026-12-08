# Save to Babel from an iPhone with a Shortcut

This is the no-Xcode way to save from a phone. A Shortcut in the share sheet sends what you
shared to Babel's `POST /api/share`. That's the same endpoint the planned share extension uses
([ios-share-extension.md](ios-share-extension.md)). You don't need a developer account, and the
Shortcut doesn't expire.

In any app: **Share → Save to Babel**, type why you're saving it, and the item lands in the
**Returns Cart** on the laptop. Building it on the phone takes about 15 minutes.

## 1. Start Babel in phone mode

On the laptop, from the repo root:

```
backend/.venv/bin/python backend/run.py --lan          (Mac)
backend/.venv/Scripts/python backend/run.py --lan      (Windows)
```

It prints the address and the share code:

```
  Babel is reachable from your phone (same Wi-Fi):
    http://192.168.1.23:8000
  Share code: k7mq-p2wx-9tnh
```

The code stays the same on this laptop (it's kept in `data/share-code.txt`). The address
changes whenever the laptop joins a different network.

**Check that the phone can reach the laptop.** On the iPhone, open Safari and go to
`http://<address>:8000/api/health`.

* **A short message saying Babel needs the share code:** the network works.
* **The page never loads:** the network blocks phone-to-laptop traffic, as most campus Wi-Fi
  does. Turn on the iPhone's **Personal Hotspot** and join it from the laptop. Then restart
  `run.py --lan` and use the new address it prints (usually `172.20.10.x`).

## 2. Build "Save to Babel" (links and text)

1. In the Shortcuts app, tap **+** and name the shortcut **Save to Babel**.
2. Open the shortcut's details (the ⓘ button) and turn on **Show in Share Sheet**.
3. A "Receive … input from Share Sheet" line appears at the top. Tap the input types and keep
   only **URLs** and **Text**.
4. Optional: set "If there's no input" to **Get Clipboard**. Then, if the share sheet acts up,
   you can copy a link and run the shortcut from the Shortcuts app.

Then add these actions in order. Search for each one by name.

| # | Action | Set it to |
|---|--------|-----------|
| 1 | **Ask for Input** | Text, prompt `Why are you saving this?` |
| 2 | **Adjust Date** | **Subtract** `2` **minutes** from **Current Date** |
| 3 | **Find Photos** | See below. This picks up the screenshot you just took. |
| 4 | **Get Contents of URL** | See below |
| 5 | **Get Dictionary Value** | Get **Value** for `message` in **Contents of URL** |
| 6 | **If** | **Dictionary Value** · has any value |
| 7 | **Show Notification**, inside the If | **Dictionary Value** |
| 8 | **Show Notification**, under Otherwise | `Babel didn't take that: ` followed by the **Contents of URL** variable, so you see Babel's reason |

To set up **Find Photos**, add two filters:

* **Is a Screenshot** is true
* **Date Taken** **is after** **Adjusted Date**. Pick "is after", then tap the date and choose
  the **Adjusted Date** variable. ("is in the last" only counts in days, which would pick up an
  old screenshot from earlier in the day.)

Then sort by **Date Taken**, **Latest First**, turn on **Limit** and set it to **1 photo**.

To set up **Get Contents of URL**, tap its arrow to show all the options:

* **URL:** `http://<address>:8000/api/share`
* **Method:** POST
* **Headers:** key `Authorization`, value `Bearer <share code>` (with one space after `Bearer`)
* **Request Body:** Form, with three fields:
  * `text` (Text) set to **Shortcut Input**
  * `note` (Text) set to **Provided Input**
  * `screenshot` (File) set to **Photos**

Names in bold, like **Shortcut Input**, are variables. To insert one, tap the field and pick
it from the bar above the keyboard.

**Why the `text` field rather than `url`:** Babel finds the link inside whatever text it
receives. So one field covers Safari links, Instagram and TikTok reels (which often share
"Check out this reel https://…"), and plain notes.

**Why the screenshot:** Instagram gives Babel nothing about a reel without a login (no title, no
picture, no caption), and nothing at all for posts from private accounts. So the phone sends what
you're looking at instead. **Take a screenshot of the reel, then share it.** Babel uses the
screenshot as the card's picture, and the image model reads it to make the tags, a description
("Looks like: sunset, beach, ocean…") and a title ("Instagram: sunset, beach, ocean"). The reel
can then be found by describing what's in it. The screenshot is only used if the site gives no
picture of its own, and only if you took it in the last 2 minutes. Without one, the save still
works and the card is titled from your note.

**Why the note matters:** the note ("purple fish shirt") is saved with the item and searched like
the rest of its text. Leave it empty to skip it.

**Optional, the caption's text:** after **Find Photos**, add **Extract Text from Image** with
**Photos** as its input. Then add a fourth form field: `screen_text` (Text) set to that action's
result. The words on screen (caption, account name) then become searchable too. If the shortcut
errors when there's no screenshot, remove this step again.

## 3. Optional: "Save Photo to Babel"

Do this one as a separate shortcut. It's simpler than branching inside one shortcut, and
Photos only offers shortcuts that accept images. Babel can't read HEIC yet, so the shortcut
converts photos to JPEG first.

1. Long-press **Save to Babel** → **Duplicate**, and rename the copy **Save Photo to Babel**.
2. At the top, change the input types to **Images** only.
3. Before **Get Contents of URL**, add **Convert Image**: convert **Shortcut Input** to
   **JPEG**.
4. Delete **Find Photos**. In **Get Contents of URL**, delete the `text` and `screenshot`
   fields. Add a **File** field named `files` and set it to **Converted Image**. Keep the `note`
   field.

Share one photo at a time.

## 4. First run (do this before the demo)

1. Share a page from Safari: **Share**, scroll down, then **Save to Babel**.
2. The first time, iOS asks three things:
   * whether Shortcuts may find devices on your local network: **Allow**
   * whether Save to Babel may access your photos (for the screenshot): **Allow**
   * whether Save to Babel may connect to the laptop's address: **Always Allow**
3. You should see "Saved! It's waiting in the Returns Cart." as a notification.
4. On the laptop, reload the page or open **Returns Cart**. The page doesn't refresh by itself.

To move the shortcut up in the share sheet: **Share → Edit Actions…**, then add Save to Babel to
Favorites.

**From Instagram:**
1. On the reel, take a screenshot (side button + volume up). If a full-screen preview opens, close
   it and keep the screenshot.
2. Tap the paper-plane icon, then the button that opens the iPhone's share sheet (**Share** or
   **Share to…**), then **Save to Babel**.

## What the notifications mean

| You see | Meaning |
|---------|---------|
| Saved! It's waiting in the Returns Cart. | It worked |
| Saved and shelved on … | It worked, and Babel sorted it onto a shelf |
| Already in your library. | That link was saved before |
| Babel couldn't save that. | Babel got it but couldn't read it |
| Babel didn't take that: … needs the share code … | Wrong share code, or a typo in the header |
| Babel didn't take that: … Nothing to save … | The request arrived empty. Check that the form fields hold the blue variables, not typed words |
| Babel didn't take that: … Part exceeded maximum size … | Babel is running code older than this guide: restart it |
| Shortcuts error, e.g. "Could not connect to the server" | Wrong address, a different network, the laptop asleep, or Babel not running |

## Demo checklist

- [ ] The laptop and iPhone are on a network where the Safari check above works (hotspot or home Wi-Fi)
- [ ] `run.py --lan` is running, and the address in the shortcut matches what it printed
- [ ] The laptop won't sleep: on a Mac, run `caffeinate -d` in a spare terminal
- [ ] You did one test share each from Safari, Instagram and (if you built it) Photos, then deleted the test saves
- [ ] You shared the actual reel you'll demo once, with a screenshot, and it arrived with a picture and tags
