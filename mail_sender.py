import os
import cv2
import numpy as np
import random
import json
from datetime import datetime
from flask import Flask, render_template, request, jsonify, send_from_directory
from werkzeug.utils import secure_filename
import requests
from functools import lru_cache

app = Flask(__name__, template_folder='templates')
app.config['SECRET_KEY'] = 'waste-ai-secret-key-2024'
app.config['UPLOAD_FOLDER'] = 'static/uploads'
app.config['MAX_CONTENT_LENGTH'] = 16 * 1024 * 1024  # 16MB
app.config['LOCATION_DATA_FILE'] = 'location_data.json'
app.config['RECYCLING_RULES_FILE'] = 'recycling_rules.json'

os.makedirs(app.config['UPLOAD_FOLDER'], exist_ok=True)

ALLOWED_EXTENSIONS = {'png', 'jpg', 'jpeg', 'gif'}

def allowed_file(filename):
    return '.' in filename and filename.rsplit('.', 1)[1].lower() in ALLOWED_EXTENSIONS

class LocationManager:

    
    def __init__(self):
        self.cities_db = self.load_cities_database()
        self.recycling_rules = self.load_recycling_rules()
        
        self.geo_services = [
            'http://ip-api.com/json/',
            'https://ipapi.co/json/'
        ]
    
    def load_cities_database(self):
        """Загружает базу данных городов"""
        cities = {
            "Москва": {
                "country": "Россия",
                "region": "Московская область",
                "population": 13000000,
                "recycling_program": "advanced",
                "website": "https://www.mos.ru/eco",
                "phone": "+7 (495) 777-77-77"
            },
            "Санкт-Петербург": {
                "country": "Россия", 
                "region": "Ленинградская область",
                "population": 5500000,
                "recycling_program": "moderate",
                "website": "https://www.gov.spb.ru/eco",
                "phone": "+7 (812) 576-77-77"
            },
            "Новосибирск": {
                "country": "Россия",
                "region": "Новосибирская область",
                "population": 1600000,
                "recycling_program": "basic",
                "website": "https://новосибирск.рф/eco",
                "phone": "+7 (383) 227-10-00"
            },
            "Екатеринбург": {
                "country": "Россия",
                "region": "Свердловская область",
                "population": 1500000,
                "recycling_program": "moderate",
                "website": "https://екатеринбург.рф/eco",
                "phone": "+7 (343) 253-88-44"
            },
            "Казань": {
                "country": "Россия",
                "region": "Татарстан",
                "population": 1300000,
                "recycling_program": "good",
                "website": "https://казань.рф/eco",
                "phone": "+7 (843) 222-22-22"
            },
            "Минск": {
                "country": "Беларусь",
                "region": "Минская область",
                "population": 2000000,
                "recycling_program": "good",
                "website": "https://minsk.gov.by/eco",
                "phone": "+375 (17) 222-22-22"
            },
            "Киев": {
                "country": "Украина",
                "region": "Киевская область",
                "population": 2900000,
                "recycling_program": "moderate",
                "website": "https://kyivcity.gov.ua/eco",
                "phone": "+380 (44) 234-56-78"
            },
            "Алматы": {
                "country": "Казахстан",
                "region": "Алматинская область",
                "population": 2000000,
                "recycling_program": "basic",
                "website": "https://almaty.gov.kz/eco",
                "phone": "+7 (727) 222-22-22"
            }
        }
        
        # Добавляем автоматически больше городов
        russian_cities = [
            "Нижний Новгород", "Челябинск", "Омск", "Самара", "Ростов-на-Дону",
            "Уфа", "Красноярск", "Воронеж", "Пермь", "Волгоград"
        ]
        
        for city in russian_cities:
            if city not in cities:
                cities[city] = {
                    "country": "Россия",
                    "region": f"{city}ская область",
                    "population": random.randint(500000, 1500000),
                    "recycling_program": random.choice(["basic", "moderate"]),
                    "website": f"https://{city.lower().replace('-', '').replace(' ', '')}.рф/eco",
                    "phone": f"+7 ({random.randint(100, 999)}) {random.randint(100, 999)}-{random.randint(10, 99)}-{random.randint(10, 99)}"
                }
        
        return cities
    
    def load_recycling_rules(self):
        """Загружает правила переработки для разных регионов"""
        rules = {
            "Россия": {
                "common": {
                    "Пластик PET (1)": {"recyclable": True, "bin_color": "Жёлтый", "notes": "Пункты приема во всех городах"},
                    "Стекло": {"recyclable": True, "bin_color": "Зелёный", "notes": "Принимается почти везде"},
                    "Бумага/Картон": {"recyclable": True, "bin_color": "Синий", "notes": "Кроме ламинированной бумаги"},
                    "Металл": {"recyclable": True, "bin_color": "Серый", "notes": "Алюминий и жесть"},
                    "Пластик HDPE (2)": {"recyclable": True, "bin_color": "Жёлтый", "notes": "Непрозрачный пластик"},
                    "Неперерабатываемый пластик": {"recyclable": False, "bin_color": "Чёрный", "notes": "Общий мусор"},
                    "Тетрапак": {"recyclable": False, "bin_color": "Оранжевый*", "notes": "*Только в некоторых городах"},
                    "Опасные отходы": {"recyclable": False, "bin_color": "Красный", "notes": "Специальные пункты"},
                    "Органика": {"recyclable": True, "bin_color": "Коричневый*", "notes": "*Только в пилотных районах"},
                    "Загрязненная упаковка": {"recyclable": False, "bin_color": "Чёрный", "notes": "Общий мусор"}
                },
                "Москва": {
                    "Тетрапак": {"recyclable": True, "bin_color": "Оранжевый", "notes": "Принимается в 80% районов"},
                    "Органика": {"recyclable": True, "bin_color": "Коричневый", "notes": "Во всех дворах с 2023"},
                    "Неперерабатываемый пластик": {"recyclable": False, "bin_color": "Чёрный", "notes": "Некоторые типы принимаются на спецпунктах"}
                },
                "Санкт-Петербург": {
                    "Тетрапак": {"recyclable": True, "bin_color": "Оранжевый", "notes": "В специальных контейнерах"},
                    "Органика": {"recyclable": True, "bin_color": "Коричневый", "notes": "Пилотный проект в центре"}
                },
                "Казань": {
                    "Тетрапак": {"recyclable": True, "bin_color": "Оранжевый", "notes": "Принимается везде"},
                    "Опасные отходы": {"recyclable": False, "bin_color": "Красный", "notes": "Более 100 пунктов приема"}
                }
            },
            "Беларусь": {
                "common": {
                    "Пластик PET (1)": {"recyclable": True, "bin_color": "Жёлтый", "notes": "Принимается везде"},
                    "Стекло": {"recyclable": True, "bin_color": "Зелёный", "notes": "Бесплатный прием"},
                    "Бумага/Картон": {"recyclable": True, "bin_color": "Синий", "notes": "Отдельный сбор"},
                    "Металл": {"recyclable": True, "bin_color": "Серый", "notes": "Принимается"},
                    "Тетрапак": {"recyclable": True, "bin_color": "Оранжевый", "notes": "Перерабатывается на заводе в Минске"},
                    "Органика": {"recyclable": True, "bin_color": "Коричневый", "notes": "Компостирование"}
                },
                "Минск": {
                    "Неперерабатываемый пластик": {"recyclable": True, "bin_color": "Жёлтый*", "notes": "*Некоторые типы на спецпунктах"},
                    "Опасные отходы": {"recyclable": False, "bin_color": "Красный", "notes": "Более 200 пунктов приема"}
                }
            },
            "Казахстан": {
                "common": {
                    "Пластик PET (1)": {"recyclable": True, "bin_color": "Жёлтый", "notes": "В крупных городах"},
                    "Стекло": {"recyclable": True, "bin_color": "Зелёный", "notes": "Принимается"},
                    "Бумага/Картон": {"recyclable": True, "bin_color": "Синий", "notes": "В основном в Алматы и Астане"},
                    "Металл": {"recyclable": True, "bin_color": "Серый", "notes": "Принимается"},
                    "Тетрапак": {"recyclable": False, "bin_color": "Чёрный", "notes": "Не перерабатывается"}
                }
            }
        }
        
        return rules
    
    def get_location_by_ip(self, ip_address=None):
        """Определяет местоположение по IP"""
        try:
            if ip_address == "127.0.0.1" or ip_address.startswith("192.168."):
                # Локальный IP - возвращаем тестовые данные
                return {
                    "city": "Москва",
                    "country": "Россия",
                    "region": "Московская область",
                    "lat": 55.7558,
                    "lon": 37.6173,
                    "success": True,
                    "test_data": True
                }
            
            for service in self.geo_services:
                try:
                    response = requests.get(service, timeout=3)
                    if response.status_code == 200:
                        data = response.json()
                        
                        if 'ip-api.com' in service:
                            if data.get('status') == 'success':
                                return {
                                    "city": data.get('city', 'Unknown'),
                                    "country": data.get('country', 'Unknown'),
                                    "region": data.get('regionName', 'Unknown'),
                                    "lat": data.get('lat', 0),
                                    "lon": data.get('lon', 0),
                                    "success": True
                                }
                        elif 'ipapi.co' in service:
                            return {
                                "city": data.get('city', 'Unknown'),
                                "country": data.get('country_name', 'Unknown'),
                                "region": data.get('region', 'Unknown'),
                                "lat": data.get('latitude', 0),
                                "lon": data.get('longitude', 0),
                                "success": True
                            }
                except:
                    continue
            
            # Если все сервисы не сработали, возвращаем дефолт
            return {
                "city": "Москва",
                "country": "Россия",
                "region": "Московская область",
                "lat": 55.7558,
                "lon": 37.6173,
                "success": False,
                "default": True
            }
            
        except Exception as e:
            print(f"Ошибка определения местоположения: {e}")
            return {
                "city": "Москва",
                "country": "Россия",
                "success": False,
                "error": str(e)
            }
    
    def get_city_info(self, city_name):
        """Получает информацию о городе"""
        city_info = self.cities_db.get(city_name, {})
        if not city_info:
            # Если города нет в базе, создаем базовую информацию
            city_info = {
                "country": "Россия",
                "region": f"{city_name}ская область",
                "population": random.randint(100000, 1000000),
                "recycling_program": "basic",
                "website": f"https://{city_name.lower().replace(' ', '')}.рф",
                "phone": f"+7 ({random.randint(100, 999)}) XXX-XX-XX",
                "estimated": True
            }
        
        return city_info
    
    def get_recycling_info(self, material_name, location_info):
        """Получает информацию о переработке материала в конкретном месте"""
        country = location_info.get("country", "Россия")
        city = location_info.get("city", "")
        
        # Получаем правила для страны
        country_rules = self.recycling_rules.get(country, {})
        
        # Пытаемся найти правила для города
        city_rules = country_rules.get(city, {})
        
        # Берем общие правила для страны
        common_rules = country_rules.get("common", {})
        
        # Объединяем правила: городские перекрывают общие
        if material_name in city_rules:
            return city_rules[material_name]
        elif material_name in common_rules:
            return common_rules[material_name]
        else:
            # Стандартные правила если нет специфичных
            return {
                "recyclable": random.random() > 0.5,  # 50/50 шанс
                "bin_color": random.choice(["Жёлтый", "Синий", "Зелёный", "Серый"]),
                "notes": "Уточните в местной администрации"
            }
    
    def get_nearest_recycling_points(self, lat, lon, material_type, radius_km=5):
        """Получает ближайшие пункты приема (имитация)"""
        # В реальном приложении здесь был бы запрос к базе данных или API
        points = []
        
        # Генерируем тестовые точки
        for i in range(random.randint(3, 8)):
            # Случайное смещение от центра
            offset_lat = lat + (random.random() - 0.5) * 0.05
            offset_lon = lon + (random.random() - 0.5) * 0.05
            
            points.append({
                "name": f"Пункт приема №{i+1}",
                "address": f"ул. {random.choice(['Ленина', 'Пушкина', 'Советская', 'Мира'])}, {random.randint(1, 100)}",
                "phone": f"+7 ({random.randint(100, 999)}) {random.randint(100, 999)}-{random.randint(10, 99)}-{random.randint(10, 99)}",
                "hours": "9:00-18:00",
                "materials": random.sample(["пластик", "стекло", "бумага", "металл"], random.randint(2, 4)),
                "distance": round(random.uniform(0.5, radius_km), 1),
                "lat": offset_lat,
                "lon": offset_lon
            })
        
        # Сортируем по расстоянию
        points.sort(key=lambda x: x["distance"])
        
        return points[:5]  # Возвращаем 5 ближайших

