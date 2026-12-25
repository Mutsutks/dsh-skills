#!/usr/bin/env python3
"""Local video/audio -> text transcript (SenseVoice). Token-cheap by design."""
from __future__ import annotations

import argparse
import glob
import json
import os
import re
import shutil
import subprocess
import sys
import time
import wave
from datetime import datetime
from pathlib import Path

HERE = Path(__file__).resolve().parent
SKILL_DIR = HERE.parent
VENDOR = SKILL_DIR / "vendor"
if VENDOR.is_dir():
    sys.path.insert(0, str(VENDOR))

BV_RE = re.compile(r"BV[0-9A-Za-z]{10}")
UA = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
    "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0 Safari/537.36"
)


def die(msg: str, code: int = 2) -> "None":
    print(f"ERROR: {msg}", file=sys.stderr)
    raise SystemExit(code)


def find_exe(name: str, env_var: str, candidates: list[str]) -> str:
    val = os.environ.get(env_var)
    if val and Path(val).expanduser().exists():
        return str(Path(val).expanduser())
    found = shutil.which(name)
    if found:
        return found
    for c in candidates:
        p = Path(c).expanduser()
        if p.exists():
            return str(p)
    die(f"找不到 {name}；请安装它或设置环境变量 {env_var}")


def ffmpeg_exe() -> str:
    return find_exe(
        "ffmpeg",
        "TRANSCRIBE_FFMPEG",
        [
            r"C:\Program Files\ffmpeg\bin\ffmpeg.exe",
            r"C:\ffmpeg\bin\ffmpeg.exe",
        ],
    )


def ffprobe_exe() -> str:
    return find_exe(
        "ffprobe",
        "TRANSCRIBE_FFPROBE",
        [
            r"C:\Program Files\ffmpeg\bin\ffprobe.exe",
            r"C:\ffmpeg\bin\ffprobe.exe",
        ],
    )


def ytdlp_exe() -> str:
    cands: list[str] = []
    home = Path.home()
    for pattern in (
        str(home / ".dsh/profiles/*/node_modules/dsh-video-understand/.venv/Scripts/yt-dlp.exe"),
        str(home / ".dsh/profiles/*/node_modules/dsh-video-understand/.venv/bin/yt-dlp"),
        str(home / ".local/bin/yt-dlp"),
    ):
        cands.extend(glob.glob(pattern))
    return find_exe("yt-dlp", "TRANSCRIBE_YTDLP", cands)


def run(
    cmd: list[str],
    *,
    check: bool = True,
    capture: bool = True,
    cwd: str | None = None,
    timeout: int | None = None,
):
    env = os.environ.copy()
    env.setdefault("PYTHONUTF8", "1")
    env.setdefault("PYTHONIOENCODING", "utf-8")
    proc = subprocess.run(
        cmd,
        cwd=cwd,
        capture_output=capture,
        text=True,
        encoding="utf-8",
        errors="replace",
        env=env,
        timeout=timeout,
    )
    if check and proc.returncode != 0:
        tail = ((proc.stderr or "") + "\n" + (proc.stdout or ""))[-500:]
        raise RuntimeError(f"command failed ({proc.returncode}): {' '.join(cmd[:3])}\n{tail}")
    return proc


def mmss(sec: float) -> str:
    sec = max(0, int(round(sec)))
    return f"{sec // 60:02d}:{sec % 60:02d}"


def parse_time(text: str | None) -> float | None:
    if not text:
        return None
    text = text.strip()
    if re.fullmatch(r"\d+(\.\d+)?", text):
        return float(text)
    parts = text.split(":")
    try:
        nums = [float(p) for p in parts]
    except ValueError:
        die(f"时间格式不对：{text}（用 MM:SS 或 HH:MM:SS）")
    if len(nums) == 2:
        return nums[0] * 60 + nums[1]
    if len(nums) == 3:
        return nums[0] * 3600 + nums[1] * 60 + nums[2]
    die(f"时间格式不对：{text}")


def slugify(name: str) -> str:
    s = re.sub(r"[^\w\u4e00-\u9fff-]+", "_", name, flags=re.UNICODE).strip("_")
    return s[:80] or "audio"


