import requests
from django.shortcuts import render, redirect, get_object_or_404
from django.contrib.auth.decorators import login_required
from django.contrib.auth.forms import UserCreationForm
from django.contrib.auth import login
from django.http import JsonResponse
from .models import CollectionItem, Game, Location, Room, StorageUnit
#from .models import CollectionItem, ItemImage, Game, Platform
from .forms import CollectionItemForm
from django.core.cache import cache
import datetime

#    CLIENT_ID = 'a37e2nsz0y0ala5q3u1ydl19bfetrk' 
#    CLIENT_SECRET = 'ct9jp4ju08maqdim03v4d59lworthr'

# --- РЕЄСТРАЦІЯ ---
def register(request):
    if request.user.is_authenticated:
        return redirect('inventory:collection_list')

    if request.method == 'POST':
        form = UserCreationForm(request.POST)
        if form.is_valid():
            user = form.save()
            login(request, user)
            return redirect('inventory:collection_list')
    else:
        form = UserCreationForm()
    
    return render(request, 'registration/register.html', {'form': form})

# --- ГОЛОВНА СТОРІНКА КОЛЕКЦІЇ ---
@login_required
def collection_list(request):
    items = CollectionItem.objects.filter(user=request.user).select_related('game', 'storage')
    return render(request, 'inventory/collection_list.html', {'items': items})


def get_igdb_token(client_id, client_secret):
    """Отримує та кешує токен доступу від Twitch для IGDB API."""
    token = cache.get('igdb_access_token')
    if token:
        return token

    auth_url = f"https://id.twitch.tv/oauth2/token?client_id={client_id}&client_secret={client_secret}&grant_type=client_credentials"
    try:
        response = requests.post(auth_url, timeout=5)
        if response.status_code == 200:
            data = response.json()
            token = data.get('access_token')
            # Кешуємо токен на час його життя мінус 5 хвилин (для надійності)
            expires_in = data.get('expires_in', 3600)
            cache.set('igdb_access_token', token, timeout=expires_in - 300)
            return token
        else:
            print(f"Помилка авторизації Twitch: {response.text}")
    except Exception as e:
        print(f"Помилка підключення до Twitch: {e}")
    
    return None


# --- AJAX ПОШУК ІГОР ЧЕРЕЗ API ---
@login_required
def search_games(request):
    query = request.GET.get('q', '')
    if not query:
        return JsonResponse([], safe=False)

    # 1. Локальна база (прибрали напис "З вашої бази")
    local_games = Game.objects.filter(title__icontains=query)[:5]
    results = [{"value": game.title, "text": game.title} for game in local_games]

    # 2. IGDB API
    CLIENT_ID = 'a37e2nsz0y0ala5q3u1ydl19bfetrk' # Не забудь повернути свої ключі!
    CLIENT_SECRET = 'ct9jp4ju08maqdim03v4d59lworthr'
    
    token = get_igdb_token(CLIENT_ID, CLIENT_SECRET)
    
    if token:
        url = "https://api.igdb.com/v4/games"
        headers = {
            'Client-ID': CLIENT_ID,
            'Authorization': f'Bearer {token}',
            'Accept': 'application/json'
        }
        
        # Збільшили ліміт до 100, бо ми будемо відсіювати багато сучасних ігор
        body = f'search "{query}"; fields name, release_dates.y, release_dates.platform.name; limit 100;'
        
        try:
            response = requests.post(url, headers=headers, data=body.encode('utf-8'), timeout=5)
            
            if response.status_code == 200:
                data = response.json()
                
                # --- НАЛАШТУВАННЯ ФІЛЬТРІВ РЕТРО-ІГОР ---
                
                # Чорний список сучасних платформ
                modern_platforms = [
                    'PlayStation 3', 'PlayStation 4', 'PlayStation 5', 
                    'Xbox 360', 'Xbox One', 'Xbox Series', 
                    'Nintendo Switch', 'Wii', 'Wii U',
                    'PlayStation Vita', 'Nintendo 3DS', 'New Nintendo 3DS', 
                    'iOS', 'Android', 'Java ME', 'macOS', 'Linux', 'Web browser'
                ]
                
                # Консолі, яким дозволено мати ігри після 2005 року
                # (Поки що залишив тут NDS та PSP, щоб ти міг прийняти рішення пізніше)
                allowed_late_consoles = [
                    'PlayStation 2', 'Xbox', 
                    'Nintendo DS', 'PlayStation Portable'
                ]

                for game in data:
                    game_name = game.get('name')
                    release_dates = game.get('release_dates', [])
                    
                    for rd in release_dates:
                        year = rd.get('y')
                        if not year:
                            continue
                            
                        platform_data = rd.get('platform', {})
                        platform_name = platform_data.get('name', 'Unknown') if isinstance(platform_data, dict) else 'Unknown'
                        
                        # ФІЛЬТР 1: Відкидаємо сучасні консолі та мобілки
                        if any(modern in platform_name for modern in modern_platforms):
                            continue
                            
                        # ФІЛЬТР 2: ПК-ігри (Windows/DOS) - обмежуємо 2000 роком
                        if 'PC' in platform_name or 'Windows' in platform_name:
                            if year > 2000:
                                continue
                        
                        # ФІЛЬТР 3: Загальне обмеження епохи (до 2005)
                        if year > 2005 and platform_name not in allowed_late_consoles:
                            continue
                        
                        display_text = f"{game_name} ({year}) [{platform_name}]"
                        
                        if not any(r['text'] == display_text for r in results):
                            results.append({
                                "value": display_text,
                                "text": display_text
                            })
            else:
                print(f"IGDB API повернув помилку {response.status_code}: {response.text}")
                
        except Exception as e:
            print(f"Помилка підключення до IGDB API: {e}")
            
    return JsonResponse(results, safe=False)

