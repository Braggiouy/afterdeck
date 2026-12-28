"""Weather from Open-Meteo (free, no API key)."""
import math

from . import fetch
from .errors import NotFound
from .cache import Cache

GEOCODE_URL = 'https://geocoding-api.open-meteo.com/v1/search'
REVERSE_URL = 'https://nominatim.openstreetmap.org/reverse'
IP_URL = 'https://ipwho.is/'
FORECAST_URL = 'https://api.open-meteo.com/v1/forecast'
AIR_URL = 'https://air-quality-api.open-meteo.com/v1/air-quality'
CACHE_SECONDS = 600
MAX_CACHED = 64  # places and forecasts kept; anything typed into a city field adds one

# WMO weather interpretation codes used by Open-Meteo.
WMO = {
    0: 'Clear sky', 1: 'Mostly clear', 2: 'Partly cloudy', 3: 'Overcast',
    45: 'Fog', 48: 'Rime fog',
    51: 'Light drizzle', 53: 'Drizzle', 55: 'Heavy drizzle', 56: 'Freezing drizzle', 57: 'Freezing drizzle',
    61: 'Light rain', 63: 'Rain', 65: 'Heavy rain', 66: 'Freezing rain', 67: 'Freezing rain',
    71: 'Light snow', 73: 'Snow', 75: 'Heavy snow', 77: 'Snow grains',
    80: 'Showers', 81: 'Showers', 82: 'Heavy showers', 85: 'Snow showers', 86: 'Snow showers',
    95: 'Thunderstorm', 96: 'Thunderstorm, hail', 99: 'Thunderstorm, hail',
}

# US AQI bands: the highest index each name covers.
AIR_BANDS = [(50, 'Good'), (100, 'Moderate'), (150, 'Unhealthy for some'), (200, 'Unhealthy'),
             (300, 'Very unhealthy'), (float('inf'), 'Hazardous')]

_places = Cache(float('inf'), MAX_CACHED)  # a place's name and coordinates don't change
_cache = Cache(CACHE_SECONDS, MAX_CACHED)


def _coords(lat, lon):
    """Rounded coordinates, about 1 km: enough, and kinder to privacy. Rejects NaN, infinity and the impossible."""
    lat, lon = float(lat), float(lon)
    if not (math.isfinite(lat) and math.isfinite(lon) and -90 <= lat <= 90 and -180 <= lon <= 180):
        raise ValueError('Invalid coordinates')
    return round(lat, 2), round(lon, 2)


def _get(url, params):
    return fetch.get_json(url, params)


def geocode(city):
    def load():
        results = _get(GEOCODE_URL, {'name': city.strip(), 'count': 1}).get('results')
        if not results:
            raise NotFound('City not found: {city}', city=city)
        r = results[0]
        return {'name': r['name'], 'lat': r['latitude'], 'lon': r['longitude']}

    return _places.get(city.strip().lower(), load)


def locate(lat=None, lon=None):
    """Place name and time zone for coordinates, or for the Mac's public IP when there are none."""
    if lat in (None, '') or lon in (None, ''):
        ip = _get(IP_URL, {'fields': 'success,city,latitude,longitude,timezone'})
        if not ip.get('success'):
            raise NotFound('Could not find your location')
        return {'name': ip['city'], 'lat': ip['latitude'], 'lon': ip['longitude'],
                'timezone': ip['timezone']['id'], 'source': 'ip'}
    lat, lon = key = _coords(lat, lon)

    def load():
        addr = _get(REVERSE_URL, {'lat': lat, 'lon': lon, 'format': 'json', 'zoom': 10}).get('address', {})
        name = addr.get('city') or addr.get('town') or addr.get('village') or addr.get('county') or addr.get('state') or ''
        tz = _get(FORECAST_URL, {'latitude': lat, 'longitude': lon, 'timezone': 'auto', 'forecast_days': 1})['timezone']
        return {'name': name, 'lat': lat, 'lon': lon, 'timezone': tz, 'source': 'device'}

    return _places.get(key, load)


def get_weather(city, units='c', lat=None, lon=None, air=False):
    here = lat not in (None, '') and lon not in (None, '')
    key = (_coords(lat, lon) if here else city.strip().lower(), units, air)
    return _cache.get(key, lambda: _forecast(locate(lat, lon) if here else geocode(city), units, air))


def _air(place):
    """The US air quality index and its band's name, or None when the air quality service can't say."""
    try:
        index = _get(AIR_URL, {'latitude': place['lat'], 'longitude': place['lon'], 'current': 'us_aqi'})['current']['us_aqi']
    except (OSError, ValueError, KeyError):
        return None  # the forecast still shows
    if index is None:
        return None
    return {'index': round(index), 'text': next(name for top, name in AIR_BANDS if index <= top)}


def _forecast(place, units, air=False):
    params = {
        'latitude': place['lat'],
        'longitude': place['lon'],
        'current': 'temperature_2m,apparent_temperature,weather_code,wind_speed_10m,is_day,uv_index',
        'daily': 'weather_code,temperature_2m_max,temperature_2m_min',
        'timezone': 'auto',
        'forecast_days': 4,
    }
    if units == 'f':
        params.update(temperature_unit='fahrenheit', wind_speed_unit='mph')
    raw = _get(FORECAST_URL, params)
    cur, daily = raw['current'], raw['daily']
    data = {
        'place': place['name'],
        'timezone': raw.get('timezone'),
        'units': units,
        'current': {
            'temp': cur['temperature_2m'],
            'feels': cur['apparent_temperature'],
            'wind': cur['wind_speed_10m'],
            'code': cur['weather_code'],
            'text': WMO.get(cur['weather_code'], ''),
            'day': bool(cur.get('is_day', 1)),
            'uv': cur.get('uv_index'),
        },
        'daily': [
            {'date': d, 'max': hi, 'min': lo, 'code': c, 'text': WMO.get(c, '')}
            for d, hi, lo, c in zip(daily['time'], daily['temperature_2m_max'],
                                    daily['temperature_2m_min'], daily['weather_code'])
        ],
    }
    if air:
        data['air'] = _air(place)
    return data