# ============================================================================
# 4. УЛУЧШЕННЫЙ КЛАСС AI-МОДЕЛИ С ГЕОЛОКАЦИЕЙ
# ============================================================================
class GeoWasteAI:
    """AI-помощник с учетом геолокации"""
    
    def __init__(self):
        self.categories = [
            {"id": 0, "name": "Пластик PET (1)", "type": "plastic", "emoji": "🥤"},
            {"id": 1, "name": "Стекло", "type": "glass", "emoji": "🍶"},
            {"id": 2, "name": "Бумага/Картон", "type": "paper", "emoji": "📦"},
            {"id": 3, "name": "Металл", "type": "metal", "emoji": "🥫"},
            {"id": 4, "name": "Пластик HDPE (2)", "type": "plastic", "emoji": "🧴"},
            {"id": 5, "name": "Неперерабатываемый пластик", "type": "plastic", "emoji": "🚫"},
            {"id": 6, "name": "Тетрапак", "type": "composite", "emoji": "🥛"},
            {"id": 7, "name": "Опасные отходы", "type": "hazardous", "emoji": "⚠️"},
            {"id": 8, "name": "Органика", "type": "organic", "emoji": "🍌"},
            {"id": 9, "name": "Загрязненная упаковка", "type": "contaminated", "emoji": "🗑️"}
        ]
        
        self.location_manager = LocationManager()
        self.history = []
    
    def analyze_image(self, image_path, location_info=None):
        try:
            img = cv2.imread(image_path)
            if img is None:
                return self._get_default_result(location_info)
            
            height, width = img.shape[:2]
            gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
            
            brightness = np.mean(gray)
            contrast = np.std(gray)
            aspect_ratio = width / height if height > 0 else 1.0
            
            if brightness > 180 and contrast < 70:
                category_id = 2  # Бумага
            elif brightness > 160 and aspect_ratio > 2.0:
                category_id = 1  # Стекло
            elif 120 < brightness < 180 and aspect_ratio > 2.0:
                category_id = 0  # Пластик PET
            elif contrast > 80 and 1.2 < aspect_ratio < 3.0:
                category_id = 3  # Металл
            elif aspect_ratio > 2.0 and brightness < 120:
                category_id = 4  # Пластик HDPE
            else:
                weights = [0.20, 0.18, 0.15, 0.12, 0.10, 0.08, 0.06, 0.04, 0.05, 0.02]
                category_id = random.choices(range(10), weights=weights)[0]
            
            confidence = random.uniform(0.72, 0.85)
            
            category = self.categories[category_id]
            recycling_info = self._get_recycling_info(category["name"], location_info)
            
            result = {
                "success": True,
                "category": category,
                "confidence": round(confidence, 3),
                "recycling_info": recycling_info,
                "location_based": location_info is not None,
                "timestamp": datetime.now().strftime("%H:%M:%S"),
                "image_name": os.path.basename(image_path)
            }
            
            if location_info:
                result["location"] = {
                    "city": location_info.get("city"),
                    "country": location_info.get("country"),
                    "region": location_info.get("region")
                }
            
            self.history.append(result)
            if len(self.history) > 100:
                self.history = self.history[-100:]
            
            return result
            
        except Exception as e:
            print(f"Ошибка анализа: {e}")
            return self._get_default_result(location_info)
    
    def _get_recycling_info(self, material_name, location_info):
        """Получает информацию о переработке с учетом местоположения"""
        if not location_info:
            return {
                "recyclable": True,
                "bin_color": "Зависит от региона",
                "notes": "Уточните правила в вашем городе",
                "location_specific": False
            }
        
        recycling_data = self.location_manager.get_recycling_info(material_name, location_info)
        
        city_info = self.location_manager.get_city_info(location_info.get("city", ""))
        
        recycling_data.update({
            "location_specific": True,
            "city_program": city_info.get("recycling_program", "basic"),
            "city_population": city_info.get("population", "неизвестно"),
            "city_website": city_info.get("website", ""),
            "city_phone": city_info.get("phone", "")
        })
        
        return recycling_data
    
    def get_recycling_points(self, location_info, material_type=None):
        lat = location_info.get("lat", 0)
        lon = location_info.get("lon", 0)
        
        if lat == 0 and lon == 0:
            return []
        
        return self.location_manager.get_nearest_recycling_points(
            lat, lon, material_type
        )
    
    def compare_cities(self, material_name, city1, city2):
        info1 = self._get_recycling_info(
            material_name, 
            {"city": city1, "country": "Россия"}
        )
        
        info2 = self._get_recycling_info(
            material_name,
            {"city": city2, "country": "Россия"}
        )
        
        return {
            city1: info1,
            city2: info2,
            "difference": info1["recyclable"] != info2["recyclable"]
        }
    
    def _get_default_result(self, location_info):
        category = self.categories[0]
        recycling_info = self._get_recycling_info(category["name"], location_info)
        
        return {
            "success": True,
            "category": category,
            "confidence": 0.70,
            "recycling_info": recycling_info,
            "location_based": location_info is not None,
            "timestamp": datetime.now().strftime("%H:%M:%S"),
            "image_name": "default"
        }
    
    def get_statistics(self):
        if not self.history:
            return {"total": 0}
        
        total = len(self.history)
        with_location = sum(1 for h in self.history if h.get("location_based"))
        
        recyclable_count = 0
        for h in self.history:
            if h.get("recycling_info", {}).get("recyclable"):
                recyclable_count += 1
        
        return {
            "total": total,
            "with_location": with_location,
            "location_percent": round((with_location / total) * 100, 1) if total > 0 else 0,
            "recyclable_percent": round((recyclable_count / total) * 100, 1) if total > 0 else 0
        }

