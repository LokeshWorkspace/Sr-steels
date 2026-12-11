from django.db import models
from django.utils.text import slugify


class SiteSetting(models.Model):
    """Singleton configuration for SR Steels contact details, branding, and portal info."""

    company_name = models.CharField(max_length=120, default='SR Steels')
    tagline = models.CharField(max_length=200, default='Building Trust. Delivering Quality.')
    established_year = models.CharField(max_length=20, default='1996')
    proprietor_name = models.CharField(max_length=120, default='MD')
    primary_phone = models.CharField(max_length=30, default='7010568668')
    whatsapp_number = models.CharField(max_length=30, default='8072862688')
    whatsapp_greeting = models.TextField(
        default='Hello SR Steels, I would like to enquire about construction materials.'
    )
    email = models.EmailField(default='srsteels02@gmail.com')
    address = models.TextField(
        default='Shop No 1 Near Kothur Circle Outer Ring Road, Matham Rd, Hosur, Bengaluru, Tamil Nadu 635109'
    )
    city_state = models.CharField(max_length=120, default='Hosur, Tamil Nadu')
    domain_name = models.CharField(max_length=120, default='srsteels.in')
    admin_subdomain = models.CharField(max_length=120, default='admin.srsteels.in')
    filter_admin_test = models.BooleanField(default=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = 'Site Setting'
        verbose_name_plural = 'Site Settings'

    def __str__(self):
        return f'{self.company_name} Settings'

    @classmethod
    def get_solo(cls):
        obj, _ = cls.objects.get_or_create(pk=1)
        return obj

    def to_dict(self):
        return {
            'company_name': self.company_name,
            'tagline': self.tagline,
            'established_year': self.established_year,
            'proprietor_name': self.proprietor_name,
            'primary_phone': self.primary_phone,
            'whatsapp_number': self.whatsapp_number,
            'whatsapp_greeting': self.whatsapp_greeting,
            'email': self.email,
            'address': self.address,
            'city_state': self.city_state,
            'domain_name': self.domain_name,
            'admin_subdomain': self.admin_subdomain,
            'filter_admin_test': self.filter_admin_test,
        }


class ProductCategory(models.Model):
    """Product Catalog categories (e.g., Cement, TMT Steel, Structural Steel, Paints, or custom)."""

    name = models.CharField(max_length=100, unique=True)
    slug = models.SlugField(max_length=120, unique=True, blank=True)
    description = models.TextField(blank=True)
    chip_label = models.CharField(max_length=80, blank=True, default='Quality Supply')
    meta_tags = models.JSONField(default=list, blank=True)
    icon_class = models.CharField(max_length=80, default='fa-solid fa-cubes')
    image = models.FileField(upload_to='categories/', blank=True, null=True)
    image_url = models.CharField(max_length=1000, blank=True)
    display_order = models.PositiveIntegerField(default=0)
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['display_order', 'id']
        verbose_name = 'Product Category'
        verbose_name_plural = 'Product Categories'

    def save(self, *args, **kwargs):
        if not self.slug:
            base = slugify(self.name) or 'category'
            slug = base
            idx = 1
            while ProductCategory.objects.filter(slug=slug).exclude(pk=self.pk).exists():
                idx += 1
                slug = f'{base}-{idx}'
            self.slug = slug
        super().save(*args, **kwargs)

    def get_image_url(self):
        if self.image:
            return self.image.url
        if self.image_url:
            return self.image_url
        return '/static/images/core construction/cement.png'

    def to_dict(self):
        return {
            'id': self.id,
            'name': self.name,
            'slug': self.slug,
            'description': self.description,
            'chip_label': self.chip_label,
            'meta_tags': self.meta_tags or [],
            'icon_class': self.icon_class,
            'image': self.get_image_url(),
            'image_url': self.image_url,
            'has_uploaded_image': bool(self.image),
            'display_order': self.display_order,
            'is_active': self.is_active,
            'product_count': self.products.count(),
        }

    def __str__(self):
        return self.name


class Product(models.Model):
    """Products displayed in the SR Steels Product Catalogue and detail popup."""

    external_id = models.CharField(max_length=80, blank=True)
    category = models.ForeignKey(
        ProductCategory, on_delete=models.CASCADE, related_name='products'
    )
    sub_category = models.CharField(max_length=120, blank=True)
    brand = models.CharField(max_length=120)
    name = models.CharField(max_length=200)
    image = models.FileField(upload_to='products/', blank=True, null=True)
    image_url = models.CharField(max_length=1000, blank=True)
    description = models.TextField(blank=True)
    variants = models.JSONField(default=list, blank=True)
    applications = models.TextField(blank=True)
    specs = models.JSONField(default=dict, blank=True)
    is_visible = models.BooleanField(default=True)
    display_order = models.PositiveIntegerField(default=0)
    views_count = models.PositiveIntegerField(default=0)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['display_order', 'id']

    def save(self, *args, **kwargs):
        if not self.sub_category and self.category_id:
            self.sub_category = self.category.name
        super().save(*args, **kwargs)
        if not self.external_id:
            self.external_id = f'prod-{self.pk}'
            Product.objects.filter(pk=self.pk).update(external_id=self.external_id)

    def get_image_url(self):
        if self.image:
            return self.image.url
        if self.image_url:
            return self.image_url
        return '/static/images/core construction/structural-steel.png'

    def to_dict(self):
        return {
            'id': self.external_id or f'prod-{self.id}',
            'db_id': self.id,
            'category_id': self.category_id,
            'category': self.category.name,
            'subCategory': self.sub_category or self.category.name,
            'brand': self.brand,
            'name': self.name,
            'image': self.get_image_url(),
            'image_url': self.image_url,
            'has_uploaded_image': bool(self.image),
            'description': self.description,
            'variants': self.variants or [],
            'applications': self.applications,
            'specs': self.specs or {},
            'is_visible': self.is_visible,
            'display_order': self.display_order,
            'views_count': self.views_count,
        }

    def __str__(self):
        return f'{self.brand} - {self.name}'


class ProjectItem(models.Model):
    """Project sectors / gallery showcases displayed in the Projects section and lightbox popup."""

    external_id = models.CharField(max_length=80, blank=True)
    category = models.CharField(max_length=120)
    title = models.CharField(max_length=200)
    description = models.TextField()
    materials = models.CharField(max_length=300, default='Cement, TMT Steel, Structural Steel, Sheets, Paints')
    location = models.CharField(max_length=150, blank=True, default='Hosur, Tamil Nadu')
    is_visible = models.BooleanField(default=True)
    display_order = models.PositiveIntegerField(default=0)
    views_count = models.PositiveIntegerField(default=0)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['display_order', 'id']
        verbose_name = 'Project Gallery Item'
        verbose_name_plural = 'Project Gallery Items'

    def save(self, *args, **kwargs):
        super().save(*args, **kwargs)
        if not self.external_id:
            self.external_id = f'proj-{self.pk}'
            ProjectItem.objects.filter(pk=self.pk).update(external_id=self.external_id)

    def to_dict(self):
        imgs = [img.to_dict() for img in self.gallery_images.all()]
        image_urls = [img['url'] for img in imgs]
        if not image_urls:
            image_urls = [
                '/static/images/project/Commercial Buildings.jpg'
            ]
        return {
            'id': self.external_id or f'proj-{self.id}',
            'db_id': self.id,
            'category': self.category,
            'title': self.title,
            'description': self.description,
            'materials': self.materials,
            'location': self.location,
            'images': image_urls,
            'image_records': imgs,
            'is_visible': self.is_visible,
            'display_order': self.display_order,
            'views_count': self.views_count,
        }

    def __str__(self):
        return self.title


class ProjectImage(models.Model):
    """Individual images belonging to a ProjectItem gallery."""

    project = models.ForeignKey(
        ProjectItem, on_delete=models.CASCADE, related_name='gallery_images'
    )
    image = models.FileField(upload_to='projects/', blank=True, null=True)
    image_url = models.CharField(max_length=1000, blank=True)
    caption = models.CharField(max_length=200, blank=True)
    display_order = models.PositiveIntegerField(default=0)

    class Meta:
        ordering = ['display_order', 'id']

    def get_url(self):
        if self.image:
            return self.image.url
        return self.image_url or ''

    def to_dict(self):
        return {
            'id': self.id,
            'url': self.get_url(),
            'image_url': self.image_url,
            'caption': self.caption,
            'has_uploaded_image': bool(self.image),
            'display_order': self.display_order,
        }

    def __str__(self):
        return f'{self.project.title} Image #{self.id}'


class QuoteEnquiry(models.Model):
    """Customer quote enquiries from the SR Steels website or logged in Admin."""

    STATUS_CHOICES = [
        ('New', 'New'),
        ('Contacted', 'Contacted'),
        ('Quoted', 'Quoted'),
        ('Won', 'Won'),
        ('Archived', 'Archived'),
    ]

    full_name = models.CharField(max_length=150)
    company_name = models.CharField(max_length=150, blank=True)
    mobile_number = models.CharField(max_length=30)
    email_address = models.EmailField(blank=True)
    project_type = models.CharField(max_length=100)
    product_interested = models.CharField(max_length=150)
    quantity_req = models.CharField(max_length=300, blank=True)
    message = models.TextField()
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='New')
    source = models.CharField(max_length=50, default='Website Quote Form')
    admin_notes = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at', '-id']
        verbose_name = 'Quote Enquiry'
        verbose_name_plural = 'Quote Enquiries'

    def to_dict(self):
        return {
            'id': self.id,
            'full_name': self.full_name,
            'company_name': self.company_name,
            'mobile_number': self.mobile_number,
            'email_address': self.email_address,
            'project_type': self.project_type,
            'product_interested': self.product_interested,
            'quantity_req': self.quantity_req,
            'message': self.message,
            'status': self.status,
            'source': self.source,
            'admin_notes': self.admin_notes,
            'created_at': self.created_at.strftime('%d %b %Y, %I:%M %p') if self.created_at else '',
        }

    def __str__(self):
        return f'{self.full_name} ({self.product_interested})'


class ActivityEvent(models.Model):
    """Tracks SR Steels website interactions for the Admin Analytics dashboard."""

    event_type = models.CharField(max_length=40)
    detail = models.CharField(max_length=255)
    category_or_sector = models.CharField(max_length=120, blank=True)
    device = models.CharField(max_length=30, default='desktop')
    source = models.CharField(max_length=120, default='direct')
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at', '-id']

    def to_dict(self):
        return {
            'id': self.id,
            'event_type': self.event_type,
            'detail': self.detail,
            'category_or_sector': self.category_or_sector,
            'device': self.device,
            'source': self.source,
            'created_at': self.created_at.strftime('%d %b, %I:%M %p') if self.created_at else '',
        }

    def __str__(self):
        return f'{self.event_type}: {self.detail}'
