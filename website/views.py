import json
import os
from collections import Counter
from urllib.parse import quote_plus

from django.conf import settings
from django.contrib.auth import authenticate, get_user_model, login, logout
from django.db import transaction
from django.db.models import Count, F, Max
from django.http import JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.csrf import ensure_csrf_cookie
from django.views.decorators.http import require_GET, require_POST

from .models import (
    ActivityEvent,
    Product,
    ProductCategory,
    ProjectImage,
    ProjectItem,
    QuoteEnquiry,
    SiteSetting,
)
from .seed import ensure_seed_data

ALLOWED_IMAGE_EXTENSIONS = {
    '.jpg', '.jpeg', '.png', '.webp', '.gif', '.svg', '.avif', '.jfif', '.bmp', '.ico', '.tif', '.tiff'
}


def _is_valid_image_file(uploaded_file):
    if not uploaded_file:
        return False
    name = (uploaded_file.name or '').lower().strip()
    if any(name.endswith(ext) for ext in ALLOWED_IMAGE_EXTENSIONS):
        return True
    content_type = (getattr(uploaded_file, 'content_type', '') or '').lower()
    return '.' not in os.path.basename(name) and content_type.startswith('image/')


def _ensure_media_dir(subdir=''):
    target = os.path.join(str(settings.MEDIA_ROOT), subdir) if subdir else str(settings.MEDIA_ROOT)
    os.makedirs(target, exist_ok=True)


def _parse_json_field(raw, default):
    if raw in (None, ''):
        return default
    if isinstance(raw, (list, dict)):
        return raw
    try:
        return json.loads(raw)
    except (TypeError, ValueError):
        return default


def _parse_bool(val, default=True):
    if isinstance(val, bool):
        return val
    if val is None:
        return default
    return str(val).strip().lower() in ('true', '1', 'yes', 'on')


def _get_json_or_post(request):
    if request.content_type and 'application/json' in request.content_type:
        try:
            return json.loads(request.body.decode('utf-8') or '{}')
        except (ValueError, UnicodeDecodeError):
            return {}
    return request.POST


def _common_admin_context():
    site_settings = SiteSetting.get_solo()
    return {
        'site_settings': site_settings,
        'sidebar_product_count': Product.objects.count(),
        'sidebar_project_count': ProjectItem.objects.count(),
        'sidebar_gallery_total': Product.objects.count() + ProjectItem.objects.count(),
        'sidebar_enquiry_count': QuoteEnquiry.objects.exclude(status='Archived').count(),
    }


def _reorder_queryset(qs, item, direction):
    ordered = list(qs)
    for idx, obj in enumerate(ordered):
        if obj.display_order != idx + 1:
            obj.display_order = idx + 1
            obj.save(update_fields=['display_order'])
    pos = next((i for i, obj in enumerate(ordered) if obj.pk == item.pk), -1)
    target = pos + direction
    if pos < 0 or target < 0 or target >= len(ordered):
        return False
    other = ordered[target]
    item.display_order, other.display_order = other.display_order, item.display_order
    item.save(update_fields=['display_order'])
    other.save(update_fields=['display_order'])
    return True


def _format_wa_digits(number_str):
    digits = ''.join(ch for ch in str(number_str or '') if ch.isdigit())
    if len(digits) == 10:
        return f'91{digits}'
    return digits


def _format_tel_href(number_str):
    raw = str(number_str or '').strip()
    digits = ''.join(ch for ch in raw if ch.isdigit())
    if not digits:
        return ''
    if len(digits) == 10:
        return f'+91{digits}'
    if raw.startswith('+'):
        return f'+{digits}'
    return digits


# ==============================================================================
# PUBLIC FRONTEND VIEW
# ==============================================================================

SR_STEELS_DEFAULT_ADDRESS = (
    'Shop No 1 Near Kothur Circle Outer Ring Road, Matham Rd, Hosur, Bengaluru, Tamil Nadu 635109'
)
SR_STEELS_MAPS_URL = (
    'https://www.google.com/maps/place/S+R+STEELS/@12.7343628,77.8026334,17z/'
    'data=!3m1!4b1!4m6!3m5!1s0x3bae7100003aaccb:0x1beed4b59c5a219b!8m2!3d12.7343628!4d77.8026334!16s%2Fg%2F11ldj1h1ly'
)
SR_STEELS_MAPS_EMBED_URL = (
    'https://www.google.com/maps/embed?pb=!1m18!1m12!1m3!1d3891.6788322960747!2d77.80263339999999!3d12.7343628!'
    '2m3!1f0!2f0!3f0!3m2!1i1024!2i768!4f13.1!3m3!1m2!1s0x3bae7100003aaccb%3A0x1beed4b59c5a219b!2sS%20R%20STEELS!'
    '5e0!3m2!1sen!2sin!4v1796983726595!5m2!1sen!2sin'
)


