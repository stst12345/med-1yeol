#!/usr/bin/env python3
"""🏥 병원비노트 — og-image.png (1200×630) 생성."""
from __future__ import annotations

import pathlib
from PIL import Image, ImageDraw, ImageFont

ROOT = pathlib.Path(__file__).resolve().parent.parent
OUT = ROOT / "public" / "og-image.png"
FONT = "/usr/share/fonts/pickle-hwp/NotoSansCJKkr-Regular.ttf"


def font(size: int) -> ImageFont.FreeTypeFont:
    return ImageFont.truetype(FONT, size)


def main() -> None:
    W, H = 1200, 630
    img = Image.new("RGB", (W, H), "#f2f9f7")
    d = ImageDraw.Draw(img)

    # 배경: 연한 민트 → 틸 그라데이션
    c0, c1 = (0xF2, 0xF9, 0xF7), (0xCD, 0xF2, 0xEC)
    for y in range(H):
        for x in range(0, W, 6):
            k = min(1.0, max(0.0, (x / W) * 0.55 + (y / H) * 0.45))
            r = int(c0[0] + (c1[0] - c0[0]) * k)
            g = int(c0[1] + (c1[1] - c0[1]) * k)
            b = int(c0[2] + (c1[2] - c0[2]) * k)
            d.rectangle([x, y, x + 6, y], fill=(r, g, b))

    ov = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    od = ImageDraw.Draw(ov)
    od.ellipse([W - 320, -190, W + 170, 300], fill=(13, 148, 136, 30))
    od.ellipse([-190, H - 250, 240, H + 140], fill=(13, 148, 136, 20))
    od.rounded_rectangle([628, 92, 1148, 548], radius=28, fill=(255, 255, 255, 240), outline=(211, 230, 225, 255), width=2)
    img = Image.alpha_composite(img.convert("RGBA"), ov).convert("RGB")
    d = ImageDraw.Draw(img)

    # 로고 배지
    d.rounded_rectangle([58, 58, 118, 118], radius=16, fill=(0x0D, 0x94, 0x88))
    # 병원 십자 표시 (이모지 대신 도형)
    d.rectangle([81, 68, 95, 108], fill="#ffffff")
    d.rectangle([68, 81, 108, 95], fill="#ffffff")
    d.text((130, 66), "익명 병원비·치료 정보 공유 · med.1yeol.com", font=font(23), fill="#0b6f66")

    # 왼쪽 타이틀
    d.text((52, 148), "병원비노트", font=font(104), fill="#122a27")
    d.text((58, 292), "병원 갔다 오면, 얼마 나왔는지", font=font(40), fill="#2f514b")
    d.text((58, 346), "병원 이름 없이 익명으로 나눠요", font=font(40), fill="#0b6f66")

    chips = ["진료과별 평균 병원비", "급여·비급여", "실손 청구"]
    x = 58
    for c in chips:
        tw = d.textlength(c, font=font(23))
        d.rounded_rectangle([x, 436, x + tw + 34, 488], radius=26, fill=(255, 255, 255), outline=(182, 213, 206), width=2)
        d.text((x + 17, 448), c, font=font(23), fill="#0b6f66")
        x += tw + 46

    d.text((58, 528), "병원명·원장명·주소·전화번호는 쓰지 않아요 · 5초 익명 기록", font=font(22), fill="#5e7f79")
    d.text((58, 572), "med.1yeol.com", font=font(30), fill="#0b6f66")

    # 오른쪽 목업: 진료과별 평균 카드
    rows = [
        ("내과", "평균 44,333원", "3건"),
        ("치과", "평균 233,333원", "3건"),
        ("정형외과", "평균 323,667원", "3건"),
        ("이비인후과", "평균 15,650원", "2건"),
    ]
    y = 124
    for dept, avg, cnt in rows:
        d.rounded_rectangle([656, y, 1120, y + 80], radius=14, fill=(242, 249, 247), outline=(211, 230, 225), width=1)
        d.text((676, y + 16), dept, font=font(24), fill="#122a27")
        d.text((1100, y + 16), cnt, font=font(18), fill="#5e7f79", anchor="ra")
        d.text((676, y + 46), avg, font=font(20), fill="#d9480f")
        y += 90
    d.text((656, 506), "진료과별 평균·최저·최고 본인부담금 실시간 집계", font=font(19), fill="#5e7f79")

    img.save(OUT, "PNG", optimize=True)
    print("og-image.png saved:", OUT, img.size)


if __name__ == "__main__":
    main()
