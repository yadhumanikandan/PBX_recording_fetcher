import struct
import re
from datetime import datetime
from concurrent.futures import ThreadPoolExecutor, as_completed

import smbclient
from django.conf import settings


def _smb_path(*parts):
    cfg = settings.NAS_CONFIG
    path = f"\\\\{cfg['host']}\\{cfg['share']}"
    for p in parts:
        path += f"\\{p}"
    return path


def _ensure_session():
    cfg = settings.NAS_CONFIG
    smbclient.register_session(cfg['host'], username=cfg['username'], password=cfg['password'])


def get_available_days():
    """Return all day folders sorted descending (newest first)."""
    _ensure_session()
    path = _smb_path(settings.NAS_CONFIG['recording_folder'])
    try:
        entries = list(smbclient.scandir(path))
    except Exception:
        return []
    return sorted(
        [e.name for e in entries if e.is_dir() and re.match(r'^\d{8}$', e.name)],
        reverse=True,
    )


def get_last_n_days(n=5):
    return get_available_days()[:n]


def parse_filename(filename):
    """
    Parse: 20260420102450-1776666268.147880-5011-043233423-Outbound.wav
    Returns dict or None if unparseable.
    """
    name, _, ext = filename.rpartition('.')
    if ext.lower() != 'wav':
        return None
    parts = name.split('-')
    if len(parts) < 5:
        return None
    try:
        dt = datetime.strptime(parts[0], '%Y%m%d%H%M%S')
    except ValueError:
        return None
    return {
        'filename': filename,
        'datetime': dt,
        'date_str': parts[0][:8],
        'time_display': dt.strftime('%I:%M:%S %p'),
        'unique_id': parts[1],
        'extension': parts[2],
        'customer': parts[3],
        'direction': parts[4],
    }


def _read_wav_duration(smb_path):
    """Read WAV chunks to determine duration in seconds."""
    try:
        with smbclient.open_file(smb_path, mode='rb') as f:
            header = f.read(1024)
        if len(header) < 44 or header[:4] != b'RIFF' or header[8:12] != b'WAVE':
            return None
        offset = 12
        byte_rate = None
        data_size = None
        while offset + 8 <= len(header):
            chunk_id = header[offset:offset + 4]
            chunk_size = struct.unpack_from('<I', header, offset + 4)[0]
            if chunk_id == b'fmt ':
                if offset + 20 <= len(header):
                    byte_rate = struct.unpack_from('<I', header, offset + 16)[0]
            elif chunk_id == b'data':
                data_size = chunk_size
                break
            offset += 8 + chunk_size
            if chunk_size % 2:
                offset += 1
        if byte_rate and data_size and byte_rate > 0:
            return data_size / byte_rate
        return None
    except Exception:
        return None


def format_duration(seconds):
    if seconds is None:
        return '—'
    m = int(seconds // 60)
    s = int(seconds % 60)
    return f"{m:02d}:{s:02d}"


def get_recordings_for_day(date_str):
    """Return list of parsed recording dicts for a given day folder."""
    _ensure_session()
    cfg = settings.NAS_CONFIG
    day_path = _smb_path(cfg['recording_folder'], date_str)
    try:
        entries = list(smbclient.scandir(day_path))
    except Exception:
        return []

    wav_entries = [
        (e.name, f"{day_path}\\{e.name}")
        for e in entries
        if e.is_file() and e.name.lower().endswith('.wav')
    ]

    # Parse metadata for all files
    parsed = []
    for filename, full_path in wav_entries:
        meta = parse_filename(filename)
        if meta is None:
            continue
        meta['smb_path'] = full_path
        parsed.append(meta)

    # Fetch durations in parallel (max 20 threads)
    def fetch_duration(meta):
        meta['duration_secs'] = _read_wav_duration(meta['smb_path'])
        meta['duration'] = format_duration(meta['duration_secs'])
        return meta

    results = []
    with ThreadPoolExecutor(max_workers=20) as pool:
        futures = {pool.submit(fetch_duration, m): m for m in parsed}
        for future in as_completed(futures):
            results.append(future.result())

    results.sort(key=lambda x: x['datetime'])
    return results


def get_recording_smb_path(date_str, filename):
    cfg = settings.NAS_CONFIG
    return _smb_path(cfg['recording_folder'], date_str, filename)


def ensure_session():
    _ensure_session()
