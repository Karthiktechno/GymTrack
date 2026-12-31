import logging
import secrets
import smtplib
from datetime import timedelta
from urllib.parse import urlencode
from urllib.request import Request, urlopen

from django.conf import settings
from django.contrib import messages
from django.contrib.auth import authenticate, login, logout
from django.contrib.auth.decorators import login_required
from django.core.mail import EmailMultiAlternatives
from django.core.mail.message import BadHeaderError
from django.db import transaction
from django.db.models import Count, F, Sum
from django.shortcuts import get_object_or_404, redirect, render
from django.template.loader import render_to_string
from django.utils import timezone
from django.views.decorators.http import require_POST
from django.http import HttpResponse, HttpResponseForbidden

from .forms import GymRegistrationForm, OTPForm
from .models import OTP, User
from gyms.models import Gym
from members.models import Member, WeightRecord
from memberships.models import Membership
from attendance.models import Attendance
from payments.models import Payment
from notifications.models import Notification

logger = logging.getLogger(__name__)


class OTPDeliveryError(Exception):
    pass


def home(request):
    return render(request, 'home.html')


@transaction.atomic
def send_otp(recipient_email='', recipient_phone='', purpose='verification', gym=None):
    code = f'{secrets.randbelow(900000) + 100000}'
    otp = OTP.objects.create(
        email=recipient_email, phone=recipient_phone, code=code, purpose=purpose,
        method='email' if recipient_email else 'sms', gym=gym,
        expires_at=timezone.now() + timedelta(minutes=5),
    )
    if settings.OTP_DEVELOPMENT_MODE:
        destination = recipient_email or recipient_phone
        print(f'[GYMTRACK DEVELOPMENT OTP] {destination}: {code}')
    elif recipient_email:
        _send_email_otp(recipient_email, code)
    else:
        authkey = getattr(settings, 'MSG91_AUTHKEY', '')
        template_id = getattr(settings, 'MSG91_OTP_TEMPLATE_ID', '')
        if not authkey or not template_id:
            raise OTPDeliveryError('MSG91 OTP delivery is not configured. Set MSG91 credentials in .env.')
        data = urlencode({'authkey': authkey, 'mobile': recipient_phone, 'otp': code, 'template_id': template_id}).encode()
        try:
            response = urlopen(Request('https://control.msg91.com/api/v5/otp', data=data, method='POST'), timeout=10)
        except OSError as exc:
            logger.exception('MSG91 OTP delivery failed.')
            raise OTPDeliveryError('GymTrack could not deliver the SMS OTP through MSG91. Check its configuration and try again.') from exc
        if response.status != 200:
            raise OTPDeliveryError('MSG91 did not accept the SMS OTP. Please check the provider settings and try again.')
    return otp


def _send_email_otp(recipient_email, code):
    smtp_backend = 'django.core.mail.backends.smtp.EmailBackend'
    if (
        settings.EMAIL_BACKEND != smtp_backend
        or settings.EMAIL_HOST.lower() != 'smtp.gmail.com'
        or settings.EMAIL_PORT != 587
        or not settings.EMAIL_USE_TLS
        or not settings.EMAIL_HOST_USER
        or not settings.EMAIL_HOST_PASSWORD
    ):
        raise OTPDeliveryError(
            'Gmail OTP email is not configured. Set Gmail SMTP credentials and '
            'EMAIL_BACKEND in your .env file, or enable OTP_DEVELOPMENT_MODE for local testing.'
        )

    subject = 'Your GymTrack verification code'
    context = {'otp': code}
    message = EmailMultiAlternatives(
        subject=subject,
        body=render_to_string('emails/otp_email.txt', context),
        from_email=settings.DEFAULT_FROM_EMAIL,
        to=[recipient_email],
    )
    message.attach_alternative(render_to_string('emails/otp_email.html', context), 'text/html')

    try:
        sent_count = message.send(fail_silently=False)
    except (BadHeaderError, OSError, smtplib.SMTPException) as exc:
        logger.exception('Gmail SMTP OTP delivery failed.')
        raise OTPDeliveryError(
            'GymTrack could not send the verification email through Gmail. '
            'Check your internet connection, Gmail address, and Google App Password in .env.'
        ) from exc
    if sent_count != 1:
        logger.error('Gmail SMTP did not accept the OTP email for delivery.')
        raise OTPDeliveryError(
            'Gmail did not accept the verification email. Please check the SMTP settings and try again.'
        )

