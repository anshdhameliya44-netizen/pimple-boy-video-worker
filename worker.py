import base64
import json
import os
import subprocess
import wave
from pathlib import Path

import requests

GEMINI_API_KEY = os.environ["GEMINI_API_KEY"].strip()
SUPABASE_URL = os.environ["SUPABASE_URL"].strip().rstrip("/")
SUPABASE_SECRET = os.environ["SUPABASE_SERVICE_ROLE_KEY"].strip()

JOB_ID = os.environ["JOB_ID"].strip()
TOPIC = os.environ["TOPIC"].strip()
LANGUAGE = os.environ.get("LANGUAGE", "hindi").strip().lower()

VOICE_NAME = "Puck"
FPS = 30
GEMINI_MODELS = [
    "gemini-3.5-flash-lite",
    "gemini-3.6-flash",
    "gemini-3-flash-preview",
    "gemini-3.8-flash",
    "gemini-3.5-flash",
    "gemini-3.7-flash",
    "gemini-flash-latest",
]


def sb_headers(extra: dict | None = None) -> dict:
    headers = {"apikey": SUPABASE_SECRET}
    if SUPABASE_SECRET.startswith("eyJ"):
        headers["Authorization"] = f"Bearer {SUPABASE_SECRET}"
    if extra:
        headers.update(extra)
    return headers


def update_job(**fields) -> None:
    fields["updated_at"] = "now()"
    resp = requests.patch(
        f"{SUPABASE_URL}/rest/v1/video_jobs",
        params={"id": f"eq.{JOB_ID}"},
        headers=sb_headers({"Content-Type": "application/json", "Prefer": "return=minimal"}),
        json=fields,
        timeout=30,
    )
    if resp.status_code not in (200, 204):
        print(f"[Supabase] Warning updating job: HTTP {resp.status_code} {resp.text[:200]}")


def call_gemini_json(prompt: str) -> dict:
    errors = []
    for model in GEMINI_MODELS:
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
        print(f"[Gemini] Trying {model}...")
        try:
            resp = requests.post(
                url,
                headers={
                    "Content-Type": "application/json",
                    "x-goog-api-key": GEMINI_API_KEY,
                },
                json={
                    "contents": [{"parts": [{"text": prompt}]}],
                    "generationConfig": {
                        "responseMimeType": "application/json",
                        "temperature": 0.7,
                    },
                },
                timeout=90,
            )
            if resp.status_code != 200:
                msg = f"{model}: HTTP {resp.status_code} {resp.text[:250]}"
                print(f"  -> {msg}")
                errors.append(msg)
                continue

            parts = resp.json()["candidates"][0]["content"]["parts"]
            text_parts = [p["text"] for p in parts if not p.get("thought") and "text" in p]
            raw_text = "\n".join(text_parts).strip()
            start = raw_text.find("{")
            end = raw_text.rfind("}")
            if start == -1 or end == -1:
                raise ValueError(f"No JSON found: {raw_text[:150]}")
            data = json.loads(raw_text[start : end + 1], strict=False)
            print(f"[Gemini] Generated using {model}")
            return data
        except Exception as e:
            msg = f"{model}: {e}"
            print(f"  -> {msg}")
            errors.append(msg)

    raise RuntimeError("All Gemini models failed:\n" + "\n".join(errors))