@ensure_csrf_cookie
def home(request):
    ensure_seed_data()
    site_settings = SiteSetting.get_solo()
    categories = [c.to_dict() for c in ProductCategory.objects.filter(is_active=True)]
    products = [
        p.to_dict()
        for p in Product.objects.select_related('category').filter(is_visible=True, category__is_active=True)
    ]
    projects_qs = ProjectItem.objects.prefetch_related('gallery_images').filter(is_visible=True)
    projects = [proj.to_dict() for proj in projects_qs]
    project_sectors = []
    for proj in projects:
        if proj['category'] and proj['category'] not in project_sectors:
            project_sectors.append(proj['category'])

    wa_digits = _format_wa_digits(site_settings.whatsapp_number)
    phone_digits = ''.join(ch for ch in str(site_settings.primary_phone or '') if ch.isdigit())
    tel_href = _format_tel_href(site_settings.primary_phone)
    current_address = str(site_settings.address or '').strip()
    encoded_address = quote_plus(current_address)
    if current_address.lower() == SR_STEELS_DEFAULT_ADDRESS.lower():
        maps_url = SR_STEELS_MAPS_URL
        maps_embed_url = SR_STEELS_MAPS_EMBED_URL
    else:
        maps_url = f'https://www.google.com/maps/search/?api=1&query={encoded_address}'
        maps_embed_url = f'https://www.google.com/maps?q={encoded_address}&output=embed'

    return render(
        request,
        'front-end/home.html',
        {
            'site_settings': site_settings,
            'site_settings_json': json.dumps({
                **site_settings.to_dict(),
                'whatsapp_digits': wa_digits,
                'phone_digits': phone_digits,
                'tel_href': tel_href,
                'maps_url': maps_url,
            }),
            'whatsapp_digits': wa_digits,
            'phone_digits': phone_digits,
            'tel_href': tel_href,
            'maps_url': maps_url,
            'maps_embed_url': maps_embed_url,
            'categories_json': json.dumps(categories),
            'products_json': json.dumps(products),
            'projects_json': json.dumps(projects),
            'categories': categories,
            'project_sectors': project_sectors,
            'total_products_count': len(products),
        },
    )


# ==============================================================================
# ADMIN PAGE VIEWS
# ==============================================================================

@ensure_csrf_cookie
def admin_login(request):
    ensure_seed_data()
    site_settings = SiteSetting.get_solo()
    next_url = (request.GET.get('next') or request.POST.get('next') or '').strip()
    if next_url and url_has_allowed_host_and_scheme(
        next_url, allowed_hosts={request.get_host()}, require_https=request.is_secure()
    ):
        redirect_target = next_url
    else:
        redirect_target = '/manage/'

    if request.method == 'GET' and request.user.is_authenticated and request.user.is_staff:
        return redirect(redirect_target)

    if request.method == 'POST':
        data = _get_json_or_post(request)
        post_next = (data.get('next') or '').strip()
        if post_next and url_has_allowed_host_and_scheme(
            post_next, allowed_hosts={request.get_host()}, require_https=request.is_secure()
        ):
            redirect_target = post_next
        identifier = (data.get('email') or data.get('username') or '').strip()
        password = data.get('password') or ''
        User = get_user_model()
        user = authenticate(request, username=identifier, password=password)
        if user is None and identifier:
            matched = (
                User.objects.filter(email__iexact=identifier, is_active=True).first()
                or User.objects.filter(username__iexact=identifier, is_active=True).first()
            )
            if matched:
                user = authenticate(request, username=matched.username, password=password)
        if user is not None and user.is_staff:
            login(request, user)
            if request.headers.get('X-Requested-With') == 'XMLHttpRequest' or (
                request.content_type and 'application/json' in request.content_type
            ):
                return JsonResponse({'ok': True, 'redirect': redirect_target})
            return redirect(redirect_target)
        error_msg = 'Invalid SR Steels admin credentials. Please check your Gmail ID and password.'
        if request.content_type and 'application/json' in request.content_type:
            return JsonResponse({'ok': False, 'error': error_msg}, status=401)
        return render(
            request,
            'admin/login.html',
            {
                'site_settings': site_settings,
                'login_error': error_msg,
                'prefill_email': identifier,
                'next_url': next_url,
            },
        )
    return render(
        request,
        'admin/login.html',
        {'site_settings': site_settings, 'next_url': next_url},
    )