def gym_register(request):
    if request.method == 'POST':
        form = GymRegistrationForm(request.POST)
        if form.is_valid():
            data = form.cleaned_data
            existing = User.objects.filter(email=data['email']).exists() if data['email'] else False
            if not existing and data['mobile']:
                existing = User.objects.filter(phone=data['mobile']).exists()
            if existing:
                messages.error(request, 'An account already exists with that email or mobile number.')
                return render(request, 'gym_register.html', {'form': form})
            try:
                with transaction.atomic():
                    gym = Gym.objects.create(
                        name=data['gym_name'], owner_name=data['owner_name'], email=data['email'],
                        mobile=data['mobile'], address=data['address'], city=data['city'], state=data['state'])
                    user = User.objects.create_user(
                        username=data['email'] or data['mobile'], email=data['email'], password=data['password'],
                        first_name=data['owner_name'], phone=data['mobile'], role=User.Role.COACH, gym=gym)
                    send_otp(data['email'] if data['verification_method'] == 'email' else '',
                             data['mobile'] if data['verification_method'] == 'sms' else '',
                             'gym_registration', gym)
            except OTPDeliveryError as exc:
                messages.error(request, str(exc))
                return render(request, 'gym_register.html', {'form': form})
            request.session['pending_registration'] = {'gym_id': gym.id, 'user_id': user.id,
                                                        'method': data['verification_method']}
            return redirect('gym_verify')
    else:
        form = GymRegistrationForm()
    return render(request, 'gym_register.html', {'form': form})

def gym_verify(request):
    pending = request.session.get('pending_registration')
    if not pending:
        return redirect('gym_register')
    if request.method == 'POST':
        form = OTPForm(request.POST)
        if form.is_valid():
            otp = OTP.objects.filter(gym_id=pending['gym_id'], purpose='gym_registration', used=False).order_by('-created_at').first()
            if not otp or timezone.now() >= otp.expires_at:
                messages.error(request, 'OTP expired. Please register again.')
            elif otp.attempts >= 5:
                messages.error(request, 'Too many OTP attempts.')
            elif otp.code != form.cleaned_data['code']:
                otp.attempts += 1
                otp.save(update_fields=['attempts'])
                messages.error(request, 'Invalid OTP.')
            else:
                otp.used = True
                otp.save(update_fields=['used'])
                request.session.pop('pending_registration', None)
                messages.success(request, 'Application submitted. Your gym is awaiting platform approval.')
                return redirect('home')
    else:
        form = OTPForm()
    return render(request, 'otp_verify.html', {'form': form, 'title': 'Verify Gym Registration'})

def gym_login(request):
    if request.method == 'POST':
        identifier = request.POST.get('username', '').strip()
        password = request.POST.get('password', '')
        if User.objects.filter(phone=identifier).exists():
            user = None
        else:
            user = User.objects.filter(username=identifier).first() or User.objects.filter(email__iexact=identifier).first()
        if user and user.role == User.Role.COACH and user.gym and user.gym.status == Gym.Status.PENDING:
            messages.warning(request, 'Your gym application is awaiting platform approval.')
            return redirect('login')
        authenticated = authenticate(request, username=user.username if user else identifier, password=password)
        if authenticated:
            login(request, authenticated)
            return redirect('dashboard')
        messages.error(request, 'Invalid login credentials.')
    return render(request, 'login.html')

def logout_view(request):
    logout(request)
    return redirect('home')