# --- ДОДАВАННЯ ГРИ В КОЛЕКЦІЮ ---
@login_required
def item_create(request):
    if request.method == 'POST':
        form = CollectionItemForm(request.POST, request.FILES)
        if form.is_valid():
            item = form.save(commit=False)
            item.user = request.user
            
            # Автоматичне створення гри та базової платформи, якщо їх ще немає
            title = form.cleaned_data['game_title']
            platform, _ = Platform.objects.get_or_create(name="Не вказано", defaults={'manufacturer': 'Unknown', 'release_year': 0})
            game, _ = Game.objects.get_or_create(title=title, defaults={'platform': platform, 'release_year': 0})
            
            item.game = game
            item.save()
            
            # Збереження додаткових фото
            for f in request.FILES.getlist('additional_photos'):
                ItemImage.objects.create(item=item, image=f)
                
            return redirect('inventory:collection_list')
    else:
        form = CollectionItemForm()
    
    return render(request, 'inventory/item_form.html', {'form': form, 'title': 'Додати гру'})

# --- РЕДАГУВАННЯ ГРИ ---
@login_required
def item_update(request, pk):
    item = get_object_or_404(CollectionItem, pk=pk, user=request.user)
    
    if request.method == 'POST':
        form = CollectionItemForm(request.POST, request.FILES, instance=item)
        if form.is_valid():
            # Видалення існуючого головного фото за запитом
            if request.POST.get('delete_main_photo') == 'on' and not request.FILES.get('photo'):
                if item.photo:
                    item.photo.delete(save=False)
                    item.photo = None
            
            # Оновлення або створення нової гри за зміненою назвою
            title = form.cleaned_data['game_title']
            platform, _ = Platform.objects.get_or_create(name="Не вказано", defaults={'manufacturer': 'Unknown', 'release_year': 0})
            game, _ = Game.objects.get_or_create(title=title, defaults={'platform': platform, 'release_year': 0})
            
            item.game = game
            item = form.save()
            
            # Видалення існуючих додаткових фото за запитом
            photos_to_delete = request.POST.getlist('delete_additional_photos')
            if photos_to_delete:
                ItemImage.objects.filter(id__in=photos_to_delete, item=item).delete()
                
            # Збереження нових додаткових фото
            for f in request.FILES.getlist('additional_photos'):
                ItemImage.objects.create(item=item, image=f)
                
            return redirect('inventory:collection_list')
    else:
        form = CollectionItemForm(instance=item)
    
    return render(request, 'inventory/item_form.html', {'form': form, 'title': 'Редагувати гру'})

# --- ВИДАЛЕННЯ ГРИ ---
@login_required
def item_delete(request, pk):
    item = get_object_or_404(CollectionItem, pk=pk, user=request.user)
    if request.method == 'POST':
        item.delete()
        return redirect('inventory:collection_list')
    return render(request, 'inventory/item_confirm_delete.html', {'item': item})

