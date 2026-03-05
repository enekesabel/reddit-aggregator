from __future__ import annotations

import os
import time

import pytest

from reddit_browser_cli.cli import main


@pytest.mark.skipif(os.getenv("REDDIT_CHAT_LIVE_TEST") != "1", reason="Set REDDIT_CHAT_LIVE_TEST=1 to run live chat integration")
def test_live_list_rooms_with_authenticated_profile() -> None:
    profile_dir = os.getenv("REDDIT_AUTH_PROFILE_DIR")
    if not profile_dir:
        pytest.skip("Set REDDIT_AUTH_PROFILE_DIR to an authenticated profile path.")

    rc = main(
        [
            "list-rooms",
            "--profile-dir",
            profile_dir,
            "--session",
            f"reddit-chat-live-{int(time.time())}",
        ]
    )
    assert rc == 0
