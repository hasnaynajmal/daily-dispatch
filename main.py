import asyncio
import logging
import sys

from apscheduler.schedulers.blocking import BlockingScheduler
from dotenv import load_dotenv

from graph import build_graph
from nodes.notify_telegram import send_alert
from state import PosterState

load_dotenv()

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s — %(message)s",
)
logger = logging.getLogger(__name__)


def _failure_reason(result: dict) -> str | None:
    """Explain why nothing was sent, or None if the post went out."""
    if result.get("telegram_status") == "sent":
        return None
    if not result.get("news_results"):
        return "fetched 0 articles from the news feeds"
    if not result.get("ranked_article"):
        return "ranking returned no article"
    if result.get("review_feedback") != "PASS":
        return f"reviewer rejected all drafts. Last feedback: {result.get('review_feedback', '')}"
    return "Telegram send failed"


def run_pipeline() -> bool:
    """Run once. Returns True if the post was sent; alerts on Telegram if not."""
    logger.info("Daily pipeline starting…")
    graph = build_graph()
    initial_state: PosterState = {
        "news_results": [],
        "ranked_article": {},
        "draft_post": "",
        "review_feedback": "",
        "retry_count": 0,
        "telegram_status": "",
        "linkedin_status": "",
    }
    try:
        result = graph.invoke(initial_state)
    except Exception as exc:
        logger.exception("Pipeline crashed.")
        send_alert(f"⚠️ Daily Dispatch failed: {type(exc).__name__}: {exc}"[:1000])
        return False

    logger.info(
        "Pipeline finished. Telegram: %s | LinkedIn: %s",
        result.get("telegram_status"),
        result.get("linkedin_status"),
    )
    reason = _failure_reason(result)
    if reason:
        logger.error("No post sent: %s", reason)
        send_alert(f"⚠️ Daily Dispatch sent nothing today: {reason}"[:1000])
        return False
    return True


if __name__ == "__main__":
    if "--once" in sys.argv or "--test" in sys.argv:
        logger.info("Running pipeline once.")
        sys.exit(0 if run_pipeline() else 1)
    else:
        scheduler = BlockingScheduler(timezone="UTC")
        scheduler.add_job(run_pipeline, "cron", hour=8, minute=0)
        logger.info("Scheduler started. Pipeline will run daily at 08:00 UTC.")
        try:
            scheduler.start()
        except (KeyboardInterrupt, SystemExit):
            logger.info("Scheduler stopped.")