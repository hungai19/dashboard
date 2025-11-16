
import os
from datetime import datetime
from googleapiclient.discovery import build
import psycopg2
from dotenv import load_dotenv

# Load environment variables from .env file
load_dotenv()

YOUTUBE_API_KEY = os.getenv("YOUTUBE_API_KEY")
DB_HOST = os.getenv("DB_HOST")
DB_NAME = os.getenv("DB_NAME")
DB_USER = os.getenv("DB_USER")
DB_PASSWORD = os.getenv("DB_PASSWORD")

def get_db_conn():
    """Establishes a connection to the PostgreSQL database."""
    conn = psycopg2.connect(
        host=DB_HOST,
        dbname=DB_NAME,
        user=DB_USER,
        password=DB_PASSWORD
    )
    return conn

def fetch_trending_videos():
    """Fetches trending videos from the YouTube Data API."""
    youtube = build("youtube", "v3", developerKey=YOUTUBE_API_KEY)

    region_codes = ["VN", "US", None]  # None for Global
    all_videos = []

    for region_code in region_codes:
        request = youtube.videos().list(
            part="snippet,statistics",
            chart="mostPopular",
            regionCode=region_code,
            maxResults=50
        )

        while request:
            response = request.execute()
            all_videos.extend(response.get("items", []))
            request = youtube.videos().list_next(request, response)

    return all_videos

def calculate_metrics(videos):
    """Calculates custom KPI metrics for each video."""
    calculated_videos = []
    for video in videos:
        # Basic info from snippet
        video_id = video["id"]
        published_at = datetime.fromisoformat(video["snippet"]["publishedAt"].replace("Z", "+00:00"))
        title = video["snippet"]["title"]
        channel_title = video["snippet"]["channelTitle"]
        category_id = video["snippet"]["categoryId"]

        # Basic stats
        view_count = int(video["statistics"].get("viewCount", 0))
        like_count = int(video["statistics"].get("likeCount", 0))
        comment_count = int(video["statistics"].get("commentCount", 0))

        # A. Engagement Rate
        engagement_rate = (like_count + comment_count) / view_count * 100 if view_count > 0 else 0

        # B. Viral Velocity
        hours_since_published = (datetime.now(published_at.tzinfo) - published_at).total_seconds() / 3600
        viral_velocity = view_count / hours_since_published if hours_since_published > 0 else 0

        # C. Competition Index
        comment_to_view_ratio = comment_count / view_count if view_count > 0 else 0
        if comment_to_view_ratio > 0.05:
            competition_index = "High"
        elif comment_to_view_ratio > 0.01:
            competition_index = "Medium"
        else:
            competition_index = "Low"

        # D. Category and Niche Topic Mapping (Simple Example)
        main_category = f"Category ID: {category_id}" # Placeholder
        niche_topic = "General"
        if category_id == "24" and "gaming" in title.lower():
            niche_topic = "Gaming"

        calculated_videos.append({
            "video_id": video_id,
            "published_at": published_at,
            "title": title,
            "channel_title": channel_title,
            "category_id": category_id,
            "raw_views": view_count,
            "raw_likes": like_count,
            "raw_comments": comment_count,
            "engagement_rate": engagement_rate,
            "viral_velocity": viral_velocity,
            "competition_index": competition_index,
            "main_category": main_category,
            "niche_topic": niche_topic
        })
    return calculated_videos

def insert_data_to_postgres(videos):
    """Inserts or updates video data in the PostgreSQL database."""
    conn = get_db_conn()
    cursor = conn.cursor()

    upsert_query = """
    INSERT INTO youtube_trending_videos (
        video_id, published_at, title, channel_title, category_id,
        raw_views, raw_likes, raw_comments, engagement_rate, viral_velocity,
        competition_index, main_category, niche_topic
    ) VALUES (
        %(video_id)s, %(published_at)s, %(title)s, %(channel_title)s, %(category_id)s,
        %(raw_views)s, %(raw_likes)s, %(raw_comments)s, %(engagement_rate)s, %(viral_velocity)s,
        %(competition_index)s, %(main_category)s, %(niche_topic)s
    )
    ON CONFLICT (video_id) DO UPDATE SET
        raw_views = EXCLUDED.raw_views,
        raw_likes = EXCLUDED.raw_likes,
        engagement_rate = EXCLUDED.engagement_rate,
        viral_velocity = EXCLUDED.viral_velocity;
    """

    try:
        cursor.executemany(upsert_query, videos)
        conn.commit()
    except Exception as e:
        conn.rollback()
        print(f"An error occurred: {e}")
    finally:
        cursor.close()
        conn.close()

if __name__ == "__main__":
    print("Fetching trending videos...")
    raw_videos = fetch_trending_videos()

    print("Calculating custom metrics...")
    calculated_videos = calculate_metrics(raw_videos)

    print("Inserting data into PostgreSQL...")
    insert_data_to_postgres(calculated_videos)

    print("Data ingestion complete.")