def url_like(target: str) -> bool:
    return bool(re.match(r"^https?://", target, re.I)) or bool(BV_RE.fullmatch(target.strip()))


def bili_meta_via_api(bvid: str) -> dict:
    import urllib.request

    url = f"https://api.bilibili.com/x/web-interface/view?bvid={bvid}"
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Referer": "https://www.bilibili.com/"})
    with urllib.request.urlopen(req, timeout=20) as res:
        data = json.load(res)
    if data.get("code") != 0:
        raise RuntimeError(data.get("message") or "bilibili api error")
    d = data["data"]
    return {
        "id": d.get("bvid") or bvid,
        "title": d.get("title") or bvid,
        "uploader": (d.get("owner") or {}).get("name") or "",
        "duration": float(d.get("duration") or 0),
        "url": f"https://www.bilibili.com/video/{d.get('bvid') or bvid}",
    }


def url_metadata(url: str) -> dict:
    # B站优先走公开 API（快、无下载）；失败再交给 yt-dlp。
    m = BV_RE.search(url)
    if m:
        try:
            meta = bili_meta_via_api(m.group(0))
            if meta["duration"] <= 0:
                raise RuntimeError("duration missing")
            return meta
        except Exception:
            pass
    ytdlp = ytdlp_exe()
    r = run(
        [
            ytdlp,
            "--no-playlist",
            "--no-warnings",
            "--skip-download",
            "--print",
            "%(id)s\t%(title)s\t%(duration)s\t%(uploader)s\t%(webpage_url)s",
            url,
        ],
        check=True,
        timeout=120,
    )
    line = [ln for ln in r.stdout.splitlines() if ln.strip()][-1]
    parts = line.split("\t")
    while len(parts) < 5:
        parts.append("")
    vid, title, dur, uploader, webpage = parts[:5]
    try:
        duration = float(dur)
    except ValueError:
        duration = 0.0
    return {
        "id": vid if vid and vid != "NA" else (m.group(0) if m else slugify(title or url)),
        "title": title if title and title != "NA" else (m.group(0) if m else url),
        "uploader": "" if uploader == "NA" else uploader,
        "duration": duration,
        "url": webpage if webpage and webpage != "NA" else url,
    }


def local_metadata(path: Path, title: str | None, ident: str | None) -> dict:
    return {
        "id": ident or slugify(path.stem),
        "title": title or path.stem,
        "uploader": "",
        "duration": 0.0,
        "url": "",
    }


def download_audio(url: str, workdir: Path) -> Path:
    ytdlp = ytdlp_exe()
    out_tpl = str(workdir / "audio.%(ext)s")
    r = run(
        [
            ytdlp,
            "--no-playlist",
            "--no-progress",
            "-f",
            "ba[ext=m4a]/ba/b",
            "-o",
            out_tpl,
            url,
        ],
        check=False,
        timeout=1800,
    )
    files = sorted(workdir.glob("audio.*"))
    if r.returncode != 0 or not files:
        tail = (r.stderr or r.stdout or "")[-500:]
        die(f"下载失败：{tail.strip()}")
    return files[-1]


def to_wav(src: Path, wav: Path) -> float:
    ffmpeg = ffmpeg_exe()
    run(
        [
            ffmpeg,
            "-y",
            "-v",
            "error",
            "-i",
            str(src),
            "-vn",
            "-ac",
            "1",
            "-ar",
            "16000",
            "-c:a",
            "pcm_s16le",
            str(wav),
        ],
        timeout=1200,
    )
    with wave.open(str(wav), "rb") as wf:
        return wf.getnframes() / wf.getframerate()


def detect_silences(wav: Path, duration: float) -> list[tuple[float, float]]:
    cmp = run(
        [
            ffmpeg_exe(),
            "-hide_banner",
            "-nostats",
            "-i",
            str(wav),
            "-af",
            "silencedetect=noise=-35dB:d=0.25",
            "-f",
            "null",
            "-",
        ],
        check=False,
        timeout=600,
    )
    text = (cmp.stderr or "") + "\n" + (cmp.stdout or "")
    out: list[tuple[float, float]] = []
    cur: float | None = None
    for line in text.splitlines():
        m = re.search(r"silence_start:\s*([0-9.]+)", line)
        if m:
            cur = float(m.group(1))
            continue
        m = re.search(r"silence_end:\s*([0-9.]+)", line)
        if m and cur is not None:
            end = float(m.group(1))
            if end > cur:
                out.append((cur, min(end, duration)))
            cur = None
    if cur is not None and duration > cur:
        out.append((cur, duration))
    return out