def forgot_password(request):
    if request.method == 'POST':
        identifier = request.POST.get('identifier', '').strip()
        method = request.POST.get('method', 'email')
        user = User.objects.filter(email=identifier).first() if method == 'email' else User.objects.filter(phone=identifier).first()
        if not user:
            messages.error(request, 'No account is registered with that contact.')
            return redirect('forgot_password')
        request.session['password_reset'] = {'user_id': user.id, 'method': method}
        try:
            send_otp(user.email if method == 'email' else '', user.phone if method == 'sms' else '', 'password_reset', user.gym)
        except OTPDeliveryError as exc:
            messages.error(request, str(exc))
            return redirect('forgot_password')
        return redirect('password_reset_verify')
    return render(request, 'forgot_password.html')

def password_reset_verify(request):
    pending = request.session.get('password_reset')
    if not pending:
        return redirect('forgot_password')
    user = get_object_or_404(User, id=pending['user_id'])
    if request.method == 'POST':
        otp = OTP.objects.filter(purpose='password_reset', used=False).order_by('-created_at').first()
        code = request.POST.get('code', '')
        password = request.POST.get('password', '')
        confirm = request.POST.get('confirm_password', '')
        if not otp or timezone.now() >= otp.expires_at or otp.code != code:
            messages.error(request, 'Invalid or expired OTP.')
        elif password != confirm or len(password) < 8:
            messages.error(request, 'Passwords must match and contain at least 8 characters.')
        else:
            otp.used = True
            otp.save(update_fields=['used'])
            user.set_password(password)
            user.save(update_fields=['password'])
            request.session.pop('password_reset', None)
            messages.success(request, 'Password changed. Please sign in.')
            return redirect('login')
    return render(request, 'password_reset_verify.html')

@login_required
def dashboard(request):
    user = request.user
    if user.role == User.Role.PLATFORM_OWNER or user.is_superuser:
        return redirect('platform_dashboard')
    if user.role == User.Role.COACH:
        if not user.gym or user.gym.status != Gym.Status.APPROVED:
            return redirect('login')
        return redirect('coach_dashboard')
    return redirect('member_dashboard')

@login_required
def platform_dashboard(request):
    if request.user.role != User.Role.PLATFORM_OWNER and not request.user.is_superuser:
        return HttpResponseForbidden()
    gyms = Gym.objects.all().order_by('-created_at')
    counts = {status: gyms.filter(status=status).count() for status in Gym.Status.values}
    counts['total'] = gyms.count()
    return render(request, 'platform_dashboard.html', {'gyms': gyms, 'counts': counts})

@login_required
@require_POST
def update_gym_status(request, gym_id, status):
    if request.user.role != User.Role.PLATFORM_OWNER and not request.user.is_superuser:
        return HttpResponseForbidden()
    gym = get_object_or_404(Gym, gym_id=gym_id)
    if status not in Gym.Status.values:
        return HttpResponseForbidden()
    gym.status = status
    gym.save(update_fields=['status'])
    messages.success(request, f'{gym.name} status updated to {status}.')
    return redirect('platform_dashboard')

@login_required
def coach_dashboard(request):
    gym = request.user.gym
    if request.user.role != User.Role.COACH or not gym or gym.status != Gym.Status.APPROVED:
        return HttpResponseForbidden()
    today = timezone.localdate()
    members = Member.objects.filter(gym=gym)
    memberships = Membership.objects.filter(gym=gym)
    for membership in memberships.annotate(balance_field=F('total_fee') - F('amount_paid')).filter(balance_field__gt=0):
        due = membership.next_due_date
        if due and ((due - today).days in (7, 3) or due <= today):
            title = 'Membership fee reminder'
            message = f'{membership.member.full_name} has a {membership.balance} balance due on {due}.'
            recipients = [request.user]
            if membership.member.user:
                recipients.append(membership.member.user)
            for recipient in recipients:
                if not Notification.objects.filter(gym=gym, recipient=recipient, title=title, message=message).exists():
                    Notification.objects.create(gym=gym, recipient=recipient, title=title, message=message)
    return render(request, 'coach_dashboard.html', {
        'gym': gym, 'members': members,
        'total_members': members.count(),
        'normal_count': members.filter(training_category='NORMAL').count(),
        'personal_count': members.filter(training_category='PERSONAL').count(),
        'today_present': Attendance.objects.filter(gym=gym, date=today, status='PRESENT').count(),
        'today_absent': Attendance.objects.filter(gym=gym, date=today, status='ABSENT').count(),
        'monthly_revenue': Payment.objects.filter(gym=gym, date__year=today.year, date__month=today.month).aggregate(total=Sum('amount'))['total'] or 0,
        'overdue': memberships.filter(end_date__lt=today).count(),
        'memberships': memberships.order_by('-created_at')[:10],
    })