def generate_topic_package() -> dict:
    if LANGUAGE == "english":
        lang_rule = "Natural, punchy everyday English (conversational creator tone, zero textbook jargon, NO emojis)."
    else:
        lang_rule = (
            "Natural conversational Indian Hindi + Hinglish (write Hindi words in Devanagari and everyday tech "
            "terms like engine, signal, microchip, wave, sensor, frequency in simple English). NO emojis."
        )

    prompt = f"""
You create agency-grade 30 to 38 second animated explainer vertical videos explaining how things work from scratch.
Topic: {TOPIC}

1. SCRIPT & METADATA RULES:
- Narration language (`phases`): {lang_rule}
- `phases` must have EXACTLY 6 items with these exact `id` values: "hook", "step1", "step2", "step3", "step4", "outro".
  - `hook`: Punchy 1-sentence curiosity hook (12-18 words). Label example: "CORE MECHANIC".
  - `step1` to `step4`: 4 clear physical steps explaining the mechanism from scratch (12-18 words each).
  - `outro`: Satisfying 1-sentence takeaway (12-16 words).
- `header_title`: Short uppercase English title (3-6 words, e.g. "HOW MICROWAVES HEAT FOOD").
- `steps`: Exactly 4 short pill labels matching step1..step4, max 12 chars each:
  [{{"id": "step1", "short": "01 STEP"}}, {{"id": "step2", "short": "02 STEP"}}, {{"id": "step3", "short": "03 STEP"}}, {{"id": "step4", "short": "04 STEP"}}]
- `yt_title`: Catchy title under 80 chars (no emojis).
- `yt_description`: 2-sentence summary + 5 hashtags (no emojis).

2. ANIMATED DIAGRAM RULES (`diagram_tsx`):
Write complete, valid TypeScript React code for `src/TopicDiagram.tsx` that visually animates how "{TOPIC}" works across all 6 phases.
- Must start with:
  import React from "react";
  import {{ interpolate }} from "remotion";
  export interface TopicDiagramProps {{
    phaseId: string;
    phaseIndex: number;
    phaseProgress: number;
    frame: number;
    fps: number;
  }}
  export const TopicDiagram: React.FC<TopicDiagramProps> = ({{ phaseId, phaseProgress, frame }}) => {{
- Must return ONE root `<svg width="1080" height="900" viewBox="0 0 1080 900">...</svg>`.
- Palette ONLY: `#0b1110`, `#0f172a`, `#334155`, `#475569`, `#10b981`, `#34d399`, `#f59e0b`, `#fbbf24`, `#ef4444`, `#38bdf8`, `#e2e8f0`, `#94a3b8`. STRICTLY NO pink or rose colors.
- Animate real moving parts using `frame`, `phaseProgress` (0 to 1), and `phaseId`.
- Include 2-4 crisp uppercase English callout labels inside the SVG (`fontSize="22"`, `fontWeight="700"`).
- STRICT TYPESCRIPT: Keep all numbers finite, declare every variable, NEVER use CSS transitions/keyframes or `window`/`document`.

Return ONLY valid JSON:
{{
  "yt_title": "...",
  "yt_description": "...",
  "header_title": "...",
  "steps": [
    {{"id": "step1", "short": "..."}},
    {{"id": "step2", "short": "..."}},
    {{"id": "step3", "short": "..."}},
    {{"id": "step4", "short": "..."}}
  ],
  "phases": [
    {{"id": "hook", "label": "...", "text": "..."}},
    {{"id": "step1", "label": "...", "text": "..."}},
    {{"id": "step2", "label": "...", "text": "..."}},
    {{"id": "step3", "label": "...", "text": "..."}},
    {{"id": "step4", "label": "...", "text": "..."}},
    {{"id": "outro", "label": "...", "text": "..."}}
  ],
  "diagram_tsx": "..."
}}
""".strip()

    data = call_gemini_json(prompt)
    if len(data.get("phases", [])) != 6 or "TopicDiagram" not in data.get("diagram_tsx", ""):
        raise ValueError("Gemini output missing required phases or TopicDiagram component")
    return data


def fix_diagram_with_gemini(tsx_code: str, ts_error: str) -> str:
    prompt = f"""
Fix the TypeScript errors in this Remotion `TopicDiagram.tsx` file and return ONLY JSON `{{"diagram_tsx": "..."}}`.

ERRORS:
{ts_error}

CURRENT CODE:
{tsx_code}
""".strip()
    return call_gemini_json(prompt)["diagram_tsx"]


def write_and_verify_tsx(data: dict) -> None:
    meta_obj = {"title": data["header_title"].upper(), "steps": data["steps"]}
    Path("src/data/meta.ts").write_text(
        f"export const videoMeta = {json.dumps(meta_obj, indent=2)};\n", encoding="utf-8"
    )
    diag_path = Path("src/TopicDiagram.tsx")
    tsx_code = data["diagram_tsx"]
    diag_path.write_text(tsx_code, encoding="utf-8")

    for attempt in range(3):
        proc = subprocess.run("npx tsc --noEmit", shell=True, capture_output=True, text=True)
        if proc.returncode == 0:
            print("[TypeScript] Diagram compiled cleanly")
            return
        err_out = (proc.stdout + "\n" + proc.stderr).strip()
        print(f"[TypeScript] Error on attempt {attempt + 1}, auto-fixing...")
        if attempt == 2:
            raise RuntimeError(f"TypeScript check failed:\n{err_out[:1000]}")
        tsx_code = fix_diagram_with_gemini(tsx_code, err_out[:1500])
        diag_path.write_text(tsx_code, encoding="utf-8")


