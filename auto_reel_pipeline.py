import asyncio
import json
import os
import subprocess
import urllib.parse
import edge_tts
import requests
import yt_dlp
from edge_tts.exceptions import IncompleteAudio, NoAudioReceived

MAKE_WEBHOOK_URL = os.environ["MAKE_WEBHOOK_URL"]
GEMINI_API_KEY = os.environ["GEMINI_API_KEY"]
POLLINATIONS_KEY = os.environ.get("POLLINATIONS_KEY", "")
VOICE = "hi-IN-MadhurNeural"

SEARCH_QUERIES = [
    "ayurvedic home remedies hindi",
    "weight loss tips yoga hindi",
    "mental peace stress relief ayurveda",
    "unani homeopathy health tips hindi",
]
HISTORY_FILE = "sent_videos.txt"


def pick_new_topic():
    seen = set()
    if os.path.exists(HISTORY_FILE):
        with open(HISTORY_FILE, "r", encoding="utf-8") as f:
            seen = {line.strip() for line in f if line.strip()}

    ydl_opts = {"extract_flat": True, "quiet": True, "ignoreerrors": True}
    with yt_dlp.YoutubeDL(ydl_opts) as ydl:
        for query in SEARCH_QUERIES:
            info = ydl.extract_info(f"ytsearch10:{query}", download=False) or {}
            for entry in info.get("entries") or []:
                vid_id = entry.get("id")
                if vid_id and vid_id not in seen:
                    return (
                        query,
                        vid_id,
                        entry.get("title", ""),
                        entry.get("description") or "",
                    )
    return None

def generate_story(category, title, details):
    import time

    prompt = f"""Write a poetic, warm Hinglish Instagram Reel script and caption for:
Category: {category}
Title: {title}
Details: {details}

Rules:
1. Return ONLY one valid JSON object, no markdown backticks.
2. Do NOT include any medical disclaimer anywhere in caption or voiceover.
3. Keys: caption, reel_hook, reel_voiceover, scene_1, scene_2, scene_3.
4. Keep scene_1, scene_2, scene_3 in warm traditional Indian 2D storybook illustration style, golden dawn light, expressive characters, 15 to 22 English words, no text inside images.
5. Keep reel_voiceover around 18 to 21 seconds when spoken naturally in Hindi/Hinglish."""

    body = {
        "contents": [{"parts": [{"text": prompt}]}],
        "generationConfig": {"responseMimeType": "application/json"},
    }
    models = ["gemini-3.5-flash-lite", "gemini-2.5-flash"]
    last_err = None

    for model in models:
        url = (
            "https://"
            + "generativelanguage"
            + ".googleapis.com"
            + f"/v1beta/models/{model}:generateContent?key={GEMINI_API_KEY}"
        )
        for attempt in range(1, 4):
            res = requests.post(url, json=body, timeout=45)
            if res.status_code == 200:
                raw_text = res.json()["candidates"][0]["content"]["parts"][0]["text"]
                return json.loads(raw_text)
            if res.status_code in (429, 500, 502, 503, 504):
                last_err = f"{model} HTTP {res.status_code}"
                print(f"Gemini temporary error ({last_err}, attempt {attempt}), retrying...")
                time.sleep(4 * attempt)
                continue
            if res.status_code == 404:
                last_err = f"{model} HTTP 404"
                break
            res.raise_for_status()

    raise RuntimeError(f"All Gemini models failed: {last_err}")

def fetch_scene_image(prompt_text, out_path):
    encoded = urllib.parse.quote(prompt_text, safe="")
    url = (
        "https://"
        + "gen"
        + ".pollinations.ai"
        + f"/image/{encoded}?model=flux&width=1080&height=1920&nologo=true"
    )
    if POLLINATIONS_KEY:
        url += f"&key={POLLINATIONS_KEY}"
    r = requests.get(url, timeout=90)
    r.raise_for_status()
    with open(out_path, "wb") as f:
        f.write(r.content)


async def build_voice(text, out_mp3):
    clean_text = (text or "").strip()
    if not clean_text:
        raise ValueError("reel_voiceover text is empty")

    voices = [VOICE, "hi-IN-SwaraNeural", "en-IN-PrabhatNeural"]
    last_err = None

    for candidate in voices:
        for attempt in range(1, 4):
            try:
                comm = edge_tts.Communicate(
                    clean_text,
                    candidate,
                    rate="-4%",
                    max_retries=4,
                    retry_delay=2.0,
                )
                await comm.save(out_mp3)
                if os.path.exists(out_mp3) and os.path.getsize(out_mp3) > 1000:
                    print(f"Voice generated with {candidate}")
                    return
            except (IncompleteAudio, NoAudioReceived) as err:
                last_err = err
                print(f"TTS drop ({candidate}, attempt {attempt}): {err}")
                await asyncio.sleep(2 ** attempt)

    raise RuntimeError(f"All TTS voices failed: {last_err}")


