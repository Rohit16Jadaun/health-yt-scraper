import yt_dlp
import requests
import re
import os

MAKE_WEBHOOK_URL = "https://make.com"
SEARCH_QUERIES = [
    "ayurvedic home remedies hindi",
    "weight loss tips yoga hindi",
    "mental peace stress relief ayurveda",
    "unani homeopathy health tips hindi"
]
VIDEOS_PER_QUERY = 1
HISTORY_FILE = "sent_videos.txt"

def load_history():
    if not os.path.exists(HISTORY_FILE):
        return set()
    with open(HISTORY_FILE, "r") as f:
        return set(line.strip() for line in f)

def save_history(video_id):
    with open(HISTORY_FILE, "a") as f:
        f.write(video_id + "\n")

def clean_vtt_text(vtt_content):
    lines = vtt_content.splitlines()
    clean_lines, seen = [], set()
    for line in lines:
        if re.match(r'^\d{2}:\d{2}', line) or '-->' in line or line.startswith(('WEBVTT', 'Kind:', 'Language:')):
            continue
        text = re.sub(r'<[^>]+>', '', line).strip()
        if text and text not in seen:
            seen.add(text)
            clean_lines.append(text)
    return " ".join(clean_lines)

def auto_fetch():
    sent_ids = load_history()
    ydl_opts = {
        'skip_download': True,
        'writesubtitles': True,
        'writeautomaticsub': True,
        'subtitleslangs': ['hi', 'en'],
        'quiet': True
    }

    with yt_dlp.YoutubeDL(ydl_opts) as ydl:
        for query in SEARCH_QUERIES:
            search_result = ydl.extract_info(f"ytsearchdate{VIDEOS_PER_QUERY}:{query}", download=False)
            for entry in search_result.get('entries', []):
                vid_id = entry.get('id')
                if not vid_id or vid_id in sent_ids:
                    continue

                transcript = ""
                subs = entry.get('requested_subtitles') or {}
                for lang in ['hi', 'en']:
                    if lang in subs and 'url' in subs[lang]:
                        res = requests.get(subs[lang]['url'])
                        if res.status_code == 200:
                            transcript = clean_vtt_text(res.text)
                            break

                payload = {
                    "category": query,
                    "video_url": f"https://youtube.com{vid_id}",
                    "title": entry.get('title', ''),
                    "transcript": transcript[:4000]
                }

                r = requests.post(MAKE_WEBHOOK_URL, json=payload)
                if r.status_code == 200:
                    print(f"✅ Sent: {payload['title']}")
                    save_history(vid_id)

if __name__ == "__main__":
    auto_fetch()