@login_required
def member_dashboard(request):
    member = getattr(request.user, 'member_profile', None)
    if not member:
        return HttpResponseForbidden()
    records = member.attendance_records.all()
    present = records.filter(status='PRESENT').count()
    absent = records.filter(status='ABSENT').count()
    total = present + absent
    weights = member.weight_records.order_by('-date')[:12]
    return render(request, 'member_dashboard.html', {
        'member': member, 'present': present, 'absent': absent,
        'percentage': round(present * 100 / total, 1) if total else 0,
        'weights': weights, 'memberships': member.memberships.order_by('-created_at'),
        'payments': member.payments.order_by('-date'), 'notifications': request.user.notifications.order_by('-created_at')[:20],
    })

@login_required
def add_member(request):
    gym = request.user.gym
    if request.user.role != User.Role.COACH or not gym or gym.status != Gym.Status.APPROVED:
        return HttpResponseForbidden()
    if request.method == 'POST':
        member = Member.objects.create(
            gym=gym, full_name=request.POST['full_name'], gender=request.POST['gender'],
            age=request.POST.get('age') or None, date_of_birth=request.POST.get('date_of_birth') or None,
            weight=request.POST.get('weight') or None, height=request.POST.get('height') or None,
            email=request.POST.get('email', ''), mobile=request.POST.get('mobile', ''),
            address=request.POST.get('address', ''), training_category=request.POST['training_category'],
            workout_timing=request.POST.get('workout_timing', ''))
        messages.success(request, f'Member {member.member_id} created.')
        return redirect('coach_dashboard')
    return render(request, 'member_form.html')

@login_required
def member_action(request, member_id):
    gym = request.user.gym
    member = get_object_or_404(Member, member_id=member_id, gym=gym)
    if request.user.role != User.Role.COACH:
        return HttpResponseForbidden()
    if request.method == 'POST':
        action = request.POST.get('action')
        if action == 'membership':
            Membership.objects.create(
                member=member, gym=gym, training_category=request.POST['training_category'],
                plan_name=request.POST['plan_name'], total_fee=request.POST['total_fee'],
                amount_paid=request.POST.get('amount_paid', 0), payment_date=request.POST.get('payment_date') or None,
                start_date=request.POST['start_date'], end_date=request.POST['end_date'],
                next_due_date=request.POST.get('next_due_date') or None)
        elif action == 'attendance':
            Attendance.objects.update_or_create(
                member=member, gym=gym, date=request.POST['date'],
                defaults={'status': request.POST['status'], 'marked_by': request.user})
        elif action == 'weight':
            WeightRecord.objects.create(
                member=member, gym=gym, weight=request.POST['weight'], date=request.POST['date'],
                recorded_by=request.user)
        elif action == 'deactivate':
            member.is_active = False
            member.save(update_fields=['is_active'])
        elif action == 'reactivate':
            member.is_active = True
            member.save(update_fields=['is_active'])
        elif action == 'timing':
            member.workout_timing = request.POST['workout_timing']
            member.save(update_fields=['workout_timing'])
        elif action == 'invite':
            if not member.email and not member.mobile:
                messages.error(request, 'Add an email or mobile number before sending an invitation.')
            elif member.email:
                if settings.DEBUG:
                    print(f'[GYMTRACK LOCAL INVITE] {member.email}: {gym.name} / {gym.gym_id}')
                else:
                    send_mail(
                        f'Activate your {gym.name} GymTrack account',
                        f'Open GymTrack and activate member {member.member_id} for {gym.gym_id}.',
                        settings.DEFAULT_FROM_EMAIL, [member.email], fail_silently=False)
                messages.success(request, 'Member invitation sent.')
        return redirect('member_action', member_id=member_id)
    return render(request, 'member_detail.html', {'member': member})

