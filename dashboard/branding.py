"""
AdSync Marketing — Brand Identity & Visual Asset Engine
-------------------------------------------------------
Reusable branding system providing official logos, watermarks,
color palettes, typography hierarchy, and intro/outro stingers.
"""

import os
from pathlib import Path
from typing import Optional, Tuple, Dict, Any, List
from PIL import Image, ImageDraw, ImageFont

PROJECT_ROOT = Path(__file__).resolve().parent.parent

# Official Logo File Paths
ASSETS_DIR = PROJECT_ROOT / "assets" / "branding"
PRIMARY_LOGO_PATH = ASSETS_DIR / "adsync-logo.png"
DARK_LOGO_PATH = ASSETS_DIR / "adsync-logo-dark.png"    # For light backgrounds
LIGHT_LOGO_PATH = ASSETS_DIR / "adsync-logo-white.png"  # For dark backgrounds

# Official AdSync Color Palette
COLOR_CYAN = (56, 189, 248)          # #38BDF8 - Primary Brand Cyan
COLOR_EMERALD = (16, 185, 129)       # #10B981 - Conversion Success Green
COLOR_AMBER = (245, 158, 11)         # #F59E0B - Hook / Problem Attention
COLOR_INDIGO = (99, 102, 241)        # #6366F1 - Strategic Blueprint Accent
COLOR_CARD_DARK = (15, 23, 42, 215)   # Slate 900 Glassmorphic Backdrop
COLOR_CARD_BORDER = (56, 189, 248, 180) # Subtle Cyan Glow Border
COLOR_TEXT_MAIN = (248, 250, 252)    # Pure Crisp White
COLOR_TEXT_MUTED = (148, 163, 184)   # Slate 400 Light Dim


def get_system_font(size: int, bold: bool = False) -> ImageFont.ImageFont:
    """Returns a crisp TrueType system font (Segoe UI or Arial), falling back gracefully."""
    font_candidates = [
        "C:/Windows/Fonts/segoeuib.ttf" if bold else "C:/Windows/Fonts/segoeui.ttf",
        "C:/Windows/Fonts/arialbd.ttf" if bold else "C:/Windows/Fonts/arial.ttf",
        "/System/Library/Fonts/Supplemental/Arial.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf" if bold else "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"
    ]
    for path in font_candidates:
        if os.path.exists(path):
            try:
                return ImageFont.truetype(path, size=size)
            except Exception:
                continue
    try:
        return ImageFont.load_default(size=size)
    except Exception:
        return ImageFont.load_default()


