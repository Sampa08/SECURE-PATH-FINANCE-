from django import forms
from .models import Expense


class ExpenseForm(forms.ModelForm):
    class Meta:
        model = Expense
        fields = ["description", "category", "amount", "date", "notes"]
        widgets = {
            "description": forms.TextInput(attrs={"class": "form-control", "placeholder": "e.g. Office rent — January"}),
            "category":    forms.Select(attrs={"class": "form-select"}),
            "amount":      forms.NumberInput(attrs={"class": "form-control", "step": "0.01", "placeholder": "0.00"}),
            "date":        forms.DateInput(attrs={"class": "form-control", "type": "date"}),
            "notes":       forms.Textarea(attrs={"class": "form-control", "rows": 2, "placeholder": "Optional details..."}),
        }
