# Permanent EARL working rules

Owner directive, 2026-11-27: prefer substantial, approximately one-hour engineering batches; do not stop after a small result or repeatedly ask the owner to continue. Use available execution time efficiently, chain independent work, preserve completed work, and checkpoint verified results. The one-hour target is a work-batch objective, not a claim that a chat session or scheduled run can guarantee uninterrupted execution for 60 minutes.

- Focus on actual binary reverse engineering, original ARM behavior, resource extraction, state structures and mechanics recovery, then native differential tests. GUI footage is supporting evidence only, not the goal.
- Resume from latest verified private Drive checkpoint; never repeat completed work without a specific regression reason.
- Run private analysis locally with Drive connector access; use GitHub Actions for general code and tests. Do not expose original files, firmware, proprietary resources or private analysis in public GitHub logs or commits. Do not require Google Cloud credentials or user-managed secrets.
- Execute large batches, save results incrementally to private Drive, and report only verifiable findings and blockers. Include the latest real emulator screenshot when available, clearly distinguishing previous captures from new ones.
- Do not generate an APK unless a significant release milestone warrants it. Preserve main and existing work.
- No hallucinated parity, completion claims, or invented screenshots. No need for repeated owner prompts when automation or an active execution session can continue safely.
