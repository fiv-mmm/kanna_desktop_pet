"""
免 API Key 实时天气获取模块（Open-Meteo）。
自动在后台线程执行，网络不可用时安全降级为 unknown，不影响桌宠运行。
支持按「省 / 市」两级选择定位：省市名称来自内置 provinces_cities.json，
选中后用中文城市名 + 省份校验调用 Open-Meteo geocoding 解析经纬度。
"""
import json
import re
import sys
import urllib.parse
import urllib.request
from dataclasses import dataclass
from pathlib import Path

if getattr(sys, "frozen", False):
    _RESOURCE_DIR = Path(getattr(sys, "_MEIPASS", Path(sys.executable).resolve().parent))
else:
    _RESOURCE_DIR = Path(__file__).resolve().parent
PROVINCES_PATH = _RESOURCE_DIR / "data" / "provinces_cities.json"


def load_regions() -> list:
    """加载内置省市数据，返回 [{name, children:[{code,name}]}]，失败返回空列表。"""
    try:
        return json.loads(PROVINCES_PATH.read_text(encoding="utf-8"))
    except Exception:
        return []


def _trim_suffix(name: str) -> str:
    return re.sub(r"(市|地区|自治州|盟|特别行政区)$", "", name).strip()


def _province_key(province: str) -> str:
    return re.sub(r"(省|市|自治区|壮族|回族|维吾尔|特别行政区|自治)$", "", province or "").strip()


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


def geocode_city(city_name: str, province: str = "", timeout: float = 6.0) -> tuple[float, float, str] | None:
    """根据城市名（可选省份）解析经纬度。

    直接用中文全名（如「杭州市」）常查不到，这里去掉行政后缀再查，
    并用省份对结果做校验，优先取 admin1 匹配的结果，避免同名城市串省。
    """
    q = _trim_suffix(city_name.strip())
    if not q:
        return None
    url = (
        "https://geocoding-api.open-meteo.com/v1/search?"
        + urllib.parse.urlencode({"name": q, "count": 10, "language": "zh", "format": "json"})
    )
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "KannaDesktopPet/1.0"})
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        results = data.get("results") or []
        if not results:
            return None

        chosen = results[0]
        pkey = _province_key(province)
        if pkey:
            for r in results:
                admin1 = str(r.get("admin1") or "")
                if pkey in admin1 or admin1 in pkey:
                    chosen = r
                    break
        return float(chosen["latitude"]), float(chosen["longitude"]), str(chosen.get("name", q))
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
