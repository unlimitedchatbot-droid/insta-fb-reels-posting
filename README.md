# Business Motivation Auto Poster (YouTube Shorts + Instagram Reels + Facebook Reels)

Every run: picks one real pain point of an Indian business owner (topics.txt), Gemini writes a
motivational 25-30 s script with a practical solution (no product promotion), makes the voice,
adds 3 matching photos with captions, and publishes to YouTube, Instagram and Facebook.
Runs on GitHub Actions at 09:00, 14:00, 19:00 India time. Gemini invents new topics when the list ends.

Settings now: Hindi only, 5 photos per video, 25-30 seconds, Indian female voice hi-IN-SwaraNeural (free, edge-tts). Photos avoid big faces (staff seen from behind, meeting tables,
hands, skyline); if none is found, any business photo is used.

Choose platforms at the top of make_video.py:  PLATFORMS = ["youtube", "instagram", "facebook"]

## Secrets (GitHub repo > Settings > Secrets and variables > Actions)
GEMINI_API_KEY, PIXABAY_API_KEY (and/or PEXELS_API_KEY), YOUTUBE_TOKEN_JSON,
META_PAGE_TOKEN, IG_USER_ID, FB_PAGE_ID

## Meta (Instagram + Facebook) setup, once
1. Instagram account must be Business or Creator and linked to a Facebook Page.
2. developers.facebook.com > your app > add products: Facebook Login for Business (or Facebook Login) and Instagram.
   Permissions: instagram_basic, instagram_content_publish, pages_show_list, pages_read_engagement,
   pages_manage_posts, business_management. You are admin of your own app, so posting to your own
   accounts works without App Review (keep the app in Live mode).
3. Graph API Explorer: choose your app, generate a User token with those permissions.
4. Make it long-lived:  GET /oauth/access_token?grant_type=fb_exchange_token&client_id=APP_ID&client_secret=APP_SECRET&fb_exchange_token=SHORT_TOKEN
5. Get the Page token (does not expire when taken from a long-lived user token):  GET /me/accounts  -> copy the page's access_token and id  (id = FB_PAGE_ID, token = META_PAGE_TOKEN)
6. Instagram id:  GET /PAGE_ID?fields=instagram_business_account  -> that id = IG_USER_ID

## Test
Actions > Daily videos > Run workflow with test_only ticked, download test-video. Then run again unticked.
Never upload client_secret.json or token.json to GitHub (.gitignore blocks them).
