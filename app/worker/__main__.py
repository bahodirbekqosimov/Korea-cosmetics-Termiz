"""Fon jarayoni: `python -m app.worker`.

- har kuni 00:00 da (Toshkent) va ishga tushganda TOP ballni qayta hisoblaydi;
- videolarni navbat bo'yicha HLS'ga aylantiradi (app/worker/video.py);
- e'lonlarni yuboradi va sevimli mahsulot sotuvga qaytganini xabar qiladi (app/worker/notify.py).
"""

import asyncio
import logging

from app.core.db import SessionLocal
from app.core.timeutil import next_tashkent_midnight, now
from app.services.popularity import recompute_scores
from app.worker import notify, video

logger = logging.getLogger("worker")
RETRY_SECONDS = 60


async def daily_scores() -> None:
    while True:
        try:
            async with SessionLocal() as db:
                await recompute_scores(db)
            logger.info("TOP ball qayta hisoblandi")
            delay = (next_tashkent_midnight() - now()).total_seconds() + 1
        except Exception:
            logger.exception("TOP ballni hisoblab bo'lmadi, %s s dan keyin qayta", RETRY_SECONDS)
            delay = RETRY_SECONDS
        await asyncio.sleep(delay)


async def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(message)s")
    await asyncio.gather(daily_scores(), video.run_forever(), notify.run_forever())


if __name__ == "__main__":
    asyncio.run(main())