def call_gemini_tts(full_text: str) -> tuple[bytes, str]:
    if LANGUAGE == "english":
        style = (
            "Speak like an energetic, expressive young tech creator explaining "
            "something fascinating. Crisp fast-paced Shorts delivery, not robotic."
        )
    else:
        style = (
            "Speak like an energetic, expressive young Indian tech creator explaining "
            "something mind-blowing in natural conversational Hindi and Hinglish. "
            "Fast engaging Shorts pacing, strong emphasis on punchy words, not robotic."
        )

    attempts = [
        (
            "gemini-3.8-flash-tts",
            {
                "contents": [
                    {"role": "user", "parts": [{"text": full_text, "speechMetadata": {"style": style}}]}
                ],
                "generationConfig": {
                    "responseModalities": ["AUDIO"],
                    "speechConfig": {"voiceConfig": {"prebuiltVoiceConfig": {"voiceName": VOICE_NAME}}},
                },
            },
        ),
        (
            "gemini-3.8-flash-lite-tts",
            {
                "contents": [
                    {"role": "user", "parts": [{"text": full_text, "speechMetadata": {"style": style}}]}
                ],
                "generationConfig": {
                    "responseModalities": ["AUDIO"],
                    "speechConfig": {"voiceConfig": {"prebuiltVoiceConfig": {"voiceName": VOICE_NAME}}},
                },
            },
        ),
        (
            "gemini-2.5-flash-preview-tts",
            {
                "contents": [{"parts": [{"text": f"{style}\n\nRead aloud:\n{full_text}"}]}],
                "generationConfig": {
                    "responseModalities": ["AUDIO"],
                    "speechConfig": {"voiceConfig": {"prebuiltVoiceConfig": {"voiceName": VOICE_NAME}}},
                },
            },
        ),
    ]

    errors = []
    for model, payload in attempts:
        print(f"[Gemini TTS] Trying {model}...")
        resp = requests.post(
            f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent",
            headers={"Content-Type": "application/json", "x-goog-api-key": GEMINI_API_KEY},
            json=payload,
            timeout=90,
        )
        if resp.status_code != 200:
            msg = f"{model}: HTTP {resp.status_code} {resp.text[:250]}"
            print(f"  -> {msg}")
            errors.append(msg)
            continue

        for p in resp.json()["candidates"][0]["content"]["parts"]:
            if "inlineData" in p:
                mime = p["inlineData"].get("mimeType", "audio/L16;rate=24000")
                return base64.b64decode(p["inlineData"]["data"]), mime

        errors.append(f"{model}: No audio inlineData")

    raise RuntimeError("All Gemini TTS models failed:\n" + "\n".join(errors))


def word_weight(w: str) -> float:
    base = max(2, len(w.strip(".,!?;:।")))
    if w.endswith(("।", ".", "!", "?")):
        return base + 7.0
    if w.endswith((",", ";")):
        return base + 3.5
    return float(base)


