import json
import shutil
import tempfile

from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from django.urls import reverse

from .models import Product, ProductCategory, ProjectItem, QuoteEnquiry
from .seed import ensure_seed_data


class PageWiringTests(TestCase):
    def _login_admin(self):
        ensure_seed_data()
        res = self.client.post(
            reverse('admin_login'),
            data=json.dumps({'email': 'srsteels02@gmail.com', 'password': 'Srsteels@2026'}),
            content_type='application/json',
        )
        self.assertEqual(res.status_code, 200)

    def test_admin_middleware_blocks_unauthenticated_access(self):
        protected_pages = ['admin_dashboard', 'admin_gallery', 'admin_quotes', 'admin_settings']
        for route_name in protected_pages:
            with self.subTest(page=route_name):
                res = self.client.get(reverse(route_name))
                self.assertEqual(res.status_code, 302)
                self.assertIn(reverse('admin_login'), res['Location'])

        api_res = self.client.get(reverse('api_products_list'))
        self.assertEqual(api_res.status_code, 401)

    def test_public_and_admin_pages_render_with_their_stylesheets(self):
        self._login_admin()
        pages = {
            'home': '/static/front-end/home.css',
            'admin_dashboard': '/static/admin/dashbaord.css',
            'admin_gallery': '/static/admin/gallery.css',
            'admin_quotes': '/static/admin/quote.css',
            'admin_settings': '/static/admin/settings.css',
        }

        for route_name, stylesheet in pages.items():
            with self.subTest(page=route_name):
                response = self.client.get(reverse(route_name))

                self.assertEqual(response.status_code, 200)
                self.assertContains(response, f'href="{stylesheet}"')
                if route_name.startswith('admin_'):
                    self.assertContains(response, 'href="/static/admin/premium.css"')
                    self.assertContains(response, 'src="/static/admin/motion.js"')

        # Logout and verify login page renders its stylesheet
        self.client.get(reverse('admin_logout'))
        login_res = self.client.get(reverse('admin_login'))
        self.assertEqual(login_res.status_code, 200)
        self.assertContains(login_res, 'href="/static/admin/login.css"')

    def test_admin_pages_are_sr_branded_without_vvg_and_include_logo(self):
        login_res = self.client.get(reverse('admin_login'))
        self.assertEqual(login_res.status_code, 200)
        self.assertIn('/static/images/logo.jpeg', login_res.content.decode('utf-8'))

        self._login_admin()
        admin_routes = ['admin_dashboard', 'admin_gallery', 'admin_quotes', 'admin_settings']
        for route_name in admin_routes:
            with self.subTest(page=route_name):
                response = self.client.get(reverse(route_name))
                body = response.content.decode('utf-8')
                self.assertEqual(response.status_code, 200)
                self.assertNotIn('vvg', body.lower())
                self.assertIn('/static/images/logo.jpeg', body)
                self.assertIn('SR', body)


