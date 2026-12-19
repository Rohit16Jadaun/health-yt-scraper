import yt_dlp
import requests
import os

MAKE_WEBHOOK_URL = "https://hook.eu1.make.com/f49yjywdd4tg5dn6fsoxjbqfdvi5vxwq"
SEARCH_QUERIES = [
    "ayurvedic home remedies hindi",
    "weight loss tips yoga hindi",
    "mental peace stress relief ayurveda",
    "unani homeopathy health tips hindi"
]
VIDEOS_PER_QUERY = 10
HISTORY_FILE = "sent_videos.txt"

def load_history():
    if not os.path.exists(HISTORY_FILE):
        return set()
    with open(HISTORY_FILE, "r") as f:
        return set(line.strip() for line in f)

def save_history(video_id):
    with open(HISTORY_FILE, "a") as f:
        f.write(video_id + "\n")

def auto_fetch():
    sent_ids = load_history()
    ydl_opts = {
        'extract_flat': True,  # Video player open kiye bina seedha search results lega (No Bot Block)
        'quiet': True,
        'ignoreerrors': True
    }

    with yt_dlp.YoutubeDL(ydl_opts) as ydl:
        for query in SEARCH_QUERIES:
            print(f"Searching: {query}...")
            search_result = ydl.extract_info(f"ytsearch{VIDEOS_PER_QUERY}:{query}", download=False)
            if not search_result:
                continue

            for entry in search_result.get('entries', []):
                if not entry:
                    continue
                vid_id = entry.get('id')
                if not vid_id or vid_id in sent_ids:
                    continue

                title = entry.get('title', '')
                desc = entry.get('description') or title
                channel = entry.get('channel') or entry.get('uploader', '')

                payload = {
                    "category": query,
                    "video_url": f"https://youtube.com{vid_id}",
                    "title": title,
                    "transcript": f"Topic: {title}. Channel: {channel}. Summary: {desc}"
                }

                r = requests.post(MAKE_WEBHOOK_URL, json=payload)
                if r.status_code == 200:
                    print(f"✅ Sent: {title}")
                    save_history(vid_id)
                else:
                    print(f"❌ Webhook Error: {r.status_code}")

if __name__ == "__main__":
    auto_fetch()