def admin_logout(request):
    logout(request)
    return redirect('admin_login')


@ensure_csrf_cookie
def admin_dashboard(request):
    ensure_seed_data()
    ctx = _common_admin_context()
    events = ActivityEvent.objects.all()
    page_views = events.filter(event_type='page_view').count()
    call_clicks = events.filter(event_type='call_click').count()
    whatsapp_clicks = events.filter(event_type='whatsapp_click').count()
    product_views = events.filter(event_type='product_view').count()
    project_views = events.filter(event_type='project_view').count()
    enquiries_total = QuoteEnquiry.objects.count()
    enquiries_new = QuoteEnquiry.objects.filter(status='New').count()

    # Category counts
    categories = ProductCategory.objects.annotate(item_count=Count('products')).order_by('display_order', 'id')
    category_stats = [{'name': c.name, 'count': c.item_count} for c in categories]

    # Top products & projects
    top_products = [
        {'name': p.name, 'brand': p.brand, 'category': p.category.name, 'views': p.views_count}
        for p in Product.objects.select_related('category').order_by('-views_count', 'display_order')[:6]
    ]
    top_projects = [
        {'title': pr.title, 'category': pr.category, 'views': pr.views_count, 'photos': pr.gallery_images.count()}
        for pr in ProjectItem.objects.prefetch_related('gallery_images').order_by('-views_count', 'display_order')[:6]
    ]

    # Device & Source breakdown
    device_counter = Counter(events.values_list('device', flat=True))
    total_ev = max(sum(device_counter.values()), 1)
    devices = [
        {
            'name': dev.title(),
            'count': count,
            'pct': round((count / total_ev) * 100),
        }
        for dev, count in device_counter.most_common()
    ]
    if not devices:
        devices = [{'name': 'Desktop', 'count': 1, 'pct': 100}]

    source_counter = Counter(events.values_list('source', flat=True))
    referrers = [{'source': src or 'direct', 'count': cnt} for src, cnt in source_counter.most_common(5)]

    # Recent activity & daily chart (last 7 days + current counts)
    today = timezone.localdate()
    daily_series = []
    for offset in range(6, -1, -1):
        day = today - timezone.timedelta(days=offset)
        day_events = events.filter(created_at__date=day)
        v_count = day_events.filter(event_type__in=['page_view', 'product_view', 'project_view']).count()
        a_count = day_events.filter(event_type__in=['call_click', 'whatsapp_click', 'quote_submit']).count()
        daily_series.append({'date': day.strftime('%d %b'), 'views': v_count, 'actions': a_count})

    dashboard_payload = {
        'kpis': {
            'page_views': page_views,
            'total_products': Product.objects.count(),
            'visible_products': Product.objects.filter(is_visible=True).count(),
            'total_categories': categories.count(),
            'total_projects': ProjectItem.objects.count(),
            'visible_projects': ProjectItem.objects.filter(is_visible=True).count(),
            'enquiries_total': enquiries_total,
            'enquiries_new': enquiries_new,
            'call_clicks': call_clicks,
            'whatsapp_clicks': whatsapp_clicks,
            'product_views': product_views,
            'project_views': project_views,
        },
        'daily_series': daily_series,
        'channels': {
            'call': call_clicks,
            'whatsapp': whatsapp_clicks,
            'quote': enquiries_total,
        },
        'category_stats': category_stats,
        'devices': devices,
        'referrers': referrers,
        'top_products': top_products,
        'top_projects': top_projects,
        'recent_activity': [e.to_dict() for e in events[:12]],
        'recent_enquiries': [q.to_dict() for q in QuoteEnquiry.objects.all()[:5]],
    }

    ctx['dashboard_json'] = json.dumps(dashboard_payload)
    ctx['total_events_count'] = events.count()
    return render(request, 'admin/dashboard.html', ctx)


@ensure_csrf_cookie
def admin_gallery(request):
    ensure_seed_data()
    ctx = _common_admin_context()
    categories = [c.to_dict() for c in ProductCategory.objects.all()]
    products = [p.to_dict() for p in Product.objects.select_related('category').all()]
    projects = [pr.to_dict() for pr in ProjectItem.objects.prefetch_related('gallery_images').all()]
    ctx.update(
        {
            'categories_json': json.dumps(categories),
            'products_json': json.dumps(products),
            'projects_json': json.dumps(projects),
        }
    )
    return render(request, 'admin/gallery.html', ctx)