class SrBackendCatalogAndGalleryTests(TestCase):
    def _login_admin(self):
        ensure_seed_data()
        res = self.client.post(
            reverse('admin_login'),
            data=json.dumps({'email': 'srsteels02@gmail.com', 'password': 'Srsteels@2026'}),
            content_type='application/json',
        )
        self.assertEqual(res.status_code, 200)

    def test_add_new_product_category_and_product_reflects_on_home(self):
        # Seed defaults first and authenticate admin
        self.client.get(reverse('home'))
        self._login_admin()

        cat_res = self.client.post(
            reverse('api_category_save'),
            {
                'name': 'Waterproofing',
                'chip_label': 'Leak-Proof Range',
                'meta_tags': 'Dr. Fixit, Fosroc',
                'description': 'Waterproofing compounds for terraces and basements.',
                'is_active': 'true',
            },
        )
        self.assertEqual(cat_res.status_code, 200)
        cat_id = cat_res.json()['category']['id']

        prod_res = self.client.post(
            reverse('api_product_save'),
            {
                'category_id': cat_id,
                'sub_category': 'Terrace Protection',
                'brand': 'Dr. Fixit',
                'name': 'Pidiproof LW+',
                'description': 'Integral liquid waterproofing compound.',
                'variants': '1L, 5L, 20L',
                'applications': 'Concrete slabs and plastering.',
                'specs': json.dumps({'Pack Sizes': '1L, 5L, 20L', 'Finish': 'Liquid Admixture'}),
                'image_url': 'https://example.com/waterproofing.jpg',
                'is_visible': 'true',
            },
        )
        self.assertEqual(prod_res.status_code, 200)
        prod_db_id = prod_res.json()['product']['db_id']

        home_res = self.client.get(reverse('home'))
        self.assertContains(home_res, 'Waterproofing')
        self.assertContains(home_res, 'Pidiproof LW+')

        # Toggle visibility hides it from frontend
        self.client.post(reverse('api_product_toggle', args=[prod_db_id]))
        home_after_hide = self.client.get(reverse('home'))
        self.assertNotContains(home_after_hide, 'Pidiproof LW+')

        # Cleanup delete
        del_res = self.client.post(reverse('api_product_delete', args=[prod_db_id]))
        self.assertEqual(del_res.status_code, 200)
        self.assertFalse(Product.objects.filter(pk=prod_db_id).exists())
        self.assertTrue(ProductCategory.objects.filter(pk=cat_id).exists())

    def test_project_gallery_crud_reflects_on_home(self):
        self.client.get(reverse('home'))
        self._login_admin()

        manifest = [
            {'kind': 'url', 'url': 'https://example.com/warehouse-1.jpg', 'caption': 'Front View'},
            {'kind': 'url', 'url': 'https://example.com/warehouse-2.jpg', 'caption': 'Roofing Span'},
        ]
        proj_res = self.client.post(
            reverse('api_project_save'),
            {
                'title': 'SIPCOT Industrial Sheds',
                'category': 'Industrial Warehouses',
                'materials': 'Roofing Sheets, I Beams, MS Square Tubes',
                'location': 'SIPCOT Phase II, Hosur',
                'description': 'Supplied structural steel and roofing sheets for industrial sheds.',
                'image_manifest': json.dumps(manifest),
                'is_visible': 'true',
            },
        )
        self.assertEqual(proj_res.status_code, 200)
        proj_data = proj_res.json()['project']
        self.assertEqual(len(proj_data['images']), 2)

        home_res = self.client.get(reverse('home'))
        self.assertContains(home_res, 'SIPCOT Industrial Sheds')
        self.assertContains(home_res, 'Industrial Warehouses')

        # Edit project title
        edit_res = self.client.post(
            reverse('api_project_save'),
            {
                'db_id': proj_data['db_id'],
                'title': 'SIPCOT Phase II Warehouses',
                'category': 'Industrial Warehouses',
                'materials': 'PUF Panels, I Beams',
                'location': 'Hosur',
                'description': 'Updated project details.',
                'image_manifest': json.dumps([{'kind': 'existing', 'id': proj_data['image_records'][0]['id'], 'caption': 'Main'}]),
                'is_visible': 'true',
            },
        )
        self.assertEqual(edit_res.status_code, 200)
        self.assertEqual(len(edit_res.json()['project']['images']), 1)
        self.assertTrue(ProjectItem.objects.filter(title='SIPCOT Phase II Warehouses').exists())

    def test_quote_enquiry_and_settings_and_admin_login(self):
        self.client.get(reverse('home'))

        enq_res = self.client.post(
            reverse('api_enquiry_submit'),
            data=json.dumps({
                'full_name': 'Ramesh Kumar',
                'company_name': 'Hosur Builders',
                'mobile_number': '9876543210',
                'email_address': 'ramesh@example.com',
                'project_type': 'Residential',
                'product_interested': 'TMT Steel',
                'quantity_req': '10 Tons Shyam Steel 12mm',
                'message': 'Need quote for Matham site delivery.',
            }),
            content_type='application/json',
        )
        self.assertEqual(enq_res.status_code, 200)
        enq_id = enq_res.json()['enquiry']['id']

        # Wrong password fails with 401
        bad_login = self.client.post(
            reverse('admin_login'),
            data=json.dumps({'email': 'srsteels02@gmail.com', 'password': 'wrongpassword'}),
            content_type='application/json',
        )
        self.assertEqual(bad_login.status_code, 401)

        # Valid Gmail ID + password logs in and honors ?next=
        login_res = self.client.post(
            reverse('admin_login'),
            data=json.dumps({
                'email': 'srsteels02@gmail.com',
                'password': 'Srsteels@2026',
                'next': '/manage/quotes/',
            }),
            content_type='application/json',
        )
        self.assertEqual(login_res.status_code, 200)
        self.assertTrue(login_res.json()['ok'])
        self.assertEqual(login_res.json()['redirect'], '/manage/quotes/')

        quotes_page = self.client.get(reverse('admin_quotes'))
        self.assertContains(quotes_page, 'Ramesh Kumar')

        status_res = self.client.post(
            reverse('api_enquiry_status', args=[enq_id]),
            data=json.dumps({'status': 'Quoted', 'admin_notes': 'Sent rate via WhatsApp'}),
            content_type='application/json',
        )
        self.assertEqual(status_res.status_code, 200)
        self.assertEqual(QuoteEnquiry.objects.get(pk=enq_id).status, 'Quoted')

        set_res = self.client.post(
            reverse('api_settings_save'),
            data=json.dumps({'proprietor_name': 'MD', 'primary_phone': '7010568668'}),
            content_type='application/json',
        )
        self.assertEqual(set_res.status_code, 200)

    def test_home_uses_local_static_assets_and_reflects_site_settings(self):
        self._login_admin()
        self.client.post(
            reverse('api_settings_save'),
            data=json.dumps({
                'proprietor_name': 'Suresh Kumar',
                'primary_phone': '9988776655',
                'whatsapp_number': '9123456789',
                'email': 'sales@srsteels.in',
                'address': 'Plot 42, SIPCOT Phase 1, Hosur, Tamil Nadu 635126',
            }),
            content_type='application/json',
        )
        home_res = self.client.get(reverse('home'))
        self.assertEqual(home_res.status_code, 200)
        body = home_res.content.decode('utf-8')
        self.assertContains(home_res, '/static/front-end/home.css')
        self.assertContains(home_res, '/static/images/logo.webp')
        self.assertContains(home_res, '/static/images/CEMENTS/ultratech.jpg')
        self.assertContains(home_res, '/static/images/sheets-overall.jpeg')

        # Owner name, phone, WhatsApp, email, and address update in both Contact Us and Footer
        self.assertIn('<strong>Suresh Kumar</strong>', body)
        self.assertIn('<span>Suresh Kumar • Managing Director</span>', body)
        self.assertIn('href="tel:+919988776655"', body)
        self.assertIn('href="mailto:sales@srsteels.in"', body)
        self.assertIn('https://wa.me/919123456789', body)
        self.assertIn('Plot 42, SIPCOT Phase 1, Hosur, Tamil Nadu 635126', body)
        self.assertIn('https://www.google.com/maps/search/?api=1&amp;query=Plot+42%2C+SIPCOT+Phase+1%2C+Hosur%2C+Tamil+Nadu+635126', body)

    def test_sheets_and_updated_catalog_and_contact_details(self):
        home_res = self.client.get(reverse('home'))
        self.assertEqual(home_res.status_code, 200)
        home_body = home_res.content.decode('utf-8')

        # Contact Us: MD mentioned, Proprietor name removed, new address and S R STEELS map link present
        self.assertNotIn('G.R. Ananda Babu', home_body)
        self.assertIn('Managing Director', home_body)
        self.assertIn('Shop No 1 Near Kothur Circle Outer Ring Road, Matham Rd, Hosur, Bengaluru, Tamil Nadu 635109', home_body)
        self.assertIn('https://www.google.com/maps/place/S+R+STEELS/@12.7343628,77.8026334,17z/', home_body)
        self.assertIn('https://www.google.com/maps/embed?pb=!1m18!1m12!1m3!1d3891.6788322960747!2d77.80263339999999!3d12.7343628!', home_body)

        # Updated products & specs in home.html (and Setting Time removed from cement specs)
        self.assertNotIn('Setting Time', home_body)
        self.assertNotIn('product-specs-preview', home_body)
        self.assertIn('MS Round Pipes', home_body)
        self.assertIn('12 NB to 200 NB', home_body)
        self.assertIn('16 \\u00d7 16 mm to 200 \\u00d7 200 mm', home_body)
        self.assertIn('19 \\u00d7 19 mm to 200 \\u00d7 200 mm', home_body)
        self.assertIn('900 mm to 2500 mm', home_body)
        self.assertIn('0.35 mm to 50 mm (CR & HR Sheets/Plates)', home_body)
        self.assertIn('E250 to E350', home_body)
        self.assertIn('JK Wall Putty', home_body)
        self.assertIn('Glass Fibre Reinforced Polymer (GFRP)', home_body)
        self.assertIn('/static/images/TMT STEELS/SHYAM STEEL.jpg', home_body)
        self.assertIn('/static/images/TMT STEELS/GFRB.jpeg', home_body)

        # All 13 sheet products present inside Product Catalogue on home.html (no separate /sheets/ page)
        expected_sheets = [
            'Roofing Sheets',
            'UPVC Sheets',
            'PUF Panels',
            'MS Sheets',
            'Concrete Roofing Sheets',
            'GFRP (Glass Fibre Reinforced Polymer) Sheets',
            'Corrugated Polycarbonate Sheets',
            'Multiwall Polycarbonate Sheets',
            'Compact Clear Polycarbonate Sheets',
            'Embossed Polycarbonate Sheets',
            'Diamond Texture Polycarbonate Sheets',
            'Raindrop Texture Polycarbonate Sheets',
            'XLPE (Cross-Linked Polyethylene) Insulation Sheets',
        ]
        for sheet_name in expected_sheets:
            with self.subTest(sheet=sheet_name):
                self.assertIn(sheet_name, home_body)

    def test_category_toggle_and_move_and_gallery_arrangement(self):
        self.client.get(reverse('home'))
        self._login_admin()
        cats = list(ProductCategory.objects.order_by('display_order', 'id'))
        self.assertGreaterEqual(len(cats), 2)
        first_cat, second_cat = cats[0], cats[1]

        move_res = self.client.post(
            reverse('api_category_move', args=[second_cat.pk]),
            data=json.dumps({'direction': -1}),
            content_type='application/json',
        )
        self.assertEqual(move_res.status_code, 200)
        reordered = list(ProductCategory.objects.order_by('display_order', 'id'))
        self.assertEqual(reordered[0].pk, second_cat.pk)

        toggle_res = self.client.post(reverse('api_category_toggle', args=[first_cat.pk]))
        self.assertEqual(toggle_res.status_code, 200)
        self.assertFalse(toggle_res.json()['category']['is_active'])

        gallery_res = self.client.get(reverse('admin_gallery'))
        self.assertEqual(gallery_res.status_code, 200)
        self.assertContains(gallery_res, 'categoriesManageGrid')
        self.assertContains(gallery_res, 'productsAdminGrid')
        self.assertContains(gallery_res, 'projectsAdminGrid')
        self.assertNotContains(gallery_res, 'type="url"')


