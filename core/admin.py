from django.contrib import admin

from .models import Expense, ExpenseGroup, ExpenseParticipant, Membership, Profile


class MembershipInline(admin.TabularInline):
    model = Membership
    extra = 0


class ExpenseParticipantInline(admin.TabularInline):
    model = ExpenseParticipant
    extra = 0


@admin.register(Profile)
class ProfileAdmin(admin.ModelAdmin):
    list_display = ('user', 'phone', 'upi_id')


@admin.register(ExpenseGroup)
class ExpenseGroupAdmin(admin.ModelAdmin):
    list_display = ('name', 'created_by', 'invite_code', 'created_at')
    search_fields = ('name', 'invite_code', 'created_by__username')
    inlines = [MembershipInline]


@admin.register(Expense)
class ExpenseAdmin(admin.ModelAdmin):
    list_display = ('title', 'group', 'amount', 'paid_by', 'category', 'date')
    list_filter = ('category', 'date')
    search_fields = ('title', 'group__name', 'paid_by__username')
    inlines = [ExpenseParticipantInline]
