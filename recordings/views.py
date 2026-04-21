import re as _re
from datetime import datetime
from functools import wraps

import smbclient
from django.contrib import messages
from django.contrib.auth import authenticate, login, logout
from django.contrib.auth.decorators import login_required
from django.contrib.auth.models import User
from django.core.cache import cache
from django.http import (
    HttpResponse, HttpResponseBadRequest, Http404,
    HttpResponseForbidden,
)
from django.shortcuts import render, redirect, get_object_or_404
from django.urls import reverse

from .models import UserProfile, ExtensionName
from .nas_client import (
    get_last_n_days,
    get_recordings_for_day,
    get_recording_smb_path,
    ensure_session,
)


def superuser_required(view_func):
    @wraps(view_func)
    def wrapper(request, *args, **kwargs):
        if not request.user.is_authenticated:
            return redirect(f"{reverse('recordings:login')}?next={request.path}")
        if not request.user.is_superuser:
            return HttpResponseForbidden("Access denied.")
        return view_func(request, *args, **kwargs)
    return wrapper


# ── Auth views ────────────────────────────────────────────────────────────────

def login_view(request):
    if request.user.is_authenticated:
        return redirect('recordings:index')
    error = None
    if request.method == 'POST':
        username = request.POST.get('username', '').strip()
        password = request.POST.get('password', '')
        user = authenticate(request, username=username, password=password)
        if user is not None:
            login(request, user)
            next_url = request.GET.get('next') or reverse('recordings:index')
            return redirect(next_url)
        error = 'Invalid username or password.'
    return render(request, 'recordings/login.html', {'error': error})


def logout_view(request):
    if request.method == 'POST':
        logout(request)
    return redirect('recordings:login')


# ── Management views (superuser only) ────────────────────────────────────────

@superuser_required
def manage_panel(request):
    # Ensure every user has a profile before listing
    for u in User.objects.filter(profile__isnull=True):
        UserProfile.objects.get_or_create(user=u)
    users = User.objects.select_related('profile').order_by('username')
    return render(request, 'recordings/manage_panel.html', {'users': users})


@superuser_required
def manage_create_user(request):
    error = None
    if request.method == 'POST':
        username = request.POST.get('username', '').strip()
        password = request.POST.get('password', '')
        password2 = request.POST.get('password2', '')
        extensions = request.POST.get('allowed_extensions', '').strip()

        if not username:
            error = 'Username is required.'
        elif User.objects.filter(username=username).exists():
            error = f'Username "{username}" is already taken.'
        elif not password:
            error = 'Password is required.'
        elif password != password2:
            error = 'Passwords do not match.'
        else:
            user = User.objects.create_user(username=username, password=password)
            profile, _ = UserProfile.objects.get_or_create(user=user)
            profile.allowed_extensions = extensions
            profile.save()
            messages.success(request, f'User "{username}" created successfully.')
            return redirect('recordings:manage_panel')

    return render(request, 'recordings/manage_create_user.html', {'error': error})


@superuser_required
def manage_edit_user(request, user_id):
    target = get_object_or_404(User, pk=user_id)
    profile, _ = UserProfile.objects.get_or_create(user=target)
    error = None

    if request.method == 'POST':
        new_password = request.POST.get('password', '').strip()
        new_password2 = request.POST.get('password2', '').strip()
        extensions = request.POST.get('allowed_extensions', '').strip()
        is_active = request.POST.get('is_active') == 'on'

        if new_password and new_password != new_password2:
            error = 'Passwords do not match.'
        else:
            if new_password:
                target.set_password(new_password)
            target.is_active = is_active
            target.save()
            profile.allowed_extensions = extensions
            profile.save()
            messages.success(request, f'User "{target.username}" updated.')
            return redirect('recordings:manage_panel')

    return render(request, 'recordings/manage_edit_user.html', {
        'target': target,
        'profile': profile,
        'error': error,
    })


@superuser_required
def manage_extensions(request):
    if request.method == 'POST':
        ext = request.POST.get('extension', '').strip()
        name = request.POST.get('name', '').strip()
        error = None
        if not ext:
            error = 'Extension number is required.'
        elif not name:
            error = 'Name is required.'
        elif ExtensionName.objects.filter(extension=ext).exists():
            error = f'Extension {ext} already has a name mapping.'
        if not error:
            ExtensionName.objects.create(extension=ext, name=name)
            messages.success(request, f'Extension {ext} mapped to "{name}".')
            return redirect('recordings:manage_extensions')
        mappings = ExtensionName.objects.all()
        return render(request, 'recordings/manage_extensions.html', {
            'mappings': mappings, 'error': error,
            'form_ext': ext, 'form_name': name,
        })

    mappings = ExtensionName.objects.all()
    return render(request, 'recordings/manage_extensions.html', {'mappings': mappings})


@superuser_required
def manage_edit_extension(request, mapping_id):
    mapping = get_object_or_404(ExtensionName, pk=mapping_id)
    error = None
    if request.method == 'POST':
        name = request.POST.get('name', '').strip()
        if not name:
            error = 'Name is required.'
        else:
            mapping.name = name
            mapping.save()
            messages.success(request, f'Extension {mapping.extension} updated.')
            return redirect('recordings:manage_extensions')
    return render(request, 'recordings/manage_edit_extension.html', {'mapping': mapping, 'error': error})


@superuser_required
def manage_delete_extension(request, mapping_id):
    mapping = get_object_or_404(ExtensionName, pk=mapping_id)
    if request.method == 'POST':
        ext = mapping.extension
        mapping.delete()
        messages.success(request, f'Extension {ext} name removed.')
    return redirect('recordings:manage_extensions')