@ensure_csrf_cookie
def admin_quotes(request):
    ensure_seed_data()
    ctx = _common_admin_context()
    enquiries = [q.to_dict() for q in QuoteEnquiry.objects.all()]
    categories = [c.name for c in ProductCategory.objects.all()]
    ctx['enquiries_json'] = json.dumps(enquiries)
    ctx['categories_json'] = json.dumps(categories)
    return render(request, 'admin/quote.html', ctx)


@ensure_csrf_cookie
def admin_settings(request):
    ensure_seed_data()
    ctx = _common_admin_context()
    User = get_user_model()
    staff_users = [
        {
            'id': u.id,
            'username': u.username,
            'email': u.email or u.username,
            'name': u.first_name or u.username,
            'is_superuser': u.is_superuser,
            'status': 'ACTIVE' if u.is_active else 'DISABLED',
        }
        for u in User.objects.filter(is_staff=True).order_by('-is_superuser', 'id')
    ]
    ctx['staff_json'] = json.dumps(staff_users)
    ctx['settings_json'] = json.dumps(ctx['site_settings'].to_dict())
    ctx['recent_logs_json'] = json.dumps([e.to_dict() for e in ActivityEvent.objects.all()[:6]])
    return render(request, 'admin/settings.html', ctx)


# ==============================================================================
# PRODUCT CATEGORY API ENDPOINTS
# ==============================================================================

@require_GET
def api_categories_list(request):
    categories = [c.to_dict() for c in ProductCategory.objects.all()]
    return JsonResponse({'ok': True, 'categories': categories})


@require_POST
def api_category_save(request):
    cat_id = request.POST.get('id')
    name = (request.POST.get('name') or '').strip()
    if not name:
        return JsonResponse({'ok': False, 'error': 'Category name is required.'}, status=400)

    dup_qs = ProductCategory.objects.filter(name__iexact=name)
    if cat_id:
        dup_qs = dup_qs.exclude(pk=cat_id)
    if dup_qs.exists():
        return JsonResponse({'ok': False, 'error': f'Category "{name}" already exists.'}, status=400)

    if cat_id:
        category = get_object_or_404(ProductCategory, pk=cat_id)
    else:
        max_order = ProductCategory.objects.aggregate(m=Max('display_order')).get('m') or 0
        category = ProductCategory(display_order=max_order + 1)

    category.name = name
    category.description = (request.POST.get('description') or '').strip()
    category.chip_label = (request.POST.get('chip_label') or 'Quality Supply').strip()
    category.icon_class = (request.POST.get('icon_class') or 'fa-solid fa-cubes').strip()
    category.is_active = _parse_bool(request.POST.get('is_active'), True)
    if request.POST.get('display_order'):
        try:
            category.display_order = int(request.POST.get('display_order'))
        except ValueError:
            pass

    meta_raw = request.POST.get('meta_tags')
    if meta_raw is not None:
        parsed_tags = _parse_json_field(meta_raw, None)
        if isinstance(parsed_tags, list):
            category.meta_tags = [str(t).strip() for t in parsed_tags if str(t).strip()]
        else:
            category.meta_tags = [t.strip() for t in str(meta_raw).split(',') if t.strip()]

    uploaded = request.FILES.get('image')
    image_url = (request.POST.get('image_url') or '').strip()
    clear_uploaded = request.POST.get('clear_uploaded_image') == 'true'
    if uploaded:
        if not _is_valid_image_file(uploaded):
            return JsonResponse(
                {'ok': False, 'error': 'Unsupported image format. Please upload JPG, PNG, WEBP, AVIF, GIF, or SVG.'},
                status=400,
            )
        _ensure_media_dir('categories')
        category.image = uploaded
    elif clear_uploaded:
        category.image = None
        category.image_url = image_url
    elif image_url:
        category.image_url = image_url

    category.save()
    ActivityEvent.objects.create(
        event_type='admin_update',
        detail=f'Saved Product Category: {category.name}',
        category_or_sector=category.name,
        device='admin',
        source='admin_portal',
    )
    return JsonResponse({'ok': True, 'category': category.to_dict()})


@require_POST
def api_category_toggle(request, pk):
    category = get_object_or_404(ProductCategory, pk=pk)
    category.is_active = not category.is_active
    category.save(update_fields=['is_active'])
    return JsonResponse({'ok': True, 'category': category.to_dict()})