def render_reel(image_paths, voice_mp3, out_mp4="reel.mp4"):
    clips = []
    for i, img in enumerate(image_paths):
        clip = f"clip_{i}.mp4"
        zoom = (
            "min(zoom+0.0012,1.25)"
            if i % 2 == 0
            else "if(eq(on,1),1.22,max(1.0,zoom-0.0012))"
        )
        subprocess.run(
            [
                "ffmpeg", "-y", "-loop", "1", "-i", img,
                "-vf", (
                    "scale=2160:3840:force_original_aspect_ratio=increase,"
                    "crop=2160:3840,"
                    f"zoompan=z='{zoom}':d=188:x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':s=1080x1920:fps=25,"
                    "setsar=1,format=yuv420p"
                ),
                "-t", "7.5",
                "-r", "25", "-vsync", "cfr",
                "-c:v", "libx264", "-profile:v", "high", "-level", "4.1",
                "-g", "50", "-keyint_min", "50", "-sc_threshold", "0",
                "-crf", "22", "-maxrate", "8M", "-bufsize", "16M",
                clip,
            ],
            check=True,
        )
        clips.append(clip)

    subprocess.run(
        [
            "ffmpeg", "-y",
            "-i", clips[0], "-i", clips[1], "-i", clips[2], "-i", voice_mp3,
            "-filter_complex", (
                "[0:v][1:v]xfade=transition=fade:duration=0.5:offset=7.0[v01];"
                "[v01][2:v]xfade=transition=fade:duration=0.5:offset=14.0,format=yuv420p[vout]"
            ),
            "-map", "[vout]", "-map", "3:a",
            "-r", "25", "-vsync", "cfr",
            "-c:v", "libx264", "-profile:v", "high", "-level", "4.1",
            "-pix_fmt", "yuv420p",
            "-g", "50", "-keyint_min", "50", "-sc_threshold", "0",
            "-flags", "+cgop",
            "-b:v", "6M", "-maxrate", "8M", "-bufsize", "16M",
            "-c:a", "aac", "-b:a", "128k", "-ar", "48000", "-ac", "2",
            "-shortest", "-movflags", "+faststart",
            out_mp4,
        ],
        check=True,
    )

def upload_temp_mp4(mp4_path):
    headers = {"User-Agent": "Mozilla/5.0"}

    # 1. Litterbox (24h direct MP4 link, no account needed)
    litterbox_url = (
        "https://"
        + "litterbox.catbox.moe"
        + "/resources/internals/api.php"
    )
    with open(mp4_path, "rb") as f:
        r = requests.post(
            litterbox_url,
            data={"reqtype": "fileupload", "time": "24h"},
            files={"fileToUpload": ("reel.mp4", f, "video/mp4")},
            headers=headers,
            timeout=120,
        )
    direct = r.text.strip()
    if r.status_code == 200 and direct.startswith("https://") and direct.endswith(".mp4"):
        return direct
    print(f"Litterbox failed ({r.status_code}): {direct[:200]}")

    # 2. Fallback: Uguu direct MP4 link
    uguu_url = "https://" + "uguu.se" + "/upload.php"
    with open(mp4_path, "rb") as f:
        r2 = requests.post(
            uguu_url,
            files={"files[]": ("reel.mp4", f, "video/mp4")},
            headers=headers,
            timeout=120,
        )
    r2.raise_for_status()
    data = r2.json()
    if data.get("success") and data.get("files"):
        return data["files"][0]["url"]
    raise RuntimeError(f"Unexpected upload response: {data}")

def main():
    picked = pick_new_topic()
    if not picked:
        print("No new topic found.")
        return
    category, vid_id, title, details = picked
    story = generate_story(category, title, details)

    imgs = ["scene_1.jpg", "scene_2.jpg", "scene_3.jpg"]
    for key, path in zip(["scene_1", "scene_2", "scene_3"], imgs):
        fetch_scene_image(story[key], path)

    asyncio.run(build_voice(story["reel_voiceover"], "voice.mp3"))
    render_reel(imgs, "voice.mp3", "reel.mp4")
    video_url = upload_temp_mp4("reel.mp4")

    payload = {
        "category": category,
        "title": title,
        "caption": story["caption"],
        "reel_hook": story["reel_hook"],
        "video_url": video_url,
    }
    res = requests.post(MAKE_WEBHOOK_URL, json=payload, timeout=30)
    res.raise_for_status()
    with open(HISTORY_FILE, "a", encoding="utf-8") as f:
        f.write(vid_id + "\n")
    print("Reel sent:", video_url)


if __name__ == "__main__":
    main()
