"""
免 API Key 实时天气获取模块（Open-Meteo）。
自动在后台线程执行，网络不可用时安全降级为 unknown，不影响桌宠运行。
"""
import json
import urllib.parse
import urllib.request
from dataclasses import dataclass


@dataclass
class WeatherInfo:
    kind: str = "unknown"  # clear | cloudy | rain | snow | unknown
    temp_c: float | None = None
    code: int = -1
    city: str = ""


def _classify_wmo_code(code: int) -> str:
    if code in (0, 1):
        return "clear"
    if code in (2, 3, 45, 48):
        return "cloudy"
    if code in (51, 53, 55, 56, 57, 61, 63, 65, 66, 67, 80, 81, 82, 95, 96, 99):
        return "rain"
    if code in (71, 73, 75, 77, 85, 86):
        return "snow"
    return "cloudy"


def geocode_city(city_name: str, timeout: float = 6.0) -> tuple[float, float, str] | None:
    """根据城市名解析经纬度。"""
    q = city_name.strip()
    if not q:
        return None
    url = (
        "https://geocoding-api.open-meteo.com/v1/search?"
        + urllib.parse.urlencode({"name": q, "count": 1, "language": "zh", "format": "json"})
    )
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "KannaDesktopPet/1.0"})
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        results = data.get("results") or []
        if not results:
            return None
        r = results[0]
        return float(r["latitude"]), float(r["longitude"]), str(r.get("name", q))
    except Exception:
        return None


def fetch_weather(lat: float, lon: float, city: str = "", timeout: float = 6.0) -> WeatherInfo:
    url = (
        "https://api.open-meteo.com/v1/forecast?"
        + urllib.parse.urlencode(
            {
                "latitude": round(float(lat), 4),
                "longitude": round(float(lon), 4),
                "current": "temperature_2m,weather_code",
                "timezone": "auto",
            }
        )
    )
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "KannaDesktopPet/1.0"})
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        cur = data.get("current") or {}
        code = int(cur.get("weather_code", -1))
        temp = cur.get("temperature_2m")
        return WeatherInfo(
            kind=_classify_wmo_code(code),
            temp_c=float(temp) if temp is not None else None,
            code=code,
            city=city,
        )
    except Exception:
        return WeatherInfo(kind="unknown", temp_c=None, code=-1, city=city)
