import smtplib
from contextlib import redirect_stdout
from datetime import timedelta
from io import StringIO
from unittest.mock import patch

from django.conf import settings
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from accounts.models import OTP, User
from gyms.models import Gym
from members.models import Member
from accounts.views import OTPDeliveryError, send_otp


@override_settings(SECURE_SSL_REDIRECT=False)
class TenantIsolationTests(TestCase):
    def setUp(self):
        self.gym1 = Gym.objects.create(name='Fitness World', owner_name='Owner 1', address='A', city='C', state='S')
        self.gym2 = Gym.objects.create(name='Power Gym', owner_name='Owner 2', address='B', city='C', state='S')
        self.gym1.status = Gym.Status.APPROVED
        self.gym1.save(update_fields=['status'])
        self.gym2.status = Gym.Status.APPROVED
        self.gym2.save(update_fields=['status'])
        self.coach1 = User.objects.create_user(
            username='coach1', password='StrongPass123!', role=User.Role.COACH, gym=self.gym1)
        self.member1 = Member.objects.create(gym=self.gym1, full_name='Member One', gender='MALE')

    def test_member_ids_are_gym_scoped(self):
        member2 = Member.objects.create(gym=self.gym2, full_name='Member Two', gender='FEMALE')
        self.assertEqual(self.member1.member_id, 'GYM001-M001')
        self.assertEqual(member2.member_id, 'GYM002-M001')

    def test_coach_cannot_open_other_gym_member(self):
        member2 = Member.objects.create(gym=self.gym2, full_name='Member Two', gender='FEMALE')
        self.client.force_login(self.coach1)
        response = self.client.get(reverse('member_action', args=[member2.member_id]))
        self.assertEqual(response.status_code, 404)

    def test_pending_coach_login_message(self):
        self.gym1.status = Gym.Status.PENDING
        self.gym1.save(update_fields=['status'])
        response = self.client.post(reverse('login'), {'username': 'coach1', 'password': 'StrongPass123!'}, follow=True)
        self.assertContains(response, 'awaiting platform approval')


@override_settings(
    DEBUG=True,
    OTP_DEVELOPMENT_MODE=False,
    EMAIL_BACKEND='django.core.mail.backends.smtp.EmailBackend',
    EMAIL_HOST='smtp.gmail.com',
    EMAIL_PORT=587,
    EMAIL_USE_TLS=True,
    EMAIL_HOST_USER='gymtrack@example.com',
    EMAIL_HOST_PASSWORD='test-app-password',
    SECURE_SSL_REDIRECT=False,
)
class OTPEmailDeliveryTests(TestCase):
    def test_real_delivery_mode_sends_email_even_with_debug_enabled(self):
        console = StringIO()
        sent_messages = []

        def capture_message(message, fail_silently=False):
            sent_messages.append(message)
            return 1

        with redirect_stdout(console), patch(
            'accounts.views.EmailMultiAlternatives.send',
            autospec=True,
            side_effect=capture_message,
        ) as send:
            otp = send_otp(recipient_email='member@example.com', purpose='test')

        self.assertEqual(send.call_count, 1)
        message = sent_messages[0]
        self.assertEqual(message.to, ['member@example.com'])
        self.assertIn(otp.code, message.body)
        self.assertIn(otp.code, message.alternatives[0][0])
        self.assertEqual(message.alternatives[0][1], 'text/html')
        self.assertEqual(console.getvalue(), '')
        self.assertGreater(otp.expires_at, otp.created_at)

    @override_settings(OTP_DEVELOPMENT_MODE=True, DEBUG=False)
    def test_development_mode_prints_code_and_does_not_send_email(self):
        console = StringIO()
        with redirect_stdout(console), patch('accounts.views.EmailMultiAlternatives.send') as send:
            otp = send_otp(recipient_email='member@example.com', purpose='test')

        self.assertIn(otp.code, console.getvalue())
        send.assert_not_called()

    def test_smtp_authentication_failure_raises_clear_delivery_error(self):
        with self.assertLogs('accounts.views', level='ERROR'):
            with patch(
                'accounts.views.EmailMultiAlternatives.send',
                side_effect=smtplib.SMTPAuthenticationError(535, b'authentication failed'),
            ):
                with self.assertRaisesMessage(OTPDeliveryError, 'could not send the verification email through Gmail'):
                    send_otp(recipient_email='member@example.com', purpose='test')

    @override_settings(EMAIL_HOST_USER='', EMAIL_HOST_PASSWORD='')
    def test_missing_gmail_credentials_show_configuration_message(self):
        response = self.client.post(reverse('gym_register'), {
            'gym_name': 'Delivery Test Gym',
            'owner_name': 'Test Owner',
            'email': 'owner@example.com',
            'mobile': '',
            'address': 'Test Address',
            'city': 'Test City',
            'state': 'Test State',
            'verification_method': 'email',
            'password': 'StrongPass123!',
            'confirm_password': 'StrongPass123!',
        }, follow=True)

        self.assertContains(response, 'Gmail OTP email is not configured')
        self.assertFalse(Gym.objects.filter(name='Delivery Test Gym').exists())
        self.assertFalse(User.objects.filter(email='owner@example.com').exists())
        self.assertFalse(OTP.objects.filter(email='owner@example.com').exists())