class BrandIdentityManager:
    """Manages logo placement, watermark scaling, and brand styling for video compositing."""

    def __init__(self, assets_dir: Path = ASSETS_DIR):
        self.assets_dir = assets_dir
        self.primary_logo = PRIMARY_LOGO_PATH
        self.logo_available = self.primary_logo.is_file()

        if not self.logo_available:
            print(f"[Branding Notice] Official logo file '{PRIMARY_LOGO_PATH}' is currently missing from assets/branding/.")
            print("[Branding Notice] Utilizing stylized typography watermark until the official PNG asset is placed.")

    def get_logo_image(self, target_width: int = 240, dark_mode: bool = True) -> Optional[Image.Image]:
        """
        Loads the official AdSync logo, scales it with locked aspect ratio,
        and applies transparency. Never stretches or skews the image.
        Returns None if the logo file is missing.
        """
        chosen_path = self.primary_logo
        if not chosen_path.is_file():
            if dark_mode and LIGHT_LOGO_PATH.is_file():
                chosen_path = LIGHT_LOGO_PATH
            elif not dark_mode and DARK_LOGO_PATH.is_file():
                chosen_path = DARK_LOGO_PATH
            else:
                return None

        try:
            logo = Image.open(chosen_path).convert("RGBA")
            orig_w, orig_h = logo.size
            if orig_w == 0 or orig_h == 0:
                return None
            ratio = orig_h / orig_w
            target_h = int(target_width * ratio)
            resized = logo.resize((target_width, target_h), Image.Resampling.LANCZOS)
            return resized
        except Exception as e:
            print(f"[Branding Warning] Error loading logo: {e}")
            return None

    def draw_watermark(
        self,
        canvas: Image.Image,
        position: str = "top-right",
        opacity: float = 0.88,
        margin: Tuple[int, int] = (80, 80)
    ) -> None:
        """
        Renders a non-obtrusive, high-visibility watermark on the 1080x1920 canvas.
        Uses the official logo PNG if available; otherwise renders the official
        AdSync brand pill badge.
        """
        draw = ImageDraw.Draw(canvas, "RGBA")
        W, H = canvas.size
        mx, my = margin

        logo_img = self.get_logo_image(target_width=220)
        if logo_img:
            # Apply alpha opacity
            if opacity < 1.0:
                r, g, b, a = logo_img.split()
                a = a.point(lambda p: int(p * opacity))
                logo_img = Image.merge("RGBA", (r, g, b, a))

            lw, lh = logo_img.size
            if position == "top-right":
                pos = (W - lw - mx, my)
            elif position == "top-left":
                pos = (mx, my)
            else:  # bottom-right
                pos = (W - lw - mx, H - lh - my - 120)

            # Subtle dark glass backing behind logo so it stays crisp on bright scenes
            pad_x, pad_y = 18, 12
            draw.rounded_rectangle(
                [(pos[0] - pad_x, pos[1] - pad_y), (pos[0] + lw + pad_x, pos[1] + lh + pad_y)],
                radius=18,
                fill=(10, 15, 28, int(175 * opacity)),
                outline=(56, 189, 248, int(110 * opacity)),
                width=2
            )

            # Paste logo with alpha channel
            canvas.alpha_composite(logo_img, dest=pos)
        else:
            # Fallback badge when official logo PNG is missing
            badge_text = "ADSYNC"
            font_badge = get_system_font(size=24, bold=True)

            bw, bh = 180, 52
            if position == "top-right":
                bx, by = W - bw - mx, my
            else:
                bx, by = mx, my

            # Glassmorphic pill behind text
            draw.rounded_rectangle(
                [(bx, by), (bx + bw, by + bh)],
                radius=26,
                fill=(15, 23, 42, int(210 * opacity)),
                outline=(56, 189, 248, int(220 * opacity)),
                width=2
            )
            draw.text(
                (bx + 26, by + 14),
                badge_text,
                fill=(56, 189, 248, int(255 * opacity)),
                font=font_badge
            )

    def draw_scene_overlay(
        self,
        scene_idx: int,
        total_scenes: int,
        topic: str,
        scene_text: str,
        badge_text: str,
        is_final_scene: bool = False,
        cta_text: str = "👉 TAP LINK IN BIO TO FIX YOUR FUNNEL",
        target_size: Tuple[int, int] = (1080, 1920),
        animated_captions: bool = True
    ) -> Image.Image:
        """
        Constructs a complete 1080x1920 transparent PNG overlay for a scene.
        Includes watermark, scene counter, kinetic caption cards with highlighted keywords,
        and conversion CTA.
        When animated_captions=True, renders a sleek centered floating badge pill, leaving
        the lower-third region unobstructed for real-time word-by-word subtitles.
        """
        W, H = target_size
        overlay = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        draw = ImageDraw.Draw(overlay, "RGBA")

        # 1. Top Brand Header Bar Accent
        draw.rectangle([(0, 0), (W, 14)], fill=COLOR_CYAN + (255,))
        draw.rectangle([(0, H - 14), (W, H)], fill=COLOR_CYAN + (255,))

        # 2. Watermark / Logo in Top Corner
        self.draw_watermark(overlay, position="top-right", opacity=0.92, margin=(80, 80))

        # 3. Top Category Tag Pill (Left)
        font_pill = get_system_font(size=22, bold=True)
        font_counter = get_system_font(size=22, bold=False)
        font_title = get_system_font(size=36, bold=True)
        font_badge = get_system_font(size=24 if animated_captions else 26, bold=True)
        font_body = get_system_font(size=44, bold=False)
        font_cta = get_system_font(size=32, bold=True)

        draw.rounded_rectangle(
            [(80, 80), (380, 136)],
            radius=26,
            fill=(15, 23, 42, 210),
            outline=COLOR_CYAN + (220,),
            width=2
        )
        draw.text((105, 94), "MARKETING LABS", fill=COLOR_CYAN + (255,), font=font_pill)

        # 4. Scene Counter
        draw.text((410, 94), f"{scene_idx + 1:02d} / {total_scenes:02d}", fill=COLOR_TEXT_MUTED + (255,), font=font_counter)

        # 5. Scene Badge
        badge_color = COLOR_AMBER if scene_idx == 0 else (COLOR_EMERALD if is_final_scene else COLOR_CYAN)
        clean_badge = badge_text.replace("●", "").strip().upper()

        if animated_captions:
            # Modern floating badge pill centered above kinetic subtitle area
            bbox = font_badge.getbbox(clean_badge) if hasattr(font_badge, "getbbox") else (0, 0, len(clean_badge) * 16, 30)
            text_w = bbox[2] - bbox[0]
            bw = max(260, text_w + 90)
            bh = 52
            bx, by = (W - bw) // 2, 1260

            draw.rounded_rectangle(
                [(bx, by), (bx + bw, by + bh)],
                radius=26,
                fill=COLOR_CARD_DARK,
                outline=COLOR_CARD_BORDER,
                width=2
            )
            dot_cx, dot_cy = bx + 32, by + 26
            dot_radius = 6
            draw.ellipse(
                [(dot_cx - dot_radius - 2, dot_cy - dot_radius - 2), (dot_cx + dot_radius + 2, dot_cy + dot_radius + 2)],
                fill=badge_color + (90,)
            )
            draw.ellipse(
                [(dot_cx - dot_radius, dot_cy - dot_radius), (dot_cx + dot_radius, dot_cy + dot_radius)],
                fill=badge_color + (255,)
            )
            draw.text((dot_cx + 20, by + 12), clean_badge, fill=badge_color + (255,), font=font_badge)
        else:
            # Traditional card with wrapped static text lines (fallback mode)
            card_y = 1140
            card_h = 390
            draw.rounded_rectangle(
                [(70, card_y), (W - 70, card_y + card_h)],
                radius=32,
                fill=COLOR_CARD_DARK,
                outline=COLOR_CARD_BORDER,
                width=2
            )
            dot_cx, dot_cy = 118, card_y + 51
            dot_radius = 6
            draw.ellipse(
                [(dot_cx - dot_radius - 2, dot_cy - dot_radius - 2), (dot_cx + dot_radius + 2, dot_cy + dot_radius + 2)],
                fill=badge_color + (90,)
            )
            draw.ellipse(
                [(dot_cx - dot_radius, dot_cy - dot_radius), (dot_cx + dot_radius, dot_cy + dot_radius)],
                fill=badge_color + (255,)
            )
            draw.text((dot_cx + 20, card_y + 36), clean_badge, fill=badge_color + (255,), font=font_badge)

            wrapped_lines = self._wrap_text(scene_text, max_chars=28)
            y_text = card_y + 98
            for line in wrapped_lines:
                self._draw_highlighted_line(draw, line, (110, y_text), font_body)
                y_text += 58

        # 6. Bottom Call to Action Banner
        if is_final_scene:
            draw.rounded_rectangle(
                [(90, 1580), (W - 90, 1710)],
                radius=65,
                fill=COLOR_EMERALD + (245,),
                outline=(255, 255, 255, 180),
                width=2
            )
            clean_cta = cta_text.replace("👉", "").replace("▶", "").strip()
            bbox = font_cta.getbbox(clean_cta) if hasattr(font_cta, "getbbox") else (0, 0, len(clean_cta) * 20, 40)
            tw = bbox[2] - bbox[0]
            # Sleek vector play triangle + perfectly centered text
            triangle_w, triangle_h = 16, 22
            total_w = triangle_w + 16 + tw
            start_x = (W - total_w) // 2
            mid_y = 1580 + (1710 - 1580) // 2
            draw.polygon(
                [
                    (start_x, mid_y - triangle_h // 2),
                    (start_x, mid_y + triangle_h // 2),
                    (start_x + triangle_w, mid_y)
                ],
                fill=(15, 23, 42, 255)
            )
            draw.text((start_x + triangle_w + 16, mid_y - 20), clean_cta, fill=(15, 23, 42, 255), font=font_cta)
        else:
            draw.rounded_rectangle(
                [(100, 1600), (W - 100, 1685)],
                radius=42,
                fill=(15, 23, 42, 210),
                outline=(51, 65, 85, 180),
                width=2
            )
            bp_text = "ADSYNC CLIENT ACQUISITION BLUEPRINT"
            bbox_bp = font_pill.getbbox(bp_text) if hasattr(font_pill, "getbbox") else (0, 0, len(bp_text) * 14, 25)
            bp_w = bbox_bp[2] - bbox_bp[0]
            bp_x = (W - bp_w) // 2
            draw.text((bp_x, 1628), bp_text, fill=COLOR_TEXT_MUTED + (255,), font=font_pill)

        return overlay

    def _draw_highlighted_line(
        self,
        draw: ImageDraw.ImageDraw,
        text: str,
        position: Tuple[int, int],
        font: Any
    ) -> None:
        """Draws text with automated keyword highlighting for key metrics and marketing terms."""
        keywords = {
            "views", "customers", "clients", "leads", "revenue", "conversions",
            "funnel", "payroll", "qualify", "buyers", "meta", "ads", "zero", "money"
        }
        words = text.split()
        x, y = position
        for i, word in enumerate(words):
            clean_word = word.lower().strip(".,!?:;\"'")
            color = COLOR_CYAN + (255,) if clean_word in keywords else COLOR_TEXT_MAIN + (255,)
            draw.text((x, y), word, fill=color, font=font)
            # Advance x
            bbox = font.getbbox(word) if hasattr(font, "getbbox") else (0, 0, len(word) * 22, 40)
            word_w = bbox[2] - bbox[0] + 12
            x += word_w

    def _wrap_text(self, text: str, max_chars: int = 30) -> List[str]:
        words = text.split()
        lines_arr, cur, cur_len = [], [], 0
        for w in words:
            if cur_len + len(w) + 1 > max_chars:
                lines_arr.append(" ".join(cur))
                cur = [w]
                cur_len = len(w)
            else:
                cur.append(w)
                cur_len += len(w) + 1
        if cur:
            lines_arr.append(" ".join(cur))
        return lines_arr[:4]  # Maximum 4 lines to fit card comfortably
