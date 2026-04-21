# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Commands

```bash
# Run the development server
python manage.py runserver

# Apply migrations
python manage.py migrate

# Run tests
python manage.py test

# Run a single test
python manage.py test recordings.tests.TestClassName.test_method_name

# Test NAS connectivity directly
python list_nas_folders.py
```

## Architecture

This is a Django 5 app (`nas_recordings` project, `recordings` app) that browses and streams WAV call recordings stored on a Synology NAS via SMB/CIFS.

**NAS access** (`recordings/nas_client.py`):
- All SMB connections go through `smbclient` (the `smbprotocol` library).
- `_ensure_session()` / `ensure_session()` registers an SMB session using credentials from `settings.NAS_CONFIG`.
- `get_recordings_for_day()` scans a day folder, parses each WAV filename, then fetches WAV header data for all files **in parallel** (up to 20 threads via `ThreadPoolExecutor`) to extract duration without downloading the full file.
- Filename format: `YYYYMMDDHHmmSS-<unique_id>-<extension>-<customer>-<direction>.wav`

**Serving audio** (`recordings/views.serve_recording`):
- WAV files are loaded fully into memory on first request, then cached in Django's in-process `LocMemCache` for 10 minutes (key: `wav_<date_str>_<filename>`).
- Range requests (`HTTP_RANGE`) are handled manually by byte-slicing the cached bytes — this avoids concurrent SMB connection races that occurred with streaming.
- Input is validated against strict regex patterns to prevent path traversal.

**URL structure**:
- `/` — last 5 days with recording data (`index` view)
- `/day/<YYYYMMDD>/` — filtered list of recordings for that day (`day_detail` view)
- `/day/<YYYYMMDD>/play/<filename>.wav` — serves the WAV file (`serve_recording` view)

**Templates** use Bootstrap 5 + Bootstrap Icons and extend `recordings/base.html`.

**NAS config** lives in `settings.NAS_CONFIG` (host, username, password, share name, recording subfolder). There are no Django models — all data is read live from the NAS.
