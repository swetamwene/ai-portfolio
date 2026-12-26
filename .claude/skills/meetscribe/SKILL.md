---
name: meetscribe
description: Build or change the MeetScribe audio transcription and summary app in apps/meetscribe.
---
# MeetScribe: meetings to actions

Upload a recording and get a transcript, summary, decisions and action items.

Follow CLAUDE.md. Code lives in `apps/meetscribe/`. DB schema: `meetscribe`.

## Stack
FastAPI, Groq hosted Whisper, Supabase Storage + Postgres + Realtime, Gemini, Next.js.

## Build order
1. Direct-to-storage upload with duration and size limits.
2. Job state machine: uploaded, transcribing, summarising, done, failed.
3. Chunk long audio within provider limits and merge timestamps.
4. Structured summary; each action item links to a timestamp.
5. Search, export and delete.

## Data model
- meetings(id, session_id, state, audio_path)
- segments(meeting_id, start_s, end_s, text)
- actions(meeting_id, text, owner, due, start_s)

## API
- POST /v1/uploads
- POST /v1/meetings/{id}/process
- GET /v1/meetings/{id}
- DELETE /v1/meetings/{id}

## Animated frontend
- Waveform that follows playback; action cards jump to their moment.

## Deployment notes
- No ffmpeg-heavy work in functions: split in the browser. Check current provider file limits.
- Auto-delete uploads after 24 hours; show a consent notice. Use self-recorded demo audio.

## Tests and evals (required to call it done)
- State-machine and retry tests.
- Word error rate on a few hand-checked clips; action item precision.

## Interview talking points
- State machines
- Retries
- Privacy of audio
- Measuring transcription quality
