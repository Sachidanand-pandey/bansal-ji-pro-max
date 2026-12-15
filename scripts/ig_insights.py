"""Instagram Reels weekly insights tracker, 2-week slot analyzer, and first-hour comment replier."""

from __future__ import annotations

import csv
import json
import re
import urllib.parse
from datetime import datetime, timedelta, timezone
from pathlib import Path

from scripts.trending_seo import classify_episode_topic

ROOT = Path(__file__).resolve().parent.parent
IST = timezone(timedelta(hours=5, minutes=30))
DEFAULT_CSV_PATH = ROOT / "reports" / "ig_weekly_insights.csv"
DEFAULT_MD_PATH = ROOT / "reports" / "ig_weekly_insights.md"
TOPIC_PERF_PATH = ROOT / "scenes" / "topic_performance.json"
REPLIED_CACHE_PATH = ROOT / ".cache" / "ig_replied_comments.json"


def _parse_ig_timestamp(ts_raw: str) -> datetime | None:
    s = str(ts_raw or "").strip()
    if not s:
        return None
    normalized = s.replace("Z", "+00:00")
    if len(normalized) > 5 and normalized[-5] in ("+", "-") and ":" not in normalized[-5:]:
        normalized = f"{normalized[:-2]}:{normalized[-2:]}"
    try:
        dt = datetime.fromisoformat(normalized)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt.astimezone(IST)
    except Exception:
        return None


def _fetch_media_insights(base: str, token: str, media_id: str, http_json_fn) -> dict:
    """Fetch views, avg watch time, shares, saves, likes, comments with v22+/legacy metric fallback."""
    metric_sets = [
        "views,reach,likes,comments,shares,saved,ig_reels_avg_watch_time,ig_reels_video_view_total_time",
        "plays,reach,likes,comments,shares,saved,ig_reels_avg_watch_time",
        "views,reach,shares,saved",
    ]
    parsed: dict[str, float] = {}
    for metrics in metric_sets:
        try:
            q = urllib.parse.urlencode({"metric": metrics, "access_token": token})
            res = http_json_fn(f"{base}/{media_id}/insights?{q}", method="GET", timeout=30)
            for item in res.get("data", []) or []:
                name = str(item.get("name", "")).strip()
                vals = item.get("values") or []
                if name and vals and isinstance(vals[0], dict):
                    parsed[name] = float(vals[0].get("value") or 0)
            if parsed:
                break
        except Exception:
            continue
    return parsed


def fetch_reels_insights(limit: int = 30) -> list[dict]:
    """Fetch recent Instagram Reels and their Insights (views, avg watch time, shares)."""
    from upload_instagram import _graph_config, _http_json

    base, _version, user_id, token = _graph_config()
    q = urllib.parse.urlencode({
        "fields": "id,caption,media_type,media_product_type,timestamp,permalink,like_count,comments_count",
        "limit": str(max(1, min(limit, 50))),
        "access_token": token,
    })
    res = _http_json(f"{base}/{user_id}/media?{q}", method="GET", timeout=30)

    rows: list[dict] = []
    for item in res.get("data", []) or []:
        mtype = str(item.get("media_type", "")).upper()
        prod = str(item.get("media_product_type", "")).upper()
        if prod and prod != "REELS":
            continue
        if not prod and mtype not in ("VIDEO", "REELS"):
            continue

        mid = str(item.get("id", "")).strip()
        if not mid:
            continue
        caption = str(item.get("caption", "")).strip()
        hook = caption.splitlines()[0].strip() if caption else ""
        dt_ist = _parse_ig_timestamp(str(item.get("timestamp", "")))

        ins = _fetch_media_insights(base, token, mid, _http_json)
        views = int(ins.get("views") or ins.get("plays") or 0)
        shares = int(ins.get("shares") or 0)
        saves = int(ins.get("saved") or 0)
        likes = int(ins.get("likes") or item.get("like_count") or 0)
        comments = int(ins.get("comments") or item.get("comments_count") or 0)
        avg_watch_ms = float(ins.get("ig_reels_avg_watch_time") or 0.0)
        avg_watch_sec = round(avg_watch_ms / 1000.0, 2) if avg_watch_ms > 100 else round(avg_watch_ms, 2)
        share_rate = round((shares / views) * 100.0, 2) if views > 0 else 0.0

        topic_id = classify_episode_topic(title=hook, yt_title=caption)["primary"]["id"]
        rows.append({
            "media_id": mid,
            "date_ist": dt_ist.date().isoformat() if dt_ist else "",
            "time_ist": dt_ist.strftime("%H:%M") if dt_ist else "",
            "slot_hour_ist": f"{dt_ist.hour:02d}:00 IST" if dt_ist else "unknown",
            "topic_id": topic_id,
            "hook": hook[:90],
            "views": views,
            "avg_watch_time_sec": avg_watch_sec,
            "shares": shares,
            "saves": saves,
            "likes": likes,
            "comments": comments,
            "share_rate_pct": share_rate,
            "permalink": str(item.get("permalink", "")),
        })
    return rows