def build_audio_and_timeline(phases: list[dict]) -> None:
    public_dir = Path("public")
    data_dir = Path("src/data")
    public_dir.mkdir(exist_ok=True)
    data_dir.mkdir(parents=True, exist_ok=True)

    full_text = " ".join(p["text"] for p in phases)
    audio_bytes, mime = call_gemini_tts(full_text)

    wav_path = public_dir / "temp_voice.wav"
    mp3_path = public_dir / "voice.mp3"

    if audio_bytes[:4] == b"RIFF" or "wav" in mime.lower():
        wav_path.write_bytes(audio_bytes)
    else:
        with wave.open(str(wav_path), "wb") as wf:
            wf.setnchannels(1)
            wf.setsampwidth(2)
            wf.setframerate(24000)
            wf.writeframes(audio_bytes)

    with wave.open(str(wav_path), "rb") as wf:
        speech_sec = wf.getnframes() / float(wf.getframerate())

    proc = subprocess.run(
        ["ffmpeg", "-y", "-i", str(wav_path), "-ar", "44100", "-b:a", "192k", str(mp3_path)],
        capture_output=True,
        text=True,
    )
    wav_path.unlink(missing_ok=True)
    if proc.returncode != 0:
        raise RuntimeError(f"FFmpeg convert failed:\n{proc.stderr[-600:]}")

    total_sec = speech_sec + 0.45
    total_frames = int(round(total_sec * FPS))

    all_words = []
    phase_word_spans = []
    for p in phases:
        w_list = p["text"].split()
        start_idx = len(all_words)
        for w in w_list:
            all_words.append({"text": w, "weight": word_weight(w)})
        phase_word_spans.append((p, start_idx, len(all_words)))

    total_weight = sum(w["weight"] for w in all_words)
    cursor_sec = 0.0
    timeline_words = []
    for w in all_words:
        w_dur = (w["weight"] / total_weight) * speech_sec
        s_frame = int(round(cursor_sec * FPS))
        e_frame = max(s_frame + 2, int(round((cursor_sec + w_dur) * FPS)))
        timeline_words.append({"text": w["text"], "startFrame": s_frame, "endFrame": e_frame})
        cursor_sec += w_dur

    phase_ranges = []
    for idx, (p, w_start, w_end) in enumerate(phase_word_spans):
        s_frame = 0 if idx == 0 else timeline_words[w_start]["startFrame"]
        e_frame = total_frames if idx == len(phase_word_spans) - 1 else timeline_words[w_end]["startFrame"]
        phase_ranges.append(
            {
                "id": p["id"],
                "label": p["label"],
                "startFrame": s_frame,
                "endFrame": max(s_frame + 15, e_frame),
            }
        )

    timeline_obj = {
        "fps": FPS,
        "durationInFrames": total_frames,
        "phases": phase_ranges,
        "words": timeline_words,
    }
    ts_code = (
        "export interface TimelinePhase {\n  id: string;\n  label: string;\n  startFrame: number;\n  endFrame: number;\n}\n\n"
        "export interface TimelineWord {\n  text: string;\n  startFrame: number;\n  endFrame: number;\n}\n\n"
        "export interface TimelineData {\n  fps: number;\n  durationInFrames: number;\n  phases: TimelinePhase[];\n  words: TimelineWord[];\n}\n\n"
        f"export const timeline: TimelineData = {json.dumps(timeline_obj, indent=2, ensure_ascii=False)};\n"
    )
    (data_dir / "timeline.ts").write_text(ts_code, encoding="utf-8")


def upload_to_supabase_storage(mp4_path: Path) -> str:
    obj_path = f"{JOB_ID}.mp4"
    with mp4_path.open("rb") as f:
        resp = requests.post(
            f"{SUPABASE_URL}/storage/v1/object/videos/{obj_path}",
            headers=sb_headers({"Content-Type": "video/mp4", "x-upsert": "true"}),
            data=f.read(),
            timeout=120,
        )
    if resp.status_code not in (200, 201):
        raise RuntimeError(f"Storage upload failed: HTTP {resp.status_code} {resp.text[:300]}")
    return f"{SUPABASE_URL}/storage/v1/object/public/videos/{obj_path}"


def main() -> None:
    try:
        update_job(status="scripting")
        data = generate_topic_package()
        write_and_verify_tsx(data)

        update_job(status="voicing", title=data["yt_title"], description=data["yt_description"])
        build_audio_and_timeline(data["phases"])

        update_job(status="rendering")
        Path("out").mkdir(exist_ok=True)
        out_mp4 = Path("out/video.mp4")
        proc = subprocess.run(
            f'npx remotion render AutoExplainer "{out_mp4}" --disallow-parallel-encoding --concurrency=2',
            shell=True,
            text=True,
        )
        if proc.returncode != 0 or not out_mp4.exists():
            raise RuntimeError("Remotion render failed")

        video_url = upload_to_supabase_storage(out_mp4)
        update_job(status="ready", video_url=video_url)
        print(f"[Done] Video ready: {video_url}")
    except Exception as e:
        update_job(status="failed", error_message=str(e)[:500])
        raise


if __name__ == "__main__":
    main()