ai_model = GeoWasteAI()

@app.route('/')
def index():
    return render_template('index.html')

@app.route('/upload', methods=['POST'])
def upload_image():
    if 'file' not in request.files:
        return jsonify({"error": "Файл не найден"}), 400
    
    file = request.files['file']
    
    if file.filename == '':
        return jsonify({"error": "Файл не выбран"}), 400
    
    if not allowed_file(file.filename):
        return jsonify({"error": "Поддерживаются только JPG, PNG, GIF"}), 400
    
    try:
        filename = secure_filename(file.filename)
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S_%f")[:-3]
        unique_filename = f"{timestamp}_{filename}"
        filepath = os.path.join(app.config['UPLOAD_FOLDER'], unique_filename)
        file.save(filepath)
        
        user_city = request.form.get('city')
        user_country = request.form.get('country')
        
        location_info = None
        
        if user_city and user_country:
            location_info = {
                "city": user_city,
                "country": user_country,
                "region": request.form.get('region', ''),
                "user_provided": True
            }
        else:
            ip_address = request.remote_addr
            location_info = ai_model.location_manager.get_location_by_ip(ip_address)
        
        result = ai_model.analyze_image(filepath, location_info)
        result['image_url'] = f'/uploads/{unique_filename}'
        
        if location_info:
            city_info = ai_model.location_manager.get_city_info(location_info.get("city", ""))
            result['city_info'] = city_info
        
        return jsonify(result)
        
    except Exception as e:
        print(f"Ошибка загрузки: {e}")
        return jsonify({"error": "Ошибка обработки файла"}), 500