@login_required
def record_payment(request, membership_id):
    membership = get_object_or_404(Membership, id=membership_id, gym=request.user.gym)
    if request.user.role != User.Role.COACH:
        return HttpResponseForbidden()
    if request.method == 'POST':
        amount = __import__('decimal').Decimal(request.POST['amount'])
        membership.amount_paid += amount
        membership.save(update_fields=['amount_paid'])
        Payment.objects.create(
            member=membership.member, membership=membership, gym=membership.gym, amount=amount,
            date=request.POST['date'], method=request.POST['method'],
            remaining_balance=membership.balance, recorded_by=request.user)
        if membership.member.user:
            Notification.objects.create(
                gym=membership.gym, recipient=membership.member.user,
                title='Payment received', message=f'Payment of {amount} received for {membership.plan_name}.')
        return redirect('member_action', member_id=membership.member.member_id)
    return render(request, 'payment_form.html', {'membership': membership})

def member_activate(request):
    if request.method == 'POST':
        gym_id = request.POST.get('gym_id', '').strip()
        contact = request.POST.get('contact', '').strip()
        method = request.POST.get('method', 'email')
        gym = Gym.objects.filter(gym_id=gym_id, status=Gym.Status.APPROVED).first()
        member = Member.objects.filter(gym=gym, email=contact).first() if gym and method == 'email' else None
        if gym and method == 'sms':
            member = Member.objects.filter(gym=gym, mobile=contact).first()
        if not member:
            messages.error(request, 'Your contact information is not registered with this gym. Please contact your coach.')
            return redirect('member_activate')
        request.session['member_activation'] = {'member_id': member.id, 'method': method}
        try:
            send_otp(member.email if method == 'email' else '', member.mobile if method == 'sms' else '', 'member_activation', gym)
        except OTPDeliveryError as exc:
            messages.error(request, str(exc))
            return redirect('member_activate')
        return redirect('member_activation_verify')
    return render(request, 'member_activate.html')

def member_activation_verify(request):
    pending = request.session.get('member_activation')
    if not pending:
        return redirect('member_activate')
    member = get_object_or_404(Member, id=pending['member_id'])
    if request.method == 'POST':
        form = OTPForm(request.POST)
        if form.is_valid():
            otp = OTP.objects.filter(gym=member.gym, purpose='member_activation', used=False).order_by('-created_at').first()
            if not otp or timezone.now() >= otp.expires_at:
                messages.error(request, 'OTP expired.')
            elif otp.code != form.cleaned_data['code']:
                otp.attempts += 1
                otp.save(update_fields=['attempts'])
                messages.error(request, 'Invalid OTP.')
            else:
                password = request.POST.get('password')
                confirm = request.POST.get('confirm_password')
                if not password or password != confirm:
                    messages.error(request, 'Passwords do not match.')
                else:
                    otp.used = True
                    otp.save(update_fields=['used'])
                    if not member.user:
                        identifier = member.email or member.mobile
                        user = User.objects.create_user(
                            username=identifier, email=member.email, phone=member.mobile,
                            password=password, role=User.Role.MEMBER, gym=member.gym)
                        member.user = user
                        member.save(update_fields=['user'])
                    else:
                        member.user.set_password(password)
                        member.user.save(update_fields=['password'])
                    request.session.pop('member_activation', None)
                    messages.success(request, 'Account activated. You can now log in.')
                    return redirect('login')
    return render(request, 'member_activation_verify.html')