@override_settings(SECURE_SSL_REDIRECT=False)
class OTPVerificationTests(TestCase):
    def setUp(self):
        self.gym = Gym.objects.create(
            name='OTP Test Gym',
            owner_name='OTP Test Owner',
            address='Test Address',
            city='Test City',
            state='Test State',
        )
        session = self.client.session
        session['pending_registration'] = {'gym_id': self.gym.id, 'user_id': 1, 'method': 'email'}
        session.save()

    def create_otp(self, expires_at):
        return OTP.objects.create(
            email='owner@example.com',
            code='123456',
            purpose='gym_registration',
            method=OTP.METHOD_EMAIL,
            gym=self.gym,
            expires_at=expires_at,
        )

    def test_otp_is_expired_at_the_exact_expiration_time(self):
        expiration = timezone.now() + timedelta(minutes=5)
        otp = self.create_otp(expiration)

        with patch('accounts.views.timezone.now', return_value=expiration):
            response = self.client.post(reverse('gym_verify'), {'code': otp.code})

        self.assertEqual(response.status_code, 200)
        otp.refresh_from_db()
        self.assertFalse(otp.used)

    def test_successfully_verified_otp_cannot_be_reused(self):
        otp = self.create_otp(timezone.now() + timedelta(minutes=5))

        response = self.client.post(reverse('gym_verify'), {'code': otp.code})

        self.assertRedirects(response, reverse('home'))
        otp.refresh_from_db()
        self.assertTrue(otp.used)

        session = self.client.session
        session['pending_registration'] = {'gym_id': self.gym.id, 'user_id': 1, 'method': 'email'}
        session.save()
        response = self.client.post(reverse('gym_verify'), {'code': otp.code})

        self.assertEqual(response.status_code, 200)
        otp.refresh_from_db()
        self.assertTrue(otp.used)


class HTTPSecurityTests(TestCase):
    def test_http_requests_are_redirected_to_https(self):
        response = self.client.get(reverse('login'))

        self.assertEqual(response.status_code, 301)
        self.assertEqual(response['Location'], f'https://testserver{reverse("login")}')

    def test_https_login_page_sets_secure_cookies(self):
        response = self.client.get(reverse('login'), secure=True)

        self.assertEqual(response.status_code, 200)
        self.assertTrue(settings.SESSION_COOKIE_SECURE)
        self.assertTrue(settings.CSRF_COOKIE_SECURE)
        self.assertTrue(response.cookies['csrftoken']['secure'])


@override_settings(SECURE_SSL_REDIRECT=False)
class LoginIdentifierTests(TestCase):
    password = 'StrongPass123!'

    def setUp(self):
        self.gym = Gym.objects.create(
            name='Login Test Gym',
            owner_name='Login Test Owner',
            address='Test Address',
            city='Test City',
            state='Test State',
            status=Gym.Status.APPROVED,
        )
        self.coach = User.objects.create_user(
            username='coach-handle',
            email='coach@example.com',
            phone='5551110001',
            password=self.password,
            role=User.Role.COACH,
            gym=self.gym,
        )
        self.member = User.objects.create_user(
            username='member-handle',
            email='member@example.com',
            phone='5552220002',
            password=self.password,
            role=User.Role.MEMBER,
            gym=self.gym,
        )

    def assert_can_log_in_with(self, user, identifier):
        response = self.client.post(
            reverse('login'),
            {'username': identifier, 'password': self.password},
            secure=True,
        )

        self.assertEqual(response.status_code, 302)
        self.assertEqual(response['Location'], reverse('dashboard'))
        self.assertEqual(self.client.session.get('_auth_user_id'), str(user.pk))
        self.assertTrue(response.cookies['sessionid']['secure'])
        self.client.logout()

    def test_coach_can_log_in_with_email_or_username(self):
        self.assert_can_log_in_with(self.coach, self.coach.email)
        self.assert_can_log_in_with(self.coach, self.coach.username)

    def test_member_can_log_in_with_email_or_username(self):
        self.assert_can_log_in_with(self.member, self.member.email)
        self.assert_can_log_in_with(self.member, self.member.username)

    def test_phone_number_login_is_rejected_for_coach_and_member(self):
        for user in (self.coach, self.member):
            with self.subTest(role=user.role):
                response = self.client.post(
                    reverse('login'),
                    {'username': user.phone, 'password': self.password},
                    secure=True,
                )

                self.assertEqual(response.status_code, 200)
                self.assertNotIn('_auth_user_id', self.client.session)

    def test_login_page_does_not_offer_phone_number_login(self):
        response = self.client.get(reverse('login'), secure=True)

        self.assertContains(response, 'Email or Username')
        self.assertNotContains(response, 'Mobile')
