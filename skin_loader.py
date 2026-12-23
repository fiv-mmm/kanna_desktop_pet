"""
热加载皮肤包管理器：
同时扫描程序内置 assets/ 与用户外部 skins/（位于 exe/pet.py 同级目录）。
往 skins/<任意英文或中文文件夹名>/ 放入透明 PNG 即可在右键/托盘点击「刷新皮肤包」直接识别，
支持可选的 outfit.json 自定义显示名称、待机/睡眠/专注姿态与专属台词。
"""
import json
from dataclasses import dataclass, field
from pathlib import Path
from PyQt6.QtGui import QPixmap

DEFAULT_LABELS = {
    "waitress": "咖啡馆侍应生服",
    "reaper": "死神服",
    "coat": "私服＋驼色大衣",
    "pink_dress": "粉色私服",
    "roomwear": "粉白条纹家居服",
    "white_shirt": "宽松白衬衫",
    "yukata": "夏日蝴蝶浴衣",
    "raincoat": "雨天透明伞雨衣",
    "xmas": "冬日圣诞星光斗篷",
    "swimwear": "海边清爽泳装",
    "qipao": "酒红蝶纹旗袍",
    "bunny": "星光兔耳装",
}

DEFAULT_IDLE_ORDER = {
    "waitress": ["idle_coffee", "idle_doze", "idle_chin", "yawn", "read"],
    "reaper": ["idle_butterfly", "idle_cloak_doze", "idle_cat", "sleepy_rub", "scythe"],
    "coat": ["idle_mug", "idle_doze", "idle_chin", "yawn", "read"],
    "pink_dress": ["idle_calm", "idle_butterfly", "idle_cat", "sleepy_rub"],
    "roomwear": ["idle_hug_knees", "idle_nap", "idle_cat", "yawn", "pillow"],
    "white_shirt": ["idle_tea", "idle_chin", "idle_doze", "sleepy_rub"],
}

DEFAULT_SLEEP_ORDER = {
    "waitress": ["idle_doze"],
    "reaper": ["idle_cloak_doze"],
    "coat": ["idle_doze"],
    "pink_dress": ["sleepy_rub", "idle_cat"],
    "roomwear": ["idle_nap", "idle_hug_knees"],
    "white_shirt": ["idle_doze"],
}

DEFAULT_FOCUS_ORDER = {
    "waitress": ["read", "idle_coffee"],
    "reaper": ["idle_butterfly", "scythe"],
    "coat": ["read", "idle_mug"],
    "pink_dress": ["idle_calm", "idle_butterfly"],
    "roomwear": ["pillow", "idle_hug_knees"],
    "white_shirt": ["idle_tea", "idle_chin"],
}

DEFAULT_STEAM = {"idle_coffee", "idle_mug", "idle_tea", "idle_cocoa"}
# assets/ 下的非服装资源目录，扫描皮肤包时应跳过，避免被误认为一套换装
NON_OUTFIT_DIRS = {"ui", "fonts", "icons", "mikado", "__pycache__"}
BUILT_IN_ORDER = [
    "waitress", "reaper", "coat", "pink_dress", "roomwear", "white_shirt",
    "yukata", "raincoat", "xmas", "swimwear", "qipao", "bunny",
]


@dataclass
class OutfitPack:
    key: str
    label: str
    sprites: dict[str, QPixmap] = field(default_factory=dict)
    idle_poses: list[str] = field(default_factory=list)
    sleep_poses: list[str] = field(default_factory=list)
    focus_poses: list[str] = field(default_factory=list)
    steam_poses: set[str] = field(default_factory=set)
    extra_quotes: list[str] = field(default_factory=list)
    is_external: bool = False


