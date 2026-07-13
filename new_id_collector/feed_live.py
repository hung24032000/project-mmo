"""Entry script for the LIVE-feed username crawler ("lay tu feed live").

Replays the recorded human flow on each cycle:
  ve home -> bam nut LIVE -> tap qua man preview -> (moi room) tap avatar
  doc username tu panel -> tap ra ngoai dong panel -> hat len sang live ke.

Usernames are inserted into PostgreSQL (source=feed) so the old
scanner picks them up on its next cycle. Implementation: LiveCrawler in
new_id_collector/live_crawler.py.
"""

from new_id_collector.live_crawler import main

if __name__ == "__main__":
    main()
