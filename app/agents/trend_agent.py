import feedparser
from urllib.parse import quote
from app.config import settings

class TrendAgent:
    # Google Trends RSS is an unofficial feed endpoint; treat it as a discovery signal,
    # not a complete or guaranteed ranking. Configure country via GEO.
    def discover(self, geo: str = "IN", limit: int = 20) -> list[dict]:
        url = f"https://trends.google.com/trending/rss?geo={quote(geo)}"
        feed = feedparser.parse(url)
        items = []
        for entry in feed.entries[:limit]:
            title = getattr(entry, "title", "").strip()
            if title:
                items.append({
                    "topic": title,
                    "source": "google_trends_rss",
                    "source_url": getattr(entry, "link", None),
                    "summary": getattr(entry, "summary", "")[:2000],
                    "score": 1.0,
                })
        if not items and settings.youtube_api_key:
            items.extend(self._youtube_discovery(limit))
        return items

    def _youtube_discovery(self, limit: int) -> list[dict]:
        from googleapiclient.discovery import build
        yt = build("youtube", "v3", developerKey=settings.youtube_api_key)
        result = yt.videos().list(
            part="snippet,statistics", chart="mostPopular", regionCode="IN",
            maxResults=min(limit, 50)
        ).execute()
        return [{
            "topic": item["snippet"]["title"],
            "source": "youtube_most_popular",
            "source_url": f"https://www.youtube.com/watch?v={item['id']}",
            "summary": item["snippet"].get("description", "")[:2000],
            "score": float(item.get("statistics", {}).get("viewCount", 0) or 0),
        } for item in result.get("items", [])]