def plan_chunks(duration: float, silences: list[tuple[float, float]]) -> list[tuple[float, float]]:
    if duration <= 0:
        return []
    chunks: list[tuple[float, float]] = []
    pos = 0.0
    while pos < duration - 0.05:
        if duration - pos <= 29.0:
            chunks.append((pos, duration))
            break
        lo, hi = pos + 8.0, pos + 28.0
        mids = [(a + b) / 2 for a, b in silences if lo <= (a + b) / 2 <= hi]
        cut = max(mids) if mids else pos + 27.0
        chunks.append((pos, cut))
        pos = cut
    # 合并过小的尾巴，但不超过 30 秒
    if len(chunks) >= 2 and chunks[-1][1] - chunks[-1][0] < 1.2:
        if chunks[-1][1] - chunks[-2][0] <= 29.8:
            chunks[-2] = (chunks[-2][0], chunks[-1][1])
            chunks.pop()
    return chunks


def find_model() -> tuple[str, str]:
    env_model = os.environ.get("TRANSCRIBE_MODEL")
    env_tokens = os.environ.get("TRANSCRIBE_TOKENS")
    candidates: list[tuple[Path, Path]] = []
    if env_model and env_tokens:
        candidates.append((Path(env_model), Path(env_tokens)))
    candidates.append((SKILL_DIR / "models" / "model.int8.onnx", SKILL_DIR / "models" / "tokens.txt"))
    # 兼容之前 .asr 工作流留下的模型
    cwd = Path.cwd()
    candidates.append((cwd / ".asr" / "model.int8.onnx", cwd / ".asr" / "tokens.txt"))
    for model, tokens in candidates:
        if model.exists() and tokens.exists():
            return str(model), str(tokens)
    die(
        "找不到 SenseVoice 模型（model.int8.onnx + tokens.txt）。"
        "请放到 skill 的 models/ 目录，或设置 TRANSCRIBE_MODEL/TRANSCRIBE_TOKENS。"
    )


def load_audio(wav: Path):
    import numpy as np

    with wave.open(str(wav), "rb") as wf:
        sr = wf.getframerate()
        n = wf.getnframes()
        data = np.frombuffer(wf.readframes(n), dtype=np.int16).astype(np.float32) / 32768.0
    return data, sr


WINDOW = 29.0
STRONG_END = set("。！？!?")
WEAK_END = set("；;，,")
SKIP = set("。！？!?；;，,、：:”’\"')）】》…— ")


def _next_speech(text: str, start: int) -> int:
    j = start
    while j < len(text) and text[j] in SKIP:
        j += 1
    return j


