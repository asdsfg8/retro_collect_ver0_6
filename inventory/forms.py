from django import forms
from .models import CollectionItem

class CollectionItemForm(forms.ModelForm):
    # Залишаємо це поле для нашого крутого пошуку через Tom Select та IGDB
    game_title = forms.CharField(max_length=255, required=True, label="Назва гри (з бази IGDB)")

    class Meta:
        model = CollectionItem
        # Включаємо сюди всі наші нові ретро-поля та систему зберігання
        fields = [
            'game_title', 
            'acquired_date', 
            'purchase_price',
            'completeness', 
            'region', 
            'is_reproduction',
            'condition', 
            'storage', 
            'photo', 
            'notes'
        ]
        # Додаємо зручний віджет календаря для дати
        widgets = {
            'acquired_date': forms.DateInput(attrs={'type': 'date'}),
            'notes': forms.Textarea(attrs={'rows': 3}),
        }