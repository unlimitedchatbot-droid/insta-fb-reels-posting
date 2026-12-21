"""Run ONCE (any computer with a browser): logs in to YouTube and saves token.json (needs client_secret.json)."""
import make_video

make_video.youtube_service()
print("\nDone. token.json was saved in this folder.")
print("For GitHub: open token.json in Notepad, copy ALL of it, and paste it into the")
print("GitHub secret named YOUTUBE_TOKEN_JSON. Keep this file private.")