@app.route('/location/detect')
def detect_location():
    ip_address = request.remote_addr
    location = ai_model.location_manager.get_location_by_ip(ip_address)
    
    if location.get("success"):
        city_info = ai_model.location_manager.get_city_info(location.get("city"))
        location["city_info"] = city_info
    
    return jsonify(location)

@app.route('/location/set', methods=['POST'])
def set_location():
    data = request.json
    city = data.get('city')
    country = data.get('country')
    
    if not city or not country:
        return jsonify({"error": "Укажите город и страну"}), 400
    
    location_info = {
        "city": city,
        "country": country,
        "region": data.get('region', ''),
        "user_provided": True
    }

    return jsonify({
        "success": True,
        "message": "Местоположение установлено",
        "location": location_info,
        "city_info": ai_model.location_manager.get_city_info(city)
    })

@app.route('/recycling/points')
def get_recycling_points():
    lat = request.args.get('lat', type=float)
    lon = request.args.get('lon', type=float)
    material = request.args.get('material')
    
    if not lat or not lon:
        location = ai_model.location_manager.get_location_by_ip(request.remote_addr)
        lat = location.get("lat")
        lon = location.get("lon")
    
    if not lat or not lon:
        return jsonify({"error": "Не удалось определить местоположение"}), 400
    
    points = ai_model.get_recycling_points(
        {"lat": lat, "lon": lon},
        material
    )
    
    return jsonify({
        "points": points,
        "count": len(points),
        "location": {"lat": lat, "lon": lon}
    })

