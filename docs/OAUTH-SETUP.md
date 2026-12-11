# Google OAuth setup (one time, ~15 minutes)

Shorts Autopilot talks to YouTube with **your own** Google Cloud project, so your quota and your data stay yours.

1. Go to **console.cloud.google.com** and create a project (any name, e.g. `my-shorts-uploader`).
2. **APIs & Services → Library**: enable **YouTube Data API v3**.
3. **APIs & Services → OAuth consent screen** (Google Auth Platform):
   - User type: **External**.
   - App name, support email, developer email: your own.
   - App home page and privacy policy: any page you control (a GitHub Pages page is fine). Required for step 5.
   - Scopes: you can leave them empty; the app asks for them at login.
   - Test users: add the Google account that owns your channel.
4. **Clients → Create client → Desktop app**. Download the JSON and save it as
   - Windows: `C:\Users\<you>\.shorts-autopilot\client_secret.json`
   - macOS/Linux: `~/.shorts-autopilot/client_secret.json`
5. **Publish the app** (Audience → *Publish app* → "In production").
   In "Testing" mode Google expires your login every **7 days**. In production it keeps working.
   Google shows an "unverified app" warning at login: because it is your own app, click
   *Advanced → Go to (your app)*. Verification by Google is not needed for your own channel.
6. Run `autopilot login --account main`, choose the Google account and, if asked, the **brand channel** you want to upload to.

### Troubleshooting

| Message | Fix |
|---|---|
| `missing ...client_secret.json` | Step 4: file name and folder must match exactly. |
| `the saved login ... was revoked or expired` | Run `autopilot login --account <name>` again. If it happens weekly, do step 5. |
| `daily limit reached` | Normal. The queue continues tomorrow at `queue.resume_time`. |
| Thumbnail refused (403) | Verify the channel at youtube.com/verify, then `autopilot upload <folder> --account <name> --thumbnail-only`. |
| Login page keeps loading | Close other login tabs and run `autopilot login` again; copy the printed URL into your browser if it did not open. |
