import argparse, math, random, shutil
from pathlib import Path
from PIL import Image, ImageSequence, ImageOps, ImageDraw, ImageEnhance

RAW_DIR, ALL_OUT_DIR, XIAOZHI_DIR = Path("raw_mochi_gifs"), Path("converted_410x502"), Path("xiaozhi_emotions")
CANVAS_W, CANVAS_H, SPRITE_W = 410, 502, 384

PRESET_COLORS = {"cyan": (0,240,255), "white": (255,255,255), "pink": (255,70,170), "green": (80,255,120), "amber": (255,190,0), "red": (255,45,45), "purple": (170,90,255), "blue": (60,150,255)}
MOOD_COLORS = {"angry": (255,45,45), "rage": (255,30,30), "love": (255,70,170), "kiss": (255,90,180), "happy": (80,255,120), "smile": (80,255,120), "laugh": (100,255,140), "sleep": (140,110,255), "sad": (70,140,255), "cry": (60,120,255), "confus": (255,200,50), "think": (255,200,50)}
XIAOZHI_MAP = {
    "neutral": "serene",
    "happy": "happy",
    "laughing": "laughing",
    "sad": "sobbing",
    "angry": "angry",
    "crying": "crying",
    "loving": "love",
    "embarrassed": "shy",
    "surprised": "surprised",
    "shocked": "scared",
    "thinking": "squint",
    "winking": "wink",
    "cool": "handsome",
    "relaxed": "relaxed",
    "delicious": "sushi",
    "kissy": "adore",
    "confident": "smirk",
    "sleepy": "sleepy",
    "silly": "playful",
    "confused": "mistake",
}
def parse_color(val):
    v = val.strip().lower().lstrip("#")
    if v in PRESET_COLORS: return PRESET_COLORS[v]
    return tuple(int(v[i:i+2], 16) for i in (0, 2, 4))

def render_4d(mode, idx, total, accent, talk):
    t = (idx / max(total, 1)) * 2 * math.pi
    pulse = (1.35 if talk else 0.85) * (0.75 + 0.25 * math.sin(t * 2))
    r, g, b = accent
    if mode == "grid":
        img = Image.new("RGB", (CANVAS_W, CANVAS_H), (4, 6, 14))
        d = ImageDraw.Draw(img)
        gc = (int(r*0.25*pulse), int(g*0.25*pulse), int(b*0.25*pulse))
        lc = (min(255,int(r*0.45*pulse)), min(255,int(g*0.45*pulse)), min(255,int(b*0.45*pulse)))
        d.line([(0, 260), (CANVAS_W, 260)], fill=lc, width=2)
        for i in range(-8, 9): d.line([(205 + i*24, 260), (205 + i*78, CANVAS_H)], fill=gc)
        for y in range(260 + (idx*(6 if talk else 3))%32, CANVAS_H, 32): d.line([(0, y), (CANVAS_W, y)], fill=lc)
        return img
    elif mode == "matrix":
        img = Image.new("RGB", (CANVAS_W, CANVAS_H), (0, 4, 8))
        d, rng = ImageDraw.Draw(img), random.Random(42)
        for c in range(26):
            layer = (c % 3) + 1
            yh = (rng.randint(0, CANVAS_H) + idx * layer * (14 if talk else 7)) % (CANVAS_H + 120) - 60
            for tail in range(10):
                fade = max(0.0, (1.0 - tail/10.0) * (0.22*layer) * pulse)
                ty = yh - tail * (6 + layer*2)
                if 0 <= ty < CANVAS_H: d.rectangle([c*15+6, ty, c*15+7+layer, ty+4], fill=(min(255,int(r*fade)), min(255,int(g*fade)), min(255,int(b*fade))))
        return img
    px_img = Image.new("RGB", (41, 50))
    px = px_img.load()
    sm = 2.0 if talk else 1.0
    for y in range(50):
        for x in range(41):
            val = ((math.sin(x*0.18 + t*sm) + math.cos(y*0.15 - t*sm) + math.sin((x+y)*0.12 + t*2))/3.0 + 1.0)*0.5
            inten = (val**2.2) * 0.42 * pulse
            px[x, y] = (min(255,int(r*inten)), min(255,int(g*inten)), min(255,int(b*inten)))
    return px_img.resize((CANVAS_W, CANVAS_H), Image.Resampling.BILINEAR)
class BgProvider:
    def __init__(self, bg, dim):
        self.bg, self.dim, self.mode, self.frames = bg.strip(), max(0.05, min(1.0, dim)), "solid", []
        if self.bg.lower().startswith("4d"):
            self.mode = "4d"
            self.style = self.bg.split(":", 1)[1].lower() if ":" in self.bg else "nebula"
        elif Path(self.bg).is_file():
            im = Image.open(self.bg)
            self.mode = "live" if getattr(im, "is_animated", False) and im.n_frames > 1 else "image"
            for f in (ImageSequence.Iterator(im) if self.mode == "live" else [im]):
                self.frames.append(ImageEnhance.Brightness(ImageOps.fit(f.convert("RGB"), (CANVAS_W, CANVAS_H))).enhance(self.dim))
        else:
            self.frames.append(Image.new("RGB", (CANVAS_W, CANVAS_H), parse_color(self.bg)))
    def get(self, idx, total, accent, talk):
        if self.mode == "4d": return render_4d(self.style, idx, total, accent, talk)
        return self.frames[idx % len(self.frames)].copy()

