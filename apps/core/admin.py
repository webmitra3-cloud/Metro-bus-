from django.contrib import admin

from .models import Banner, ContactMessage, FAQ, Offer, Testimonial


@admin.register(Banner)
class BannerAdmin(admin.ModelAdmin):
    list_display = ("title", "order", "is_active", "updated_at")
    list_filter = ("is_active",)
    search_fields = ("title", "subtitle")
    ordering = ("order", "title")


@admin.register(Offer)
class OfferAdmin(admin.ModelAdmin):
    list_display = ("title", "code", "discount_percentage", "valid_from", "valid_until", "is_active")
    list_filter = ("is_active",)
    search_fields = ("title", "code")


@admin.register(ContactMessage)
class ContactMessageAdmin(admin.ModelAdmin):
    list_display = ("name", "email", "subject", "status", "created_at")
    list_filter = ("status", "created_at")
    search_fields = ("name", "email", "subject")


@admin.register(FAQ)
class FAQAdmin(admin.ModelAdmin):
    list_display = ("question", "order", "is_active", "updated_at")
    list_filter = ("is_active",)
    search_fields = ("question",)
    ordering = ("order",)


@admin.register(Testimonial)
class TestimonialAdmin(admin.ModelAdmin):
    list_display = ("full_name", "location", "rating", "is_featured", "is_active")
    list_filter = ("is_featured", "is_active", "rating")
    search_fields = ("full_name", "location", "review")