@require_POST
def api_category_move(request, pk):
    category = get_object_or_404(ProductCategory, pk=pk)
    data = _get_json_or_post(request)
    try:
        direction = int(data.get('direction', 0))
    except (TypeError, ValueError):
        direction = 0
    if direction not in (-1, 1):
        return JsonResponse({'ok': False, 'error': 'Invalid move direction.'}, status=400)
    _reorder_queryset(ProductCategory.objects.all(), category, direction)
    categories = [c.to_dict() for c in ProductCategory.objects.all()]
    return JsonResponse({'ok': True, 'categories': categories})


@require_POST
def api_category_delete(request, pk):
    category = get_object_or_404(ProductCategory, pk=pk)
    name = category.name
    category.delete()
    ActivityEvent.objects.create(
        event_type='admin_update',
        detail=f'Deleted Product Category: {name}',
        category_or_sector=name,
        device='admin',
        source='admin_portal',
    )
    return JsonResponse({'ok': True})


# ==============================================================================
# PRODUCT CATALOG API ENDPOINTS
# ==============================================================================

@require_GET
def api_products_list(request):
    products = [p.to_dict() for p in Product.objects.select_related('category').all()]
    return JsonResponse({'ok': True, 'products': products})


@require_POST
def api_product_save(request):
    db_id = request.POST.get('db_id') or request.POST.get('id')
    name = (request.POST.get('name') or '').strip()
    brand = (request.POST.get('brand') or '').strip()
    category_id = request.POST.get('category_id')
    category_name = (request.POST.get('category') or '').strip()

    if not name or not brand:
        return JsonResponse({'ok': False, 'error': 'Product title and brand are required.'}, status=400)

    if category_id:
        category = get_object_or_404(ProductCategory, pk=category_id)
    elif category_name:
        category, _ = ProductCategory.objects.get_or_create(name=category_name)
    else:
        return JsonResponse({'ok': False, 'error': 'Please select a product category.'}, status=400)

    if db_id:
        product = get_object_or_404(Product, pk=db_id)
    else:
        max_order = Product.objects.aggregate(m=Max('display_order')).get('m') or 0
        product = Product(display_order=max_order + 1)

    product.category = category
    product.sub_category = (request.POST.get('sub_category') or category.name).strip()
    product.brand = brand
    product.name = name
    product.description = (request.POST.get('description') or '').strip()
    product.applications = (request.POST.get('applications') or '').strip()
    product.is_visible = _parse_bool(request.POST.get('is_visible'), True)

    if request.POST.get('display_order'):
        try:
            product.display_order = int(request.POST.get('display_order'))
        except ValueError:
            pass

    variants_raw = request.POST.get('variants')
    parsed_variants = _parse_json_field(variants_raw, None)
    if isinstance(parsed_variants, list):
        product.variants = [str(v).strip() for v in parsed_variants if str(v).strip()]
    elif variants_raw is not None:
        product.variants = [v.strip() for v in str(variants_raw).split(',') if v.strip()]

    specs_raw = request.POST.get('specs')
    parsed_specs = _parse_json_field(specs_raw, None)
    if isinstance(parsed_specs, dict):
        product.specs = {str(k).strip(): str(v).strip() for k, v in parsed_specs.items() if str(k).strip()}

    uploaded = request.FILES.get('image')
    image_url = (request.POST.get('image_url') or '').strip()
    clear_uploaded = request.POST.get('clear_uploaded_image') == 'true'
    if uploaded:
        if not _is_valid_image_file(uploaded):
            return JsonResponse(
                {'ok': False, 'error': 'Unsupported image format. Please upload JPG, PNG, WEBP, AVIF, GIF, or SVG.'},
                status=400,
            )
        _ensure_media_dir('products')
        product.image = uploaded
    elif clear_uploaded:
        product.image = None
        product.image_url = image_url
    elif image_url:
        product.image_url = image_url

    product.save()
    ActivityEvent.objects.create(
        event_type='admin_update',
        detail=f'Saved Product: {product.brand} - {product.name}',
        category_or_sector=category.name,
        device='admin',
        source='admin_portal',
    )
    return JsonResponse({'ok': True, 'product': product.to_dict()})


@require_POST
def api_product_toggle(request, pk):
    product = get_object_or_404(Product, pk=pk)
    product.is_visible = not product.is_visible
    product.save(update_fields=['is_visible'])
    return JsonResponse({'ok': True, 'product': product.to_dict()})


