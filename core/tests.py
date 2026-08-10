from decimal import Decimal

from django.contrib.auth.models import User
from django.test import TestCase
from django.urls import reverse

from .forms import ExpenseForm
from .models import ExpenseGroup, ExpenseParticipant, Membership
from .views import group_balances, settlements_from_balances


class ExpenseSplitterTests(TestCase):
    def setUp(self):
        self.adesh = User.objects.create_user(username='adesh', password='Pass12345!', first_name='Adesh')
        self.rahul = User.objects.create_user(username='rahul', password='Pass12345!', first_name='Rahul')
        self.amit = User.objects.create_user(username='amit', password='Pass12345!', first_name='Amit')
        self.group = ExpenseGroup.objects.create(name='Goa Trip 2026', created_by=self.adesh)
        Membership.objects.create(group=self.group, user=self.adesh, role=Membership.Role.ADMIN)
        Membership.objects.create(group=self.group, user=self.rahul)
        Membership.objects.create(group=self.group, user=self.amit)

    def test_expense_splits_equally_and_calculates_settlement(self):
        form = ExpenseForm(
            data={
                'title': 'Dinner',
                'description': 'Beachside dinner',
                'amount': '2100.00',
                'date': '2026-02-15',
                'paid_by': self.rahul.pk,
                'participants': [self.adesh.pk, self.rahul.pk, self.amit.pk],
                'category': 'food',
                'notes': '',
            },
            group=self.group,
        )

        self.assertTrue(form.is_valid(), form.errors)
        expense = form.save_with_participants(group=self.group, user=self.adesh)

        shares = list(ExpenseParticipant.objects.filter(expense=expense).values_list('share', flat=True))
        self.assertEqual(shares, [Decimal('700.00'), Decimal('700.00'), Decimal('700.00')])
        balances = dict(group_balances(self.group))
        self.assertEqual(balances[self.rahul], Decimal('1400.00'))
        self.assertEqual(balances[self.adesh], Decimal('-700.00'))
        self.assertEqual(balances[self.amit], Decimal('-700.00'))
        settlements = settlements_from_balances(group_balances(self.group))
        self.assertEqual(len(settlements), 2)

    def test_dashboard_and_group_pages_require_login(self):
        self.assertEqual(self.client.get(reverse('dashboard')).status_code, 302)
        self.client.login(username='adesh', password='Pass12345!')
        self.assertEqual(self.client.get(reverse('dashboard')).status_code, 200)
        self.assertEqual(self.client.get(reverse('group_detail', args=[self.group.pk])).status_code, 200)

    def test_invite_code_join_adds_membership(self):
        priya = User.objects.create_user(username='priya', password='Pass12345!')
        self.client.login(username='priya', password='Pass12345!')
        response = self.client.post(reverse('join_group'), {'invite_code': self.group.invite_code})

        self.assertEqual(response.status_code, 302)
        self.assertTrue(Membership.objects.filter(group=self.group, user=priya).exists())
