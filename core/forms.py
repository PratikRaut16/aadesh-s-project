from decimal import Decimal, ROUND_HALF_UP

from django import forms
from django.contrib.auth.forms import UserCreationForm
from django.contrib.auth.models import User

from .models import Expense, ExpenseGroup, ExpenseParticipant, Profile


class RegisterForm(UserCreationForm):
    first_name = forms.CharField(max_length=80)
    last_name = forms.CharField(max_length=80, required=False)
    email = forms.EmailField()

    class Meta:
        model = User
        fields = ('username', 'first_name', 'last_name', 'email', 'password1', 'password2')


class UserProfileForm(forms.ModelForm):
    first_name = forms.CharField(max_length=80)
    last_name = forms.CharField(max_length=80, required=False)
    email = forms.EmailField()

    class Meta:
        model = User
        fields = ('first_name', 'last_name', 'email')


class ProfileForm(forms.ModelForm):
    class Meta:
        model = Profile
        fields = ('avatar', 'phone', 'upi_id')


class GroupForm(forms.ModelForm):
    class Meta:
        model = ExpenseGroup
        fields = ('name', 'description')
        widgets = {'description': forms.Textarea(attrs={'rows': 3})}


class JoinGroupForm(forms.Form):
    invite_code = forms.CharField(max_length=12)


class AddMemberForm(forms.Form):
    member = forms.ModelChoiceField(queryset=User.objects.none())

    def __init__(self, *args, group=None, **kwargs):
        super().__init__(*args, **kwargs)
        member_ids = group.memberships.values_list('user_id', flat=True) if group else []
        self.fields['member'].queryset = User.objects.exclude(id__in=member_ids).order_by('first_name', 'username')


class ExpenseForm(forms.ModelForm):
    participants = forms.ModelMultipleChoiceField(queryset=User.objects.none(), widget=forms.CheckboxSelectMultiple)

    class Meta:
        model = Expense
        fields = ('title', 'description', 'amount', 'date', 'paid_by', 'participants', 'category', 'notes', 'receipt')
        widgets = {
            'date': forms.DateInput(attrs={'type': 'date'}),
            'notes': forms.Textarea(attrs={'rows': 3}),
        }

    def __init__(self, *args, group=None, **kwargs):
        super().__init__(*args, **kwargs)
        members = User.objects.filter(memberships__group=group).order_by('first_name', 'username') if group else User.objects.none()
        self.fields['paid_by'].queryset = members
        self.fields['participants'].queryset = members
        if self.instance.pk:
            self.fields['participants'].initial = self.instance.participants.values_list('user_id', flat=True)

    def clean(self):
        cleaned = super().clean()
        paid_by = cleaned.get('paid_by')
        participants = cleaned.get('participants')
        if paid_by and participants and paid_by not in participants:
            cleaned['participants'] = list(participants) + [paid_by]
        return cleaned

    def save_with_participants(self, *, group, user):
        expense = self.save(commit=False)
        expense.group = group
        expense.created_by = user
        expense.save()

        participants = list(self.cleaned_data['participants'])
        if expense.paid_by not in participants:
            participants.append(expense.paid_by)

        share = (expense.amount / Decimal(len(participants))).quantize(Decimal('0.01'), rounding=ROUND_HALF_UP)
        ExpenseParticipant.objects.filter(expense=expense).delete()
        for participant in participants:
            ExpenseParticipant.objects.create(expense=expense, user=participant, share=share)
        return expense
