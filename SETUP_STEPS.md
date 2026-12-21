# Step by step: from zero to automatic Reels on Instagram + Facebook

Cost: Rs 0. Voice = Microsoft edge-tts (free). Photos = Pixabay (free). Gemini is used ONLY for writing the text script
(free tier). No Gemini voice, no Gemini images.

## A. Accounts (once)
1. Instagram: Settings > Account type > switch to Professional (Business or Creator).
2. Facebook: create a Facebook Page for the brand.
3. Link them: Facebook Page > Settings > Linked accounts > Instagram > connect.

## B. Free keys (once)
4. Gemini key: https://aistudio.google.com/apikey  (Create API key, copy it)
5. Pixabay key: https://pixabay.com/api/docs/  (log in, key is shown on that page)

## C. Meta app and tokens (once)
6. https://developers.facebook.com > My Apps > Create App (use case: Other / Business). Note the App ID and App Secret (Settings > Basic).
7. https://developers.facebook.com/tools/explorer : choose your app > "Get User Access Token" > tick:
   pages_show_list, pages_read_engagement, pages_manage_posts, instagram_basic, instagram_content_publish, business_management
   > Generate Access Token > log in and allow your Page and Instagram account.
8. Make it long-lived: open this link in the browser (fill the CAPITALS):
   https://graph.facebook.com/v21.0/oauth/access_token?grant_type=fb_exchange_token&client_id=APP_ID&client_secret=APP_SECRET&fb_exchange_token=SHORT_TOKEN
   Copy the "access_token" you get back (LONG_USER_TOKEN).
9. Get the Page token and Page id:
   https://graph.facebook.com/v21.0/me/accounts?access_token=LONG_USER_TOKEN
   Copy "id" = FB_PAGE_ID and "access_token" = META_PAGE_TOKEN (this Page token does not expire).
10. Get the Instagram id:
   https://graph.facebook.com/v21.0/FB_PAGE_ID?fields=instagram_business_account&access_token=META_PAGE_TOKEN
   Copy the id inside instagram_business_account = IG_USER_ID.

## D. GitHub (once)
11. github.com > New repository > name it > PRIVATE > Create.
12. Upload all files of this folder (Add file > Upload files). The hidden folder .github may not upload by drag and drop:
    then use Add file > Create new file, type the name  .github/workflows/daily.yml  and paste the file content.
    Do NOT upload keys.env, token.json or client_secret.json.
13. Settings > Secrets and variables > Actions > New repository secret. Add 5 secrets:
    GEMINI_API_KEY, PIXABAY_API_KEY, META_PAGE_TOKEN, IG_USER_ID, FB_PAGE_ID
14. Settings > Actions > General > Workflow permissions > "Read and write permissions" > Save.

## E. Test, then go live
15. Actions tab > "Daily videos" > Run workflow > keep test_only ticked > Run.
16. When it is green, open the run, download "test-video" at the bottom, watch it
    (Hindi female voice, 5 photos, captions, 25-30 s). The log line "Reel check: 1080x1920 ... PASSED" confirms the format.
17. Run workflow again with test_only UNticked. It posts one Reel to Instagram and one to Facebook. Check both
    (Facebook may take a few minutes to process).
18. Done. It now runs by itself at 09:00, 14:00 and 19:00 India time. Check the Actions tab now and then.

## F. Maintenance
- Reduce posts: edit the cron lines in .github/workflows/daily.yml (UTC time).
- If posting stops with a token error, repeat steps 7-9 and update META_PAGE_TOKEN (happens if you change your Facebook password or remove the app).
- Add music: put music.mp3 in the repo. Add topics: add lines to topics.txt (Gemini adds more when the list ends).
- Keep the repo private.
