from collections import defaultdict
from decimal import Decimal

from django.contrib import messages
from django.contrib.auth import login
from django.contrib.auth.decorators import login_required
from django.contrib.auth.mixins import LoginRequiredMixin
from django.contrib.auth.models import User
from django.db.models import Count, Sum
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse_lazy
from django.views.generic import CreateView, DeleteView, UpdateView

from .forms import AddMemberForm, ExpenseForm, GroupForm, JoinGroupForm, ProfileForm, RegisterForm, UserProfileForm
from .models import Expense, ExpenseGroup, Membership, Profile


def display_name(user):
    return user.get_full_name() or user.username


def user_groups(user):
    return ExpenseGroup.objects.filter(memberships__user=user).distinct()


def require_group_member(group, user):
    return get_object_or_404(Membership, group=group, user=user)


def is_group_admin(group, user):
    return Membership.objects.filter(group=group, user=user, role=Membership.Role.ADMIN).exists()


def group_balances(group):
    balances = defaultdict(Decimal)
    for expense in group.expenses.select_related('paid_by').prefetch_related('participants__user'):
        balances[expense.paid_by] += expense.amount
        for participant in expense.participants.all():
            balances[participant.user] -= participant.share
    return sorted(balances.items(), key=lambda item: display_name(item[0]).lower())


def balance_rows(balances):
    return [
        {
            'user': user,
            'amount': amount,
            'amount_abs': abs(amount),
        }
        for user, amount in balances
    ]


def settlements_from_balances(balances):
    debtors = [[user, -amount] for user, amount in balances if amount < 0]
    creditors = [[user, amount] for user, amount in balances if amount > 0]
    settlements = []
    i = j = 0
    while i < len(debtors) and j < len(creditors):
        debtor, debt = debtors[i]
        creditor, credit = creditors[j]
        amount = min(debt, credit)
        if amount > Decimal('0.00'):
            settlements.append((debtor, creditor, amount))
        debtors[i][1] -= amount
        creditors[j][1] -= amount
        if debtors[i][1] <= Decimal('0.01'):
            i += 1
        if creditors[j][1] <= Decimal('0.01'):
            j += 1
    return settlements


def landing(request):
    if request.user.is_authenticated:
        return redirect('dashboard')
    return render(request, 'core/landing.html')


def register(request):
    if request.user.is_authenticated:
        return redirect('dashboard')
    form = RegisterForm(request.POST or None)
    if request.method == 'POST' and form.is_valid():
        user = form.save()
        login(request, user)
        messages.success(request, 'Welcome! Your account is ready.')
        return redirect('dashboard')
    return render(request, 'registration/register.html', {'form': form})


@login_required
def dashboard(request):
    groups = user_groups(request.user).annotate(expense_count=Count('expenses'), total_spent=Sum('expenses__amount'))
    recent_expenses = Expense.objects.filter(group__in=groups).select_related('group', 'paid_by')[:8]
    totals = {
        'groups': groups.count(),
        'expenses': Expense.objects.filter(group__in=groups).count(),
        'spent': Expense.objects.filter(group__in=groups).aggregate(total=Sum('amount'))['total'] or Decimal('0.00'),
    }
    return render(request, 'core/dashboard.html', {'groups': groups, 'recent_expenses': recent_expenses, 'totals': totals})


@login_required
def profile(request):
    profile_obj, _ = Profile.objects.get_or_create(user=request.user)
    user_form = UserProfileForm(request.POST or None, instance=request.user)
    profile_form = ProfileForm(request.POST or None, request.FILES or None, instance=profile_obj)
    if request.method == 'POST' and user_form.is_valid() and profile_form.is_valid():
        user_form.save()
        profile_form.save()
        messages.success(request, 'Profile updated successfully.')
        return redirect('profile')
    return render(request, 'core/profile.html', {'user_form': user_form, 'profile_form': profile_form})


class GroupCreateView(LoginRequiredMixin, CreateView):
    model = ExpenseGroup
    form_class = GroupForm
    template_name = 'core/group_form.html'

    def form_valid(self, form):
        form.instance.created_by = self.request.user
        response = super().form_valid(form)
        Membership.objects.create(group=self.object, user=self.request.user, role=Membership.Role.ADMIN)
        messages.success(self.request, 'Group created. Invite your friends now.')
        return response


class GroupUpdateView(LoginRequiredMixin, UpdateView):
    model = ExpenseGroup
    form_class = GroupForm
    template_name = 'core/group_form.html'

    def get_queryset(self):
        return user_groups(self.request.user)

    def dispatch(self, request, *args, **kwargs):
        group = self.get_object()
        if not is_group_admin(group, request.user):
            messages.error(request, 'Only group admins can edit this group.')
            return redirect(group)
        return super().dispatch(request, *args, **kwargs)


