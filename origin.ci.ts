import { origin } from "@origin/ci";

origin({
  on: { pull_request: true, push: { branches: ["main"] } },
  jobs: {
    calendar: {
      inputs: ["content/**", "casa_pipeline/**", "tests/**", "assets/music/**", "render_reel.py"],
      steps: ["python3 -m unittest tests/test_calendar.py tests/test_due_post.py tests/test_reel_music.py"],
    },
  },
});