def generate_insights_report(
    limit: int = 30,
    csv_path: Path = DEFAULT_CSV_PATH,
    md_path: Path = DEFAULT_MD_PATH,
    perf_path: Path = TOPIC_PERF_PATH,
) -> dict:
    """Save weekly Reels Insights (views, watch time, shares), topic share weights, and 2-week slot advice."""
    rows = fetch_reels_insights(limit=limit)
    csv_path.parent.mkdir(parents=True, exist_ok=True)
    md_path.parent.mkdir(parents=True, exist_ok=True)
    perf_path.parent.mkdir(parents=True, exist_ok=True)

    fieldnames = [
        "date_ist", "time_ist", "media_id", "topic_id", "hook",
        "views", "avg_watch_time_sec", "shares", "saves", "likes",
        "comments", "share_rate_pct", "permalink",
    ]
    with csv_path.open("w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=fieldnames)
        writer.writeheader()
        for r in rows:
            writer.writerow({k: r.get(k, "") for k in fieldnames})

    # Topic aggregation ("make more of whatever gets shared")
    topic_stats: dict[str, dict] = {}
    slot_stats: dict[str, dict] = {}
    dates: list[datetime] = []
    for r in rows:
        tid = r["topic_id"]
        ts = topic_stats.setdefault(tid, {"count": 0, "views": 0, "shares": 0, "watch_sum": 0.0})
        ts["count"] += 1
        ts["views"] += r["views"]
        ts["shares"] += r["shares"]
        ts["watch_sum"] += r["avg_watch_time_sec"]

        slot = r["slot_hour_ist"]
        ss = slot_stats.setdefault(slot, {"count": 0, "views": 0, "shares": 0, "watch_sum": 0.0})
        ss["count"] += 1
        ss["views"] += r["views"]
        ss["shares"] += r["shares"]
        ss["watch_sum"] += r["avg_watch_time_sec"]

        if r["date_ist"]:
            try:
                dates.append(datetime.fromisoformat(r["date_ist"]))
            except Exception:
                pass

    max_avg_shares = max((v["shares"] / max(1, v["count"]) for v in topic_stats.values()), default=0.0)
    topic_weights: dict[str, float] = {}
    ranked_topics: list[dict] = []
    for tid, st in topic_stats.items():
        cnt = max(1, st["count"])
        avg_shares = st["shares"] / cnt
        avg_views = st["views"] / cnt
        avg_watch = st["watch_sum"] / cnt
        weight = round((avg_shares / max_avg_shares) * 3.0, 3) if max_avg_shares > 0 else 0.0
        topic_weights[tid] = weight
        ranked_topics.append({
            "topic_id": tid,
            "reels": cnt,
            "avg_views": round(avg_views, 1),
            "avg_watch_time_sec": round(avg_watch, 2),
            "avg_shares": round(avg_shares, 2),
            "total_shares": st["shares"],
            "weight": weight,
        })
    ranked_topics.sort(key=lambda x: (x["avg_shares"], x["avg_views"]), reverse=True)

    ranked_slots: list[dict] = []
    for slot, st in slot_stats.items():
        if slot == "unknown":
            continue
        cnt = max(1, st["count"])
        ranked_slots.append({
            "slot": slot,
            "reels": cnt,
            "avg_views": round(st["views"] / cnt, 1),
            "avg_shares": round(st["shares"] / cnt, 2),
            "avg_watch_time_sec": round(st["watch_sum"] / cnt, 2),
        })
    ranked_slots.sort(key=lambda x: (x["avg_views"], x["avg_shares"]), reverse=True)

    span_days = (max(dates) - min(dates)).days + 1 if len(dates) >= 2 else len(dates)
    best_slot = ranked_slots[0]["slot"] if ranked_slots else "08:00 IST"
    slot_status = (
        f"2-week window ready ({span_days} days tracked) -> Best performing slot: **{best_slot}**"
        if span_days >= 14
        else f"Tracking in progress ({span_days}/14 days) -> Keep consistent daily slot; current top slot: **{best_slot}**"
    )

    perf_payload = {
        "updated_at_ist": datetime.now(IST).strftime("%Y-%m-%d %H:%M IST"),
        "span_days": span_days,
        "best_slot_ist": best_slot,
        "topic_weights": topic_weights,
        "top_shared_topics": [t["topic_id"] for t in ranked_topics[:5]],
    }
    perf_path.write_text(json.dumps(perf_payload, ensure_ascii=False, indent=2), encoding="utf-8")

    md_lines = [
        "# Instagram Reels Weekly & 2-Week Insights Report",
        "",
        f"Updated: {perf_payload['updated_at_ist']} | Reels analyzed: {len(rows)}",
        f"Posting Slot Check: {slot_status}",
        "",
        "## Most Shared Topics (Auto-boosted for upcoming reels)",
        "| Topic | Reels | Avg Shares | Avg Views | Avg Watch Time (s) |",
        "| --- | ---: | ---: | ---: | ---: |",
    ]
    for t in ranked_topics:
        md_lines.append(
            f"| `{t['topic_id']}` | {t['reels']} | {t['avg_shares']} | {t['avg_views']} | {t['avg_watch_time_sec']} |"
        )
    md_lines.extend([
        "",
        "## Reel-by-Reel Breakdown",
        "| Date (IST) | Time | Topic | Views | Watch Time (s) | Shares | Hook |",
        "| --- | --- | --- | ---: | ---: | ---: | --- |",
    ])
    for r in rows:
        hook_clean = r["hook"].replace("|", " ")
        md_lines.append(
            f"| {r['date_ist']} | {r['time_ist']} | `{r['topic_id']}` | {r['views']} | "
            f"{r['avg_watch_time_sec']} | {r['shares']} | {hook_clean} |"
        )
    md_path.write_text("\n".join(md_lines) + "\n", encoding="utf-8")

    return {
        "reels_count": len(rows),
        "csv_path": csv_path,
        "md_path": md_path,
        "perf_path": perf_path,
        "best_slot_ist": best_slot,
        "span_days": span_days,
        "top_shared_topics": perf_payload["top_shared_topics"],
    }


def _build_first_hour_reply(comment_text: str, username: str = "") -> str:
    low = (comment_text or "").lower()
    mention = f"@{username} " if username else ""
    if any(w in low for w in ("exposure", "0%", "5%")):
        return f"{mention}Malik Ji ne exposure ke saath 1 Parle-G bhi approve kar diya hai 😂🔥"
    if any(w in low for w in ("salary", "sms", "emi")):
        return f"{mention}1 tarikh ko bank SMS se zyada Malik Ji ka 'Keep Hustling' darr lagta hai 😭💸"
    if any(w in low for w in ("wfh", "office", "goa")):
        return f"{mention}Camera off rakho warna Malik Ji 360 room tour maang lenge 😂💻"
    if any(w in low for w in ("monday", "chhutti", "kaam", "9:01")):
        return f"{mention}Monday 9:01 pe biometric nahi, sukoon cut hota hai 😭⏰"
    if any(w in low for w in ("malik", "bunty", "goli", "chacha", "shruti", "kajal", "monty")):
        return f"{mention}Chacha Ji aur Bunty dono aapke saath hain, kal naya kaand dekho 😂🔔"
    return f"{mention}Haha bilkul sahi pakda 😂 Roz subah naya episode aata hai, stay tuned! 🔔"


def reply_first_hour_comments(
    max_age_minutes: int = 90,
    dry_run: bool = False,
    cache_path: Path = REPLIED_CACHE_PATH,
) -> int:
    """Reply to unanswered Instagram comments on Reels posted within the first ~1 hour."""
    from upload_instagram import _graph_config, _http_json

    base, _version, user_id, token = _graph_config()
    me_q = urllib.parse.urlencode({"fields": "id,username", "access_token": token})
    me_info = _http_json(f"{base}/me?{me_q}" if "graph.instagram.com" in base else f"{base}/{user_id}?{me_q}", method="GET", timeout=30)
    own_username = str(me_info.get("username", "")).strip().lower()

    replied_ids: set[str] = set()
    if cache_path.exists():
        try:
            replied_ids = set(json.loads(cache_path.read_text(encoding="utf-8")).get("replied_ids", []))
        except Exception:
            replied_ids = set()

    q = urllib.parse.urlencode({
        "fields": "id,caption,timestamp,media_product_type",
        "limit": "10",
        "access_token": token,
    })
    media_list = _http_json(f"{base}/{user_id}/media?{q}", method="GET", timeout=30).get("data", []) or []
    now_ist = datetime.now(IST)
    replied_count = 0

    for m in media_list:
        dt_ist = _parse_ig_timestamp(str(m.get("timestamp", "")))
        if dt_ist and (now_ist - dt_ist) > timedelta(minutes=max_age_minutes):
            continue
        mid = str(m.get("id", "")).strip()
        if not mid:
            continue
        cq = urllib.parse.urlencode({
            "fields": "id,text,username,timestamp,replies{id,username}",
            "limit": "50",
            "access_token": token,
        })
        comments = _http_json(f"{base}/{mid}/comments?{cq}", method="GET", timeout=30).get("data", []) or []
        for c in comments:
            cid = str(c.get("id", "")).strip()
            c_user = str(c.get("username", "")).strip()
            c_text = str(c.get("text", "")).strip()
            if not cid or cid in replied_ids or (own_username and c_user.lower() == own_username):
                continue
            existing_replies = (c.get("replies") or {}).get("data") or []
            if own_username and any(str(r.get("username", "")).strip().lower() == own_username for r in existing_replies):
                replied_ids.add(cid)
                continue

            reply_msg = _build_first_hour_reply(c_text, username=c_user)
            if dry_run:
                print(f"[Dry-Run IG Reply] {cid} (@{c_user}: '{c_text}') -> '{reply_msg}'")
            else:
                _http_json(
                    f"{base}/{cid}/replies",
                    method="POST",
                    form_data={"message": reply_msg, "access_token": token},
                    timeout=30,
                )
                print(f"[IG Reply] Replied to @{c_user or cid}: '{reply_msg}'", flush=True)
            replied_ids.add(cid)
            replied_count += 1

    if not dry_run:
        cache_path.parent.mkdir(parents=True, exist_ok=True)
        cache_path.write_text(json.dumps({"replied_ids": sorted(replied_ids)[-1000:]}, indent=2), encoding="utf-8")
    return replied_count