def ensure_external_skins_dir(skins_dir: Path) -> None:
    try:
        skins_dir.mkdir(parents=True, exist_ok=True)
        readme = skins_dir / "README_SKINS.txt"
        if not readme.exists():
            readme.write_text(
                "把自定义服装/皮肤文件夹放在这里即可被桌宠热加载：\n"
                "结构示例：\n"
                "  skins/my_outfit/\n"
                "    outfit.json   (可选，定义显示名/待机动作/台词)\n"
                "    idle_1.png\n"
                "    drag.png      (可选)\n"
                "    happy.png     (可选)\n"
                "    wink.png      (可选)\n"
                "    wave.png      (可选)\n\n"
                "outfit.json 示例：\n"
                "{\n"
                '  "label": "夏日浴衣",\n'
                '  "idle": ["idle_1", "idle_2"],\n'
                '  "sleep": ["idle_2"],\n'
                '  "focus": ["idle_1"],\n'
                '  "steam": [],\n'
                '  "quotes": ["尼嘻嘻，今晚的烟花挺好看吧？"]\n'
                "}\n"
                "放好后在右键或系统托盘点「刷新皮肤包」即可生效。\n",
                encoding="utf-8",
            )
    except Exception:
        pass


def _load_pack_from_folder(folder: Path, is_external: bool) -> OutfitPack | None:
    pngs = sorted(folder.glob("*.png"))
    if not pngs:
        return None

    key = folder.name
    sprites: dict[str, QPixmap] = {}
    for png in pngs:
        pix = QPixmap(str(png))
        if not pix.isNull():
            sprites[png.stem] = pix
    if not sprites:
        return None

    meta = {}
    meta_file = folder / "outfit.json"
    if meta_file.exists():
        try:
            meta = json.loads(meta_file.read_text(encoding="utf-8"))
        except Exception:
            meta = {}

    label = str(meta.get("label") or DEFAULT_LABELS.get(key) or key)
    idle_list = [p for p in meta.get("idle", DEFAULT_IDLE_ORDER.get(key, [])) if p in sprites]
    if not idle_list:
        idle_list = [k for k in sprites if k.startswith("idle_")] or [k for k in sprites if k != "drag"] or list(sprites.keys())

    sleep_list = [p for p in meta.get("sleep", DEFAULT_SLEEP_ORDER.get(key, [])) if p in sprites]
    if not sleep_list:
        sleep_list = [k for k in sprites if "doze" in k or "nap" in k or "sleep" in k] or idle_list[:1]

    focus_list = [p for p in meta.get("focus", DEFAULT_FOCUS_ORDER.get(key, [])) if p in sprites]
    if not focus_list:
        focus_list = [k for k in sprites if "read" in k or "coffee" in k or "tea" in k or "mug" in k] or idle_list[:1]

    steam_set = set(meta.get("steam", [k for k in sprites if k in DEFAULT_STEAM]))
    quotes = [str(q) for q in meta.get("quotes", []) if str(q).strip()]

    return OutfitPack(
        key=key,
        label=label,
        sprites=sprites,
        idle_poses=idle_list,
        sleep_poses=sleep_list,
        focus_poses=focus_list,
        steam_poses=steam_set,
        extra_quotes=quotes,
        is_external=is_external,
    )


def scan_outfit_packs(assets_dir: Path, external_skins_dir: Path) -> list[OutfitPack]:
    packs: dict[str, OutfitPack] = {}

    if assets_dir.exists():
        for child in sorted(assets_dir.iterdir()):
            if child.is_dir() and child.name not in NON_OUTFIT_DIRS:
                pack = _load_pack_from_folder(child, is_external=False)
                if pack is not None:
                    packs[pack.key] = pack

    ensure_external_skins_dir(external_skins_dir)
    if external_skins_dir.exists():
        for child in sorted(external_skins_dir.iterdir()):
            if child.is_dir():
                pack = _load_pack_from_folder(child, is_external=True)
                if pack is not None:
                    # External pack overrides same-key built-in pack or adds a brand new one
                    packs[pack.key] = pack

    ordered: list[OutfitPack] = []
    for k in BUILT_IN_ORDER:
        if k in packs:
            ordered.append(packs.pop(k))
    for k in sorted(packs.keys()):
        ordered.append(packs[k])
    return ordered