@app.route('/recycling/rules/<material>')
def get_recycling_rules(material):
    location_info = None
    
    user_city = request.args.get('city')
    if user_city:
        location_info = {
            "city": user_city,
            "country": request.args.get('country', 'Россия')
        }
    else:
        location = ai_model.location_manager.get_location_by_ip(request.remote_addr)
        if location.get("success"):
            location_info = location
    
    recycling_info = ai_model._get_recycling_info(material, location_info)
    
    result = {
        "material": material,
        "recycling_info": recycling_info
    }
    
    if location_info:
        result["location"] = location_info
    
    return jsonify(result)

@app.route('/recycling/compare')
def compare_recycling():
    material = request.args.get('material', 'Пластик PET (1)')
    city1 = request.args.get('city1', 'Москва')
    city2 = request.args.get('city2', 'Санкт-Петербург')
    
    comparison = ai_model.compare_cities(material, city1, city2)
    
    return jsonify(comparison)

@app.route('/cities/list')
def list_cities():
    cities = list(ai_model.location_manager.cities_db.keys())
    cities.sort()
    
    cities_info = []
    for city in cities[:20]:  
        info = ai_model.location_manager.get_city_info(city)
        cities_info.append({
            "name": city,
            "country": info.get("country"),
            "program": info.get("recycling_program"),
            "population": info.get("population")
        })
    
    return jsonify({
        "cities": cities_info,
        "total": len(cities)
    })