@require_POST
def api_product_move(request, pk):
    product = get_object_or_404(Product, pk=pk)
    data = _get_json_or_post(request)
    try:
        direction = int(data.get('direction', 0))
    except (TypeError, ValueError):
        direction = 0
    if direction not in (-1, 1):
        return JsonResponse({'ok': False, 'error': 'Invalid move direction.'}, status=400)
    _reorder_queryset(Product.objects.all(), product, direction)
    products = [p.to_dict() for p in Product.objects.select_related('category').all()]
    return JsonResponse({'ok': True, 'products': products})


@require_POST
def api_product_delete(request, pk):
    product = get_object_or_404(Product, pk=pk)
    title = f'{product.brand} - {product.name}'
    product.delete()
    ActivityEvent.objects.create(
        event_type='admin_update',
        detail=f'Deleted Product: {title}',
        category_or_sector='Catalog',
        device='admin',
        source='admin_portal',
    )
    return JsonResponse({'ok': True})


# ==============================================================================
# PROJECTS GALLERY API ENDPOINTS
# ==============================================================================

@require_GET
def api_projects_list(request):
    projects = [p.to_dict() for p in ProjectItem.objects.prefetch_related('gallery_images').all()]
    return JsonResponse({'ok': True, 'projects': projects})


@require_POST
@transaction.atomic
def api_project_save(request):
    db_id = request.POST.get('db_id') or request.POST.get('id')
    title = (request.POST.get('title') or '').strip()
    category = (request.POST.get('category') or '').strip()
    description = (request.POST.get('description') or '').strip()
    materials = (request.POST.get('materials') or '').strip()
    location = (request.POST.get('location') or 'Hosur, Tamil Nadu').strip()

    if not title or not category:
        return JsonResponse({'ok': False, 'error': 'Project title and sector/category are required.'}, status=400)

    manifest = _parse_json_field(request.POST.get('image_manifest'), None)
    uploaded_files = request.FILES.getlist('uploaded_images')
    for f in uploaded_files:
        if not _is_valid_image_file(f):
            return JsonResponse(
                {'ok': False, 'error': f'Unsupported image format for "{getattr(f, "name", "file")}".'},
                status=400,
            )
    if uploaded_files:
        _ensure_media_dir('projects')

    if db_id:
        project = get_object_or_404(ProjectItem, pk=db_id)
    else:
        max_order = ProjectItem.objects.aggregate(m=Max('display_order')).get('m') or 0
        project = ProjectItem(display_order=max_order + 1)

    project.title = title
    project.category = category
    project.description = description or f'Material supply for {title}.'
    project.materials = materials or 'Cement, TMT Steel, Structural Steel, Paints'
    project.location = location
    project.is_visible = _parse_bool(request.POST.get('is_visible'), True)

    if request.POST.get('display_order'):
        try:
            project.display_order = int(request.POST.get('display_order'))
        except ValueError:
            pass

    project.save()

    # Sync gallery images from manifest JSON + uploaded files

    if isinstance(manifest, list):
        existing_map = {img.id: img for img in project.gallery_images.all()}
        keep_ids = set()
        upload_idx = 0
        order_counter = 1

        for entry in manifest:
            if not isinstance(entry, dict):
                continue
            kind = entry.get('kind')
            caption = (entry.get('caption') or '').strip()
            if kind == 'existing' and entry.get('id') in existing_map:
                img_obj = existing_map[entry['id']]
                img_obj.caption = caption
                img_obj.display_order = order_counter
                img_obj.save(update_fields=['caption', 'display_order'])
                keep_ids.add(img_obj.id)
                order_counter += 1
            elif kind == 'url' and (entry.get('url') or '').strip():
                img_obj = ProjectImage.objects.create(
                    project=project,
                    image_url=entry['url'].strip(),
                    caption=caption or f'{project.title} View {order_counter}',
                    display_order=order_counter,
                )
                keep_ids.add(img_obj.id)
                order_counter += 1
            elif kind == 'upload' and upload_idx < len(uploaded_files):
                f = uploaded_files[upload_idx]
                upload_idx += 1
                if _is_valid_image_file(f):
                    img_obj = ProjectImage.objects.create(
                        project=project,
                        image=f,
                        caption=caption or f'{project.title} View {order_counter}',
                        display_order=order_counter,
                    )
                    keep_ids.add(img_obj.id)
                    order_counter += 1

        # Remove images dropped by the user
        project.gallery_images.exclude(id__in=keep_ids).delete()
    elif uploaded_files:
        start_order = (project.gallery_images.aggregate(m=Max('display_order')).get('m') or 0) + 1
        for offset, f in enumerate(uploaded_files):
            if _is_valid_image_file(f):
                ProjectImage.objects.create(
                    project=project,
                    image=f,
                    caption=f'{project.title} View {start_order + offset}',
                    display_order=start_order + offset,
                )

    ActivityEvent.objects.create(
        event_type='admin_update',
        detail=f'Saved Project Gallery: {project.title}',
        category_or_sector=project.category,
        device='admin',
        source='admin_portal',
    )
    project = ProjectItem.objects.prefetch_related('gallery_images').get(pk=project.pk)
    return JsonResponse({'ok': True, 'project': project.to_dict()})


