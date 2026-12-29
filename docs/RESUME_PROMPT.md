# Resume prompt (paste this into Claude Code on the Mac mini)

Run `claude` inside the cloned `iBeto` folder and paste the block below as the first message.

---

We continue **iBeto** on this Mac mini; until now the work was on the Mac Studio (96 GB). Read `docs/MAC_MINI.md` first, then the end of
`docs/research/pdf_chat_computer_plan_2026-12-22.md` (from "Next: a talk, not a reading").

Before any new work:
1. Check that we are on `feature/pdf-chat-talk`, level with origin, and that `uv run pytest -q` passes.
2. This Mac is an M2 with 8 GB: PDF chat with voice does not fit (`docs/MAC_MINI.md`, "Memory"). Do not start it.
3. Run `./scripts/setup_pdf.sh`, ask one typed question with `./scripts/ibeto --pdf FILE`, and measure the time to the first word and the swap used.

Then tell me what you found and let me choose the next step.