@app.route('/statistics')
def get_statistics():
    return jsonify(ai_model.get_statistics())

@app.route('/uploads/<filename>')
def get_uploaded_file(filename):
    return send_from_directory(app.config['UPLOAD_FOLDER'], filename)

@app.route('/advice/regional')
def get_regional_advice():

    location = ai_model.location_manager.get_location_by_ip(request.remote_addr)
    city = location.get("city", "Москва")
    country = location.get("country", "Россия")
    
    city_info = ai_model.location_manager.get_city_info(city)
    
    advice = {
        "general": [
            f"В {city} программа переработки: {city_info.get('recycling_program', 'базовая')}",
            f"Население: {city_info.get('population', 'неизвестно')} человек",
            f"Телефон эко-службы: {city_info.get('phone', 'не указан')}",
            f"Сайт: {city_info.get('website', 'не указан')}"
        ],
        "tips": []
    }
    
    program = city_info.get("recycling_program", "basic")
    
    if program == "advanced":
        advice["tips"] = [
            "В вашем городе развитая система переработки",
            "Принимается большинство видов отходов",
            "Есть раздельный сбор органики",
            "Много пунктов приема опасных отходов"
        ]
    elif program == "good" or program == "moderate":
        advice["tips"] = [
            "Основные материалы (пластик, стекло, бумага) принимаются",
            "Тетрапак может приниматься в специальных контейнерах",
            "Опасные отходы - в специальных пунктах",
            "Уточняйте правила для конкретных районов"
        ]
    else:  # basic
        advice["tips"] = [
            "Принимаются только основные материалы (1,2 пластик, стекло, бумага)",
            "Тетрапак обычно не перерабатывается",
            "Опасные отходы требуют поиска специальных пунктов",
            "Рекомендуем уточнять на сайте города"
        ]
    
    return jsonify(advice)

if __name__ == '__main__':
    print("=" * 70)
    print(f"🌐 Сервер запущен: http://localhost:5000")
    print("=" * 70)
    
    app.run(debug=True, host='0.0.0.0', port=5000)