@require_POST
def api_project_toggle(request, pk):
    project = get_object_or_404(ProjectItem, pk=pk)
    project.is_visible = not project.is_visible
    project.save(update_fields=['is_visible'])
    project = ProjectItem.objects.prefetch_related('gallery_images').get(pk=project.pk)
    return JsonResponse({'ok': True, 'project': project.to_dict()})


@require_POST
def api_project_move(request, pk):
    project = get_object_or_404(ProjectItem, pk=pk)
    data = _get_json_or_post(request)
    try:
        direction = int(data.get('direction', 0))
    except (TypeError, ValueError):
        direction = 0
    if direction not in (-1, 1):
        return JsonResponse({'ok': False, 'error': 'Invalid move direction.'}, status=400)
    _reorder_queryset(ProjectItem.objects.all(), project, direction)
    projects = [p.to_dict() for p in ProjectItem.objects.prefetch_related('gallery_images').all()]
    return JsonResponse({'ok': True, 'projects': projects})


@require_POST
def api_project_delete(request, pk):
    project = get_object_or_404(ProjectItem, pk=pk)
    title = project.title
    project.delete()
    ActivityEvent.objects.create(
        event_type='admin_update',
        detail=f'Deleted Project Gallery: {title}',
        category_or_sector='Projects',
        device='admin',
        source='admin_portal',
    )
    return JsonResponse({'ok': True})


# ==============================================================================
# QUOTE ENQUIRIES API ENDPOINTS
# ==============================================================================

@require_POST
def api_enquiry_submit(request):
    data = _get_json_or_post(request)
    full_name = (data.get('full_name') or data.get('fullName') or '').strip()
    mobile = (data.get('mobile_number') or data.get('mobileNumber') or '').strip()
    project_type = (data.get('project_type') or data.get('projectType') or 'General').strip()
    product_interested = (data.get('product_interested') or data.get('productInterested') or 'Multiple Products').strip()
    message = (data.get('message') or '').strip()

    if len(full_name) < 2 or not mobile or not message:
        return JsonResponse({'ok': False, 'error': 'Name, mobile number, and message are required.'}, status=400)

    enquiry = QuoteEnquiry.objects.create(
        full_name=full_name,
        company_name=(data.get('company_name') or data.get('companyName') or '').strip(),
        mobile_number=mobile,
        email_address=(data.get('email_address') or data.get('emailAddress') or '').strip(),
        project_type=project_type,
        product_interested=product_interested,
        quantity_req=(data.get('quantity_req') or data.get('quantityReq') or '').strip(),
        message=message,
        status=(data.get('status') or 'New').strip(),
        source=(data.get('source') or 'Website Quote Form').strip(),
        admin_notes=(data.get('admin_notes') or '').strip(),
    )

    ActivityEvent.objects.create(
        event_type='quote_submit',
        detail=f'Quote from {enquiry.full_name} · {enquiry.product_interested}',
        category_or_sector=enquiry.product_interested,
        device=(data.get('device') or 'desktop').strip()[:30],
        source=enquiry.source[:120],
    )
    return JsonResponse({'ok': True, 'enquiry': enquiry.to_dict()})


@require_POST
def api_enquiry_status(request, pk):
    enquiry = get_object_or_404(QuoteEnquiry, pk=pk)
    data = _get_json_or_post(request)
    status = data.get('status')
    valid_statuses = {choice[0] for choice in QuoteEnquiry.STATUS_CHOICES}
    if status in valid_statuses:
        enquiry.status = status
    if 'admin_notes' in data:
        enquiry.admin_notes = str(data.get('admin_notes') or '').strip()
    enquiry.save()
    return JsonResponse({'ok': True, 'enquiry': enquiry.to_dict()})


@require_POST
def api_enquiry_delete(request, pk):
    enquiry = get_object_or_404(QuoteEnquiry, pk=pk)
    enquiry.delete()
    return JsonResponse({'ok': True})