class GroupDeleteView(LoginRequiredMixin, DeleteView):
    model = ExpenseGroup
    template_name = 'core/confirm_delete.html'
    success_url = reverse_lazy('dashboard')

    def get_queryset(self):
        return user_groups(self.request.user)

    def dispatch(self, request, *args, **kwargs):
        group = self.get_object()
        if not is_group_admin(group, request.user):
            messages.error(request, 'Only group admins can delete this group.')
            return redirect(group)
        return super().dispatch(request, *args, **kwargs)


@login_required
def join_group(request):
    form = JoinGroupForm(request.POST or None)
    if request.method == 'POST' and form.is_valid():
        code = form.cleaned_data['invite_code'].strip().upper()
        group = get_object_or_404(ExpenseGroup, invite_code=code)
        Membership.objects.get_or_create(group=group, user=request.user, defaults={'role': Membership.Role.MEMBER})
        messages.success(request, f'You joined {group.name}.')
        return redirect(group)
    return render(request, 'core/join_group.html', {'form': form})


@login_required
def group_detail(request, pk):
    group = get_object_or_404(user_groups(request.user), pk=pk)
    members = group.memberships.select_related('user')
    expenses = group.expenses.select_related('paid_by').prefetch_related('participants__user')
    balances = group_balances(group)
    settlements = settlements_from_balances(balances)
    add_member_form = AddMemberForm(group=group) if is_group_admin(group, request.user) else None
    return render(request, 'core/group_detail.html', {
        'group': group,
        'members': members,
        'expenses': expenses,
        'balances': balance_rows(balances),
        'settlements': settlements,
        'is_admin': is_group_admin(group, request.user),
        'add_member_form': add_member_form,
    })


@login_required
def add_member(request, pk):
    group = get_object_or_404(user_groups(request.user), pk=pk)
    if not is_group_admin(group, request.user):
        messages.error(request, 'Only group admins can add members.')
        return redirect(group)
    form = AddMemberForm(request.POST or None, group=group)
    if request.method == 'POST' and form.is_valid():
        Membership.objects.create(group=group, user=form.cleaned_data['member'])
        messages.success(request, 'Member added.')
    return redirect(group)


@login_required
def remove_member(request, pk, user_id):
    group = get_object_or_404(user_groups(request.user), pk=pk)
    if request.method != 'POST':
        return redirect(group)
    if not is_group_admin(group, request.user):
        messages.error(request, 'Only group admins can remove members.')
        return redirect(group)
    target = get_object_or_404(User, pk=user_id)
    if target == group.created_by:
        messages.error(request, 'Group creator cannot be removed.')
    else:
        Membership.objects.filter(group=group, user=target).delete()
        messages.success(request, 'Member removed.')
    return redirect(group)


@login_required
def expense_create(request, group_pk):
    group = get_object_or_404(user_groups(request.user), pk=group_pk)
    form = ExpenseForm(request.POST or None, request.FILES or None, group=group)
    if request.method == 'POST' and form.is_valid():
        expense = form.save_with_participants(group=group, user=request.user)
        messages.success(request, f'{expense.title} added and split automatically.')
        return redirect(group)
    return render(request, 'core/expense_form.html', {'form': form, 'group': group})


@login_required
def expense_update(request, pk):
    expense = get_object_or_404(Expense, pk=pk, group__memberships__user=request.user)
    if not (expense.created_by == request.user or is_group_admin(expense.group, request.user)):
        messages.error(request, 'Only creator or group admin can edit this expense.')
        return redirect(expense.group)
    form = ExpenseForm(request.POST or None, request.FILES or None, instance=expense, group=expense.group)
    if request.method == 'POST' and form.is_valid():
        form.save_with_participants(group=expense.group, user=expense.created_by)
        messages.success(request, 'Expense updated.')
        return redirect(expense.group)
    return render(request, 'core/expense_form.html', {'form': form, 'group': expense.group, 'expense': expense})


@login_required
def expense_delete(request, pk):
    expense = get_object_or_404(Expense, pk=pk, group__memberships__user=request.user)
    group = expense.group
    if request.method == 'POST':
        if expense.created_by == request.user or is_group_admin(group, request.user):
            expense.delete()
            messages.success(request, 'Expense deleted.')
        else:
            messages.error(request, 'Only creator or group admin can delete this expense.')
        return redirect(group)
    return render(request, 'core/confirm_delete.html', {'object': expense, 'cancel_url': group.get_absolute_url()})