def recognize(
    wav: Path,
    lang: str,
    threads: int,
) -> list[dict]:
    """SenseVoice with sentence-boundary chunking.

    A 29s window is decoded, then the text is cut at the last sentence
    boundary (or comma) that is safely inside the window; the next window
    starts exactly at the next sentence's first character. This avoids the
    missing-word problem of fixed 30s cuts without needing another VAD.
    """
    import numpy as np
    import sherpa_onnx

    model_path, tokens_path = find_model()
    data, sr = load_audio(wav)
    duration = len(data) / sr
    rec = sherpa_onnx.OfflineRecognizer.from_sense_voice(
        model=model_path,
        tokens=tokens_path,
        num_threads=max(1, threads),
        use_itn=True,
        language=lang,
    )
    segs: list[dict] = []
    pos = 0.0
    while pos < duration - 0.05:
        end = min(duration, pos + WINDOW)
        seg = data[int(pos * sr) : int(end * sr)]
        if seg.size == 0:
            break
        rms = float(np.sqrt(np.mean(seg * seg)))
        if rms < 0.0008:
            pos = end if end < duration else duration
            continue
        stream = rec.create_stream()
        stream.accept_waveform(sr, seg)
        rec.decode_stream(stream)
        text = " ".join((getattr(stream.result, "text", "") or "").split())
        if not text:
            pos = end if end < duration else duration
            continue
        if end >= duration - 0.05:
            segs.append({"start": round(pos, 2), "end": round(duration, 2), "text": text})
            break

        ts = getattr(stream.result, "timestamps", None)
        cut: float | None = None
        piece = text
        if ts is not None and len(ts) == len(text):
            abs_ts = [pos + float(t) for t in ts]
            max_cut = pos + WINDOW - 0.6
            for marks in (STRONG_END, WEAK_END):
                for i in range(len(text) - 1, -1, -1):
                    if text[i] in marks and abs_ts[i] <= max_cut:
                        j = _next_speech(text, i + 1)
                        if j < len(text) and abs_ts[j] > pos + 0.2:
                            piece = text[:j].strip()
                            cut = abs_ts[j]
                            break
                if cut is not None:
                    break
            if cut is None:
                j = len(text) - 1
                while j > 0 and abs_ts[j] > max_cut:
                    j -= 1
                piece = text[: j + 1].strip()
                cut = abs_ts[j + 1] if j + 1 < len(abs_ts) else max_cut
        else:
            cut = pos + 27.0
        if not piece:
            piece = text
        cut = min(max(cut or pos + 27.0, pos + 0.5), end)
        segs.append({"start": round(pos, 2), "end": round(cut, 2), "text": piece})
        pos = cut
    # drop a duplicate segment if the same sentence somehow got decoded twice
    out: list[dict] = []
    for s in segs:
        if out and out[-1]["text"] == s["text"]:
            out[-1]["end"] = s["end"]
        else:
            out.append(s)
    return out


def non_space_len(text: str) -> int:
    return len(re.sub(r"\s+", "", text))