def draw_mouth(d, cx, cy, state, col, s=4):
    if state == 0:
        for px, py in [(-4,0),(-3,1),(-2,1),(-1,0),(0,0),(1,1),(2,1),(3,0)]:
            d.rectangle([cx+px*s, cy+py*s, cx+(px+1)*s-1, cy+(py+1)*s-1], fill=col)
    elif state in (1, 3): d.rectangle([cx-3*s, cy-s, cx+3*s-1, cy+2*s-1], fill=col)
    elif state == 2: d.rectangle([cx-4*s, cy-s, cx+4*s-1, cy+4*s-1], fill=col)

def convert_gif(src, dst, base_col, mood_cols, bgp, talk):
    col = next((rgb for k, rgb in MOOD_COLORS.items() if mood_cols and k in src.name.lower()), base_col)
    with Image.open(src) as im:
        frames, durs = [], []
        w, h = im.size
        nh = int(h * (SPRITE_W / w))
        px, py = (CANVAS_W - SPRITE_W)//2, ((CANVAS_H - nh)//2) - (24 if talk else 0)
        raw = list(ImageSequence.Iterator(im))
        for idx, f in enumerate(raw):
            durs.append(f.info.get("duration", 60))
            mask = f.convert("L").point(lambda p: 255 if p > 40 else 0).resize((SPRITE_W, nh), Image.Resampling.NEAREST)
            fg = Image.new("RGB", (SPRITE_W, nh), col)
            canvas = bgp.get(idx, len(raw), col, talk)
            canvas.paste(fg, (px, py), mask)
            if talk: draw_mouth(ImageDraw.Draw(canvas), CANVAS_W//2, py+nh+18, idx%4, col)
            frames.append(canvas.quantize(colors=64 if bgp.mode=="solid" else 128, method=Image.Quantize.FASTOCTREE))
        if frames: frames[0].save(dst, save_all=True, append_images=frames[1:], duration=durs, loop=0, disposal=2, optimize=True)


def enforce_max_mb(folder: Path, max_mb: float):
    limit = int(max_mb * 1024 * 1024)
    total = sum(f.stat().st_size for f in folder.glob("*.gif"))
    if total <= limit:
        print(f"Size OK: {total/1024/1024:.2f} MB <= {max_mb} MB")
        return
    print(f"Optimizing {total/1024/1024:.2f} MB -> target <= {max_mb} MB...")
    for colors, step in [(64, 1), (48, 2), (32, 2)]:
        for gif in sorted(folder.glob("*.gif")):
            with Image.open(gif) as im:
                frames, durs = [], []
                for idx, f in enumerate(ImageSequence.Iterator(im)):
                    if idx % step != 0: continue
                    durs.append(f.info.get("duration", 60) * step)
                    frames.append(f.convert("RGB").quantize(colors=colors, method=Image.Quantize.FASTOCTREE))
                if frames:
                    frames[0].save(gif, save_all=True, append_images=frames[1:], duration=durs, loop=0, disposal=2, optimize=True)
        total = sum(f.stat().st_size for f in folder.glob("*.gif"))
        if total <= limit:
            print(f"Optimized to {total/1024/1024:.2f} MB (colors={colors}, frame_step={step})")
            return

def main():
    p = argparse.ArgumentParser()
    p.add_argument("--color", default="cyan")
    p.add_argument("--mood-colors", action="store_true")
    p.add_argument("--bg", default="#000000")
    p.add_argument("--bg-dim", type=float, default=0.45)
    p.add_argument("--talk", action="store_true")
    p.add_argument("--max-mb", type=float, default=7.2)
    a = p.parse_args()
    col, bgp = parse_color(a.color), BgProvider(a.bg, a.bg_dim)
    ALL_OUT_DIR.mkdir(exist_ok=True); XIAOZHI_DIR.mkdir(exist_ok=True)
    conv = {}
    for g in sorted(RAW_DIR.rglob("*.gif")):
        if g.name.lower() == "blank.gif": continue
        c_out = ALL_OUT_DIR / f"{g.stem}_calm.gif"
        convert_gif(g, c_out, col, a.mood_colors, bgp, False)
        t_out = ALL_OUT_DIR / f"{g.stem}_talk.gif" if a.talk else c_out
        if a.talk: convert_gif(g, t_out, col, a.mood_colors, bgp, True)
        conv[g.stem.lower()] = (c_out, t_out)
        print(f"Processed [{bgp.mode.upper()}]: {g.name}")
    fb = next((k for k in conv if "normal" in k or "idle" in k), next(iter(conv)))
    for emo, kw in XIAOZHI_MAP.items():
        mk = next((k for k in conv if kw in k), fb)
        chosen = conv[mk][0] if emo in {"neutral","sleepy","relaxed"} else conv[mk][1]
        shutil.copy(chosen, XIAOZHI_DIR / f"{emo}.gif")
        print(f"Mapped [{emo}.gif] <- {chosen.name}")

    enforce_max_mb(XIAOZHI_DIR, a.max_mb)

if __name__ == "__main__": main()