# ==============================================================================
# SETTINGS, STAFF & TELEMETRY API ENDPOINTS
# ==============================================================================

@require_POST
def api_settings_save(request):
    data = _get_json_or_post(request)
    settings_obj = SiteSetting.get_solo()
    for field in (
        'company_name',
        'tagline',
        'established_year',
        'proprietor_name',
        'primary_phone',
        'whatsapp_number',
        'whatsapp_greeting',
        'email',
        'address',
        'city_state',
        'domain_name',
        'admin_subdomain',
    ):
        if field in data and data.get(field) is not None and str(data.get(field)).strip():
            setattr(settings_obj, field, str(data.get(field)).strip())
    if 'filter_admin_test' in data:
        settings_obj.filter_admin_test = _parse_bool(data.get('filter_admin_test'), True)
    settings_obj.save()
    ActivityEvent.objects.create(
        event_type='admin_update',
        detail='Updated SR Steels Site & Contact Settings',
        category_or_sector='Settings',
        device='admin',
        source='admin_portal',
    )
    return JsonResponse({'ok': True, 'settings': settings_obj.to_dict()})


@require_POST
def api_staff_add(request):
    data = _get_json_or_post(request)
    email = (data.get('email') or '').strip().lower()
    name = (data.get('name') or '').strip()
    password = (data.get('password') or 'Srsteels@2026').strip()
    if not email or '@' not in email or not name:
        return JsonResponse({'ok': False, 'error': 'Valid email and full name are required.'}, status=400)

    User = get_user_model()
    if User.objects.filter(email__iexact=email).exists() or User.objects.filter(username__iexact=email).exists():
        return JsonResponse({'ok': False, 'error': f'{email} is already registered.'}, status=400)

    user = User.objects.create_user(
        username=email,
        email=email,
        password=password,
        first_name=name,
        is_staff=True,
    )
    ActivityEvent.objects.create(
        event_type='admin_update',
        detail=f'Authorized Admin Staff: {email}',
        category_or_sector='Security',
        device='admin',
        source='admin_portal',
    )
    return JsonResponse(
        {
            'ok': True,
            'account': {
                'id': user.id,
                'username': user.username,
                'email': user.email,
                'name': user.first_name or user.username,
                'is_superuser': user.is_superuser,
                'status': 'ACTIVE',
            },
        }
    )


@require_POST
def api_staff_remove(request, pk):
    User = get_user_model()
    user = get_object_or_404(User, pk=pk)
    if user.is_superuser:
        return JsonResponse({'ok': False, 'error': 'Primary owner account cannot be removed.'}, status=400)
    email = user.email or user.username
    user.delete()
    ActivityEvent.objects.create(
        event_type='admin_update',
        detail=f'Revoked Admin Staff: {email}',
        category_or_sector='Security',
        device='admin',
        source='admin_portal',
    )
    return JsonResponse({'ok': True})


@require_POST
def api_seed_defaults(request):
    ensure_seed_data(force_defaults=True)
    ActivityEvent.objects.create(
        event_type='admin_update',
        detail='Synced default SR Steels catalog & project gallery items',
        category_or_sector='Sync',
        device='admin',
        source='admin_portal',
    )
    return JsonResponse(
        {
            'ok': True,
            'counts': {
                'categories': ProductCategory.objects.count(),
                'products': Product.objects.count(),
                'projects': ProjectItem.objects.count(),
            },
        }
    )


@require_POST
def api_track_event(request):
    data = _get_json_or_post(request)
    event_type = (data.get('event_type') or 'page_view').strip()[:40]
    detail = (data.get('detail') or 'SR Steels Interaction').strip()[:255]
    category_or_sector = (data.get('category_or_sector') or '').strip()[:120]
    device = (data.get('device') or 'desktop').strip()[:30]
    source = (data.get('source') or 'direct').strip()[:120]

    ActivityEvent.objects.create(
        event_type=event_type,
        detail=detail,
        category_or_sector=category_or_sector,
        device=device,
        source=source,
    )

    product_db_id = data.get('product_db_id')
    if event_type == 'product_view' and product_db_id:
        Product.objects.filter(pk=product_db_id).update(views_count=F('views_count') + 1)

    project_db_id = data.get('project_db_id')
    if event_type == 'project_view' and project_db_id:
        ProjectItem.objects.filter(pk=project_db_id).update(views_count=F('views_count') + 1)

    return JsonResponse({'ok': True})