@superuser_required
def manage_delete_user(request, user_id):
    target = get_object_or_404(User, pk=user_id)
    if target.pk == request.user.pk:
        messages.error(request, "You cannot delete your own account.")
        return redirect('recordings:manage_panel')
    if request.method == 'POST':
        username = target.username
        target.delete()
        messages.success(request, f'User "{username}" deleted.')
    return redirect('recordings:manage_panel')


# ── Recording views ───────────────────────────────────────────────────────────

@login_required
def index(request):
    raw_days = get_last_n_days(5)
    days = []
    for d in raw_days:
        try:
            dt = datetime.strptime(d, '%Y%m%d')
            days.append({
                'date_str': d,
                'weekday': dt.strftime('%A'),
                'display': dt.strftime('%d %B %Y'),
                'short': dt.strftime('%d %b'),
            })
        except ValueError:
            continue
    return render(request, 'recordings/index.html', {'days': days})


@login_required
def day_detail(request, date_str):
    recordings = get_recordings_for_day(date_str)

    # Filter recordings to only those the user is allowed to see
    if not request.user.is_superuser:
        profile, _ = UserProfile.objects.get_or_create(user=request.user)
        allowed = profile.get_allowed_extensions()
        recordings = [r for r in recordings if r['extension'] in allowed]

    # Derive extension list from the already-filtered set
    raw_extensions = sorted(set(r['extension'] for r in recordings))

    # Build extension → name mapping (only for extensions present in this day)
    ext_name_map = dict(
        ExtensionName.objects.filter(extension__in=raw_extensions).values_list('extension', 'name')
    )

    # List of dicts so the template can display names without a custom filter
    all_extensions = [
        {'ext': ext, 'name': ext_name_map.get(ext, ext)}
        for ext in raw_extensions
    ]

    ext_filter       = request.GET.get('extension', '').strip()
    customer_filter  = request.GET.get('customer', '').strip()
    direction_filter = request.GET.get('direction', '').strip()
    min_duration_str = request.GET.get('min_duration', '').strip()

    min_duration_secs = None
    if min_duration_str:
        try:
            min_duration_secs = float(min_duration_str)
        except ValueError:
            pass

    filtered = recordings
    if ext_filter:
        filtered = [r for r in filtered if r['extension'] == ext_filter]
    if customer_filter:
        filtered = [r for r in filtered if customer_filter in r['customer']]
    if direction_filter:
        filtered = [r for r in filtered if r['direction'].lower() == direction_filter.lower()]
    if min_duration_secs is not None:
        filtered = [r for r in filtered if r['duration_secs'] and r['duration_secs'] >= min_duration_secs]

    # Annotate each filtered recording with its display name
    for r in filtered:
        r['ext_display'] = ext_name_map.get(r['extension'], r['extension'])

    try:
        dt = datetime.strptime(date_str, '%Y%m%d')
        display_date = dt.strftime('%A, %d %B %Y')
    except ValueError:
        display_date = date_str

    return render(request, 'recordings/day_detail.html', {
        'recordings': filtered,
        'total_count': len(recordings),
        'filtered_count': len(filtered),
        'date_str': date_str,
        'display_date': display_date,
        'all_extensions': all_extensions,
        'ext_filter': ext_filter,
        'customer_filter': customer_filter,
        'direction_filter': direction_filter,
        'min_duration_filter': min_duration_str,
    })


@login_required
def serve_recording(request, date_str, filename):
    """Serve a WAV file from the NAS with permission checking."""
    # --- input validation (prevent path traversal) --------------------------
    if not _re.match(r'^\d{8}$', date_str):
        return HttpResponseBadRequest()
    if not _re.match(r'^[\w\-\.]+\.wav$', filename, _re.IGNORECASE):
        return HttpResponseBadRequest()

    # --- check extension permission -----------------------------------------
    if not request.user.is_superuser:
        # Filename: YYYYMMDDHHmmSS-uniqueid-extension-customer-direction.wav
        name = filename.rpartition('.')[0]
        parts = name.split('-')
        if len(parts) >= 3:
            extension = parts[2]
            profile, _ = UserProfile.objects.get_or_create(user=request.user)
            if not profile.can_view_extension(extension):
                return HttpResponseForbidden()

    # --- load file (with in-process cache) ----------------------------------
    cache_key = f'wav_{date_str}_{filename}'
    file_data = cache.get(cache_key)

    if file_data is None:
        ensure_session()
        smb_path = get_recording_smb_path(date_str, filename)
        try:
            with smbclient.open_file(smb_path, mode='rb') as f:
                file_data = f.read()
        except Exception:
            raise Http404
        cache.set(cache_key, file_data, timeout=600)

    file_size = len(file_data)

    # --- handle Range request (needed for audio seeking) --------------------
    range_header = request.META.get('HTTP_RANGE', '').strip()
    if range_header:
        m = _re.match(r'bytes=(\d+)-(\d*)', range_header)
        if m:
            start = int(m.group(1))
            end   = int(m.group(2)) if m.group(2) else file_size - 1
            end   = min(end, file_size - 1)
            chunk = file_data[start:end + 1]

            response = HttpResponse(chunk, status=206, content_type='audio/wav')
            response['Content-Range']  = f'bytes {start}-{end}/{file_size}'
            response['Content-Length'] = len(chunk)
            response['Accept-Ranges']  = 'bytes'
            return response

    # --- full file ----------------------------------------------------------
    response = HttpResponse(file_data, content_type='audio/wav')
    response['Content-Length'] = file_size
    response['Accept-Ranges']  = 'bytes'
    response['Content-Disposition'] = f'inline; filename="{filename}"'
    return response