def write_outputs(out_dir: Path, meta: dict, segs: list[dict]) -> dict:
    out_dir.mkdir(parents=True, exist_ok=True)
    ident = meta["id"]
    body = "\n\n".join(s["text"] for s in segs)
    txt_path = out_dir / f"{ident}_语音稿.txt"
    md_path = out_dir / f"{ident}_语音稿.md"
    jsonl_path = out_dir / "transcript.jsonl"
    meta_path = out_dir / "meta.json"
    txt_path.write_text(body + "\n", encoding="utf-8")

    md = [
        f"# {meta['title']} — 语音稿",
        "",
        f"- 视频：[{meta['id']}]({meta.get('url') or meta['id']})",
        f"- UP主：{meta.get('uploader') or '—'}",
        f"- 时长：{mmss(meta.get('duration', 0))}",
        f"- 转写：{meta.get('asr_engine', 'SenseVoice')}（本地自动转写）",
        "- 说明：自动转写可能有同音字，引用关键句前以视频原声/字幕为准。",
        "",
        "## 正文",
        "",
    ]
    for s in segs:
        md.append(f"**[{mmss(s['start'])}]** {s['text']}")
        md.append("")
    md_path.write_text("\n".join(md), encoding="utf-8")

    with jsonl_path.open("w", encoding="utf-8") as fh:
        for s in segs:
            fh.write(json.dumps({"start": s["start"], "end": s["end"], "text": s["text"]}, ensure_ascii=False) + "\n")

    meta = dict(meta)
    meta["files"] = {
        "md": md_path.name,
        "txt": txt_path.name,
        "jsonl": jsonl_path.name,
    }
    meta["chars"] = non_space_len(body)
    meta["segments"] = len(segs)
    meta["transcribed_at"] = meta.get("transcribed_at") or datetime.now().astimezone().isoformat(timespec="seconds")
    meta_path.write_text(json.dumps(meta, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return meta


def load_items(root: Path) -> list[dict]:
    items: list[dict] = []
    if not root.is_dir():
        return items
    for meta_path in sorted(root.glob("*/meta.json")):
        try:
            data = json.loads(meta_path.read_text(encoding="utf-8"))
        except Exception:
            continue
        if not isinstance(data, dict) or not data.get("id"):
            continue
        data["_dir"] = meta_path.parent.name
        items.append(data)
    items.sort(key=lambda x: (x.get("transcribed_at") or "", x.get("id", "")), reverse=True)
    return items


def update_index(root: Path) -> None:
    items = load_items(root)
    payload = {
        "schema": 1,
        "generated_at": datetime.now().astimezone().isoformat(timespec="seconds"),
        "count": len(items),
        "items": [
            {k: v for k, v in it.items() if k != "_dir"} | {"dir": it["_dir"]}
            for it in items
        ],
    }
    (root / "index.json").write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    lines = [
        "# 转录文本稿索引",
        "",
        f"共 {len(items)} 篇；由 `transcribe-to-text` 维护。",
        "",
        "| 视频 | 标题 | UP主 | 时长 | 字数 | 版本 |",
        "|---|---|---|---:|---:|---|",
    ]
    for it in items:
        d = it["_dir"]
        md = f"{d}/{it.get('files', {}).get('md', d + '_语音稿.md')}"
        title = str(it.get("title", "")).replace("|", "\\|")
        uploader = str(it.get("uploader", "")).replace("|", "\\|")
        lines.append(
            f"| [{it['id']}]({md}) | {title} | {uploader or '—'} | {mmss(it.get('duration', 0))} | "
            f"{it.get('chars', 0)} | {it.get('quality', 'asr')} |"
        )
    (root / "INDEX.md").write_text("\n".join(lines) + "\n", encoding="utf-8")


def existing_summary(root: Path, ident: str) -> int:
    out_dir = root / ident
    meta_path = out_dir / "meta.json"
    md = out_dir / f"{ident}_语音稿.md"
    txt = out_dir / f"{ident}_语音稿.txt"
    if meta_path.exists() and md.exists() and txt.exists():
        try:
            m = json.loads(meta_path.read_text(encoding="utf-8"))
        except Exception:
            m = {}
        print(f"exists id={ident} duration={mmss(m.get('duration', 0))} chars={m.get('chars', '?')} segments={m.get('segments', '?')}")
        print(f"md={md}")
        print(f"txt={txt}")
        print("hint=use --force to redo, or `show` to read a slice")
        return 0
    return 1


def cmd_transcribe(args: argparse.Namespace) -> int:
    root = Path(args.out_root).expanduser().resolve()
    root.mkdir(parents=True, exist_ok=True)
    target = args.target.strip()

    # 已转写过的 BV：跳过联网取元数据，直接返回已有结果
    if not args.force:
        early = BV_RE.search(target)
        if early:
            if existing_summary(root, args.id or early.group(0)) == 0:
                return 0

    local = Path(target).expanduser()
    if not url_like(target) and local.exists() and local.is_file():
        meta = local_metadata(local.resolve(), args.title, args.id)
        meta["source_type"] = "local"
        source: Path | None = local.resolve()
        url = target
    else:
        url = target
        if BV_RE.fullmatch(target):
            url = f"https://www.bilibili.com/video/{target}"
        meta = url_metadata(url)
        meta["source_type"] = "bilibili" if BV_RE.search(url) else "url"
        if args.title:
            meta["title"] = args.title
        if args.id:
            meta["id"] = args.id
        source = None

    ident = meta["id"]
    if args.uploader:
        meta["uploader"] = args.uploader
    if not args.force and existing_summary(root, ident) == 0:
        return 0

    out_dir = root / ident
    work_root = root / ".work"
    work_root.mkdir(parents=True, exist_ok=True)
    # 不用 tempfile.mkdtemp：它在 Windows 上会建出仅当前沙箱可访问的目录，
    # 子进程 ffmpeg 可能无法写入；用普通 mkdir 继承父目录权限更稳。
    tmpdir = work_root / f"{ident}_{os.getpid()}_{int(time.time() * 1000)}"
    tmpdir.mkdir(parents=True, exist_ok=True)
    try:
        if source is None:
            source = download_audio(url, tmpdir)
        wav = tmpdir / "audio_16k.wav"
        duration = to_wav(source, wav)
        if args.title:
            meta["title"] = args.title
        meta["duration"] = duration
        meta["language"] = args.lang
        meta["asr_engine"] = "SenseVoice"
        meta["quality"] = "原始ASR"
        segs = recognize(wav, args.lang, args.threads)
        if not segs:
            die("没有识别出任何文本（可能没有人声）")
        if args.max_chars:
            meta["quality"] = "原始ASR（部分）"
            meta["partial"] = True
        meta = write_outputs(out_dir, meta, segs)
    finally:
        shutil.rmtree(tmpdir, ignore_errors=True)
    update_index(root)
    print(f"done id={ident} duration={mmss(meta['duration'])} chars={meta['chars']} segments={meta['segments']}")
    print(f"title={meta['title']} | uploader={meta.get('uploader') or '-'}")
    print(f"md={out_dir / meta['files']['md']}")
    print(f"txt={out_dir / meta['files']['txt']}")
    return 0


def load_segments(root: Path, ident: str) -> list[dict]:
    path = root / ident / "transcript.jsonl"
    if not path.exists():
        die(f"没有找到 {ident} 的 transcript.jsonl：{path}")
    segs = []
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if line:
            segs.append(json.loads(line))
    return segs


def cmd_show(args: argparse.Namespace) -> int:
    root = Path(args.root).expanduser().resolve()
    segs = load_segments(root, args.id)
    start = parse_time(args.start)
    end = parse_time(args.end)
    selected = []
    if args.grep:
        q = args.grep
        selected = [s for s in segs if q in s.get("text", "")]
    else:
        selected = segs
    if start is not None:
        selected = [s for s in selected if s.get("end", 0) >= start]
    if end is not None:
        selected = [s for s in selected if s.get("start", 0) <= end]
    out = []
    used = 0
    for s in selected:
        t = s.get("text", "")
        line = f"[{mmss(s.get('start', 0))}] {t}"
        if used + len(line) > args.max_chars:
            out.append("...(truncated; narrow the range or raise --max-chars)")
            break
        out.append(line)
        used += len(line) + 1
    print("\n".join(out) if out else "(no matching text)")
    return 0


def cmd_list(args: argparse.Namespace) -> int:
    root = Path(args.root).expanduser().resolve()
    items = load_items(root)
    if not items:
        print("(no transcripts)")
        return 0
    for it in items:
        print(
            f"{it['id']} | {mmss(it.get('duration', 0))} | {it.get('chars', 0)}字 | "
            f"{it.get('quality', 'asr')} | {it.get('title', '')}"
        )
    return 0


def cmd_index(args: argparse.Namespace) -> int:
    root = Path(args.root).expanduser().resolve()
    root.mkdir(parents=True, exist_ok=True)
    update_index(root)
    print(f"index updated: {root / 'INDEX.md'} ({len(load_items(root))} items)")
    return 0


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(description="Local transcribe-to-text (SenseVoice)")
    sub = p.add_subparsers(dest="cmd", required=True)

    t = sub.add_parser("transcribe", help="transcribe a URL/BV/local media into transcripts/")
    t.add_argument("target")
    t.add_argument("--out-root", default="transcripts")
    t.add_argument("--id")
    t.add_argument("--title")
    t.add_argument("--uploader")
    t.add_argument("--lang", default="zh")
    t.add_argument("--threads", type=int, default=min(8, os.cpu_count() or 4))
    t.add_argument("--force", action="store_true")
    t.add_argument("--max-chars", type=int, default=None, help=argparse.SUPPRESS)
    t.set_defaults(func=cmd_transcribe)

    s = sub.add_parser("show", help="print a bounded slice of an existing transcript")
    s.add_argument("id")
    s.add_argument("--root", default="transcripts")
    s.add_argument("--from", dest="start")
    s.add_argument("--to", dest="end")
    s.add_argument("--grep")
    s.add_argument("--max-chars", type=int, default=2500)
    s.set_defaults(func=cmd_show)

    l = sub.add_parser("list", help="list transcripts")
    l.add_argument("--root", default="transcripts")
    l.set_defaults(func=cmd_list)

    i = sub.add_parser("index", help="rebuild INDEX.md and index.json")
    i.add_argument("--root", default="transcripts")
    i.set_defaults(func=cmd_index)
    return p


def main() -> int:
    argv = sys.argv[1:]
    commands = {"transcribe", "show", "list", "index"}
    if argv and argv[0] not in commands and argv[0] not in {"-h", "--help"}:
        argv = ["transcribe"] + argv
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        return args.func(args)
    except KeyboardInterrupt:
        return 130
    except Exception as e:
        print(f"ERROR: {e}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
