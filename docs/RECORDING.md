# Recording Runbook - 3-minute demo video

Companion to `VIDEO_SCRIPT.md`. Goal: a 2:45 video that proves the project runs on QNX,
explains the diagnosis, and shows the before/after.

## 15 minutes before recording

- [ ] QNX VM running: `IMAGE_DIR=~/qnx-qemu/qemu QEMU_KVM=1 scripts/boot-qemu.sh` (WSL), SSH reachable on port 2222.
- [ ] Two terminals open, font >= 16 px, dark theme:
  - Terminal A: WSL Ubuntu (capture)
  - Terminal B: PowerShell in `deadline-doctor/` (analysis)
- [ ] Browser with `sem.html` / `compare.html` pre-generated and zoomed 100%.
- [ ] Close notifications (Windows Focus mode), hide the taskbar clock if you care, close personal tabs.
- [ ] Delete any stale `*.html` from the repo root so the fresh ones are unambiguous.
- [ ] Mic test and a 10-second sample recording.
- [ ] Do a dry run of the capture once (it takes ~15 s) so nobody waits on camera.

## The commands on camera

Capture + decode + analyze, one command per terminal:

```powershell
# Terminal B (Windows): captures on QNX, decodes, analyzes, opens the report
.\scripts\demo-session.ps1 -Variant sem
```

Then the fix:

```powershell
.\scripts\demo-session.ps1 -Variant mutex-pi
.\scripts\demo-session.ps1 -Compare -NoOpen
```

If the VM is already up and you want the raw capture only:

```sh
# Terminal A (WSL)
scripts/demo-capture.sh sem 6
```

## OBS settings

| Setting | Value |
|---|---|
| Base / output resolution | 1920x1080 (or 2560x1440 if your screen is big) |
| FPS | 60 (30 is fine) |
| Recording format | MKV (remux to MP4 after), CQP 18-20 |
| Encoder | hardware (NVENC/QSV) if available, else x264 fast |
| Audio | one mic track, 48 kHz, desktop audio low or muted |
| Scene | display capture full screen; zoom the terminal to ~110% |

## Recording order (record in beats, edit after)

1. **Hook + problem** (0:00-0:30): voiceover over the inversion animation / report.
2. **QNX proof** (0:30-0:50): show the booted guest (`ssh -p 2222 qnxuser@127.0.0.1`, `uname -a`), then run the capture.
3. **Diagnosis** (0:50-1:50): the report: verdict, timeline, episode card. Scroll slowly.
4. **Fix + proof** (1:50-2:20): `-Variant mutex-pi`, then `-Compare`, show 123 -> 0.
5. **Breadth + close** (2:20-2:55): server chain, sporadic, codelab, repo URL.

## Do / Don't

- DO show real terminal output; never fake a number.
- DO say "in QEMU" once, and "relative evidence" if you show latencies.
- DON'T claim APS (removed in 8.0), certification, or absolute microsecond guarantees.
- DON'T leave dead air; cut waits 4-8x and badge the speed-up.
- DON'T exceed 2:59; judges stop at 3:00.
- DON'T show personal paths/emails if avoidable.

## Post-production checklist

- [ ] Duration <= 2:59
- [ ] Every number on screen matches the report
- [ ] Captions for the four key numbers (123 -> 0, 27.1 ms -> 1.8 ms, 1.09 s -> 0)
- [ ] No copyrighted music
- [ ] YouTube: public, title + description with repo link, thumbnail uploaded