class MediaUploadAndServingTests(TestCase):
    def setUp(self):
        self.temp_media = tempfile.mkdtemp(prefix='sr_test_media_')
        self.addCleanup(lambda: shutil.rmtree(self.temp_media, ignore_errors=True))

    def _login_admin(self):
        ensure_seed_data()
        res = self.client.post(
            reverse('admin_login'),
            data=json.dumps({'email': 'srsteels02@gmail.com', 'password': 'Srsteels@2026'}),
            content_type='application/json',
        )
        self.assertEqual(res.status_code, 200)

    def test_uploaded_images_save_serve_under_debug_false_and_render_on_frontend_and_admin(self):
        with override_settings(MEDIA_ROOT=self.temp_media):
            self._login_admin()

            cat_bytes = b'\x89PNG\r\n\x1a\ncategory-image-bytes'
            prod_bytes = b'RIFF\x00\x00\x00\x00WEBPproduct-avif-or-webp'
            proj_bytes = b'\xff\xd8\xff\xe0project-jpeg-bytes'

            cat_file = SimpleUploadedFile('cat_cover.png', cat_bytes, content_type='image/png')
            cat_res = self.client.post(
                reverse('api_category_save'),
                {
                    'name': "Builder's Choice",
                    'chip_label': 'Custom Upload',
                    'description': 'Category with uploaded image.',
                    'is_active': 'true',
                    'image': cat_file,
                },
            )
            self.assertEqual(cat_res.status_code, 200)
            cat_data = cat_res.json()['category']
            self.assertTrue(cat_data['has_uploaded_image'])
            self.assertTrue(cat_data['image'].startswith('/media/categories/'))

            prod_file = SimpleUploadedFile('prod_photo.avif', prod_bytes, content_type='image/avif')
            prod_res = self.client.post(
                reverse('api_product_save'),
                {
                    'category_id': cat_data['id'],
                    'brand': 'SR Steels',
                    'name': "Engineer's Beam",
                    'description': 'Product with uploaded AVIF image.',
                    'is_visible': 'true',
                    'image': prod_file,
                },
            )
            self.assertEqual(prod_res.status_code, 200)
            prod_data = prod_res.json()['product']
            self.assertTrue(prod_data['has_uploaded_image'])
            self.assertTrue(prod_data['image'].startswith('/media/products/'))

            proj_file = SimpleUploadedFile('site_photo.jpg', proj_bytes, content_type='image/jpeg')
            proj_res = self.client.post(
                reverse('api_project_save'),
                {
                    'title': "Contractor's Site",
                    'category': 'Commercial Buildings',
                    'materials': 'TMT Steel, Cement',
                    'location': 'Hosur',
                    'description': 'Project with uploaded photo.',
                    'image_manifest': json.dumps([{'kind': 'upload', 'caption': 'Site Front'}]),
                    'uploaded_images': [proj_file],
                    'is_visible': 'true',
                },
            )
            self.assertEqual(proj_res.status_code, 200)
            proj_data = proj_res.json()['project']
            self.assertEqual(len(proj_data['images']), 1)
            self.assertTrue(proj_data['images'][0].startswith('/media/projects/'))

            # Verify all /media/* URLs are served even with DEBUG=False
            for url, expected_bytes in [
                (cat_data['image'], cat_bytes),
                (prod_data['image'], prod_bytes),
                (proj_data['images'][0], proj_bytes),
            ]:
                media_res = self.client.get(url)
                self.assertEqual(media_res.status_code, 200, f'Failed to serve {url}')
                body = b''.join(media_res.streaming_content) if media_res.streaming else media_res.content
                self.assertEqual(body, expected_bytes)

            # Verify frontend and admin gallery both include the uploaded media URLs
            home_res = self.client.get(reverse('home'))
            self.assertEqual(home_res.status_code, 200)
            self.assertContains(home_res, cat_data['image'])
            self.assertContains(home_res, prod_data['image'])
            self.assertContains(home_res, proj_data['images'][0])

            gallery_res = self.client.get(reverse('admin_gallery'))
            self.assertEqual(gallery_res.status_code, 200)
            self.assertContains(gallery_res, cat_data['image'])
            self.assertContains(gallery_res, prod_data['image'])
            self.assertContains(gallery_res, proj_data['images'][0])

            # Clearing uploaded image reverts cleanly to URL or fallback
            clear_res = self.client.post(
                reverse('api_product_save'),
                {
                    'db_id': prod_data['db_id'],
                    'category_id': cat_data['id'],
                    'brand': 'SR Steels',
                    'name': "Engineer's Beam",
                    'description': 'Cleared upload.',
                    'clear_uploaded_image': 'true',
                    'image_url': '',
                    'is_visible': 'true',
                },
            )
            self.assertEqual(clear_res.status_code, 200)
            self.assertFalse(clear_res.json()['product']['has_uploaded_image'])
            self.assertEqual(clear_res.json()['product']['image'], '/static/images/core construction/structural-steel.png')

            # Unsupported file extension is rejected cleanly without saving
            bad_file = SimpleUploadedFile('malware.html', b'<script>alert(1)</script>', content_type='text/html')
            bad_res = self.client.post(
                reverse('api_project_save'),
                {
                    'title': 'Invalid Upload Project',
                    'category': 'Bridges',
                    'description': 'Should fail.',
                    'image_manifest': json.dumps([{'kind': 'upload', 'caption': 'Bad'}]),
                    'uploaded_images': [bad_file],
                    'is_visible': 'true',
                },
            )
            self.assertEqual(bad_res.status_code, 400)
            self.assertFalse(ProjectItem.objects.filter(title='Invalid Upload Project').exists())
