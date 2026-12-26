#!/usr/bin/env python3
"""🏥 병원비노트 — 시드 데이터 생성기.

현실적인 한국 진료비 기준의 가상 기록 24건 + 댓글 30건 + 도움됐어요 반응을 만든다.
- 모든 진료과(11개)가 1건 이상, 모든 지역이 고루 들어간다.
- 병원명·의사 실명·주소·전화번호·실제 개인정보 0건 (생성 시 금지 필터로 검증).
- 실행: python3 tools/build_seed.py   →  seed.sql
"""
from __future__ import annotations

import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import local_server as LS  # noqa: E402

# (region, dept, symptom, treatment, cost, cost_type, insurance, memo, nick, views, helpful, created_at UTC)
POSTS = [
    ("seoul", "internal", "감기 몸살 진료", "진찰 + 혈액검사 + 약 처방 3일분 받았어요. 열은 없었고 목이 많이 부었대요.", 6800, "covered", "claimed", "그냥 동네 진료 받으러 갔어요", "익명", 312, 14, "2026-12-26T00:20:00.000Z"),
    ("gyeonggi", "dental", "스케일링 + 충치 1개", "1년 만에 스케일링 받고 앞니 충치 레진 때웠어요. 스케일링은 급여, 레진은 비급여였어요.", 92000, "mixed", "claimed", "레진이 7만원 정도였어요", "치과공포증", 254, 11, "2026-12-25T05:10:00.000Z"),
    ("seoul", "ortho", "허리 디스크 의심 도수치료", "엑스레이 + 물리치료 3회 + 도수치료 5회 받았어요. 도수는 전액 비급여더라고요.", 410000, "mixed", "not_claimed", "실손 청구는 아직 안 했어요. 되는지 확인 중", "허리환자", 480, 22, "2026-12-24T02:40:00.000Z"),
    ("busan", "ent", "독감 검사 + 인후염", "독감 신속검사랑 항생제 처방 받았어요. 검사비가 생각보다 나왔어요.", 21500, "mixed", "claimed", "독감 검사는 비급여라고 하더라고요", "감기조심", 198, 7, "2026-12-25T09:30:00.000Z"),
    ("seoul", "derma", "여드름 약 처방 + 압출", "진료 + 여드름 압출 관리 1회 받았어요. 처방약은 급여, 관리는 비급여였어요.", 135000, "mixed", "not_claimed", "관리는 비급여라 실손 확인이 필요해요", "피부고민", 301, 9, "2026-12-23T11:00:00.000Z"),
    ("gyeonggi", "ophth", "라식 수술 (양안)", "라식 양안 수술 받았어요. 검사비 포함이고 사후 관리 1년 포함이래요.", 1900000, "noncovered", "none", "비급여라 실손 안 되는 거 알고 결정했어요", "안경탈출", 512, 18, "2026-12-22T06:20:00.000Z"),
    ("seoul", "obgyn", "임신 초기 산전 검진", "초음파 + 피검사 + 엽산 처방 받았어요. 국민행복카드로 결제했어요.", 32000, "covered", "none", "첫 검진이라 긴장했는데 친절했어요", "예비엄마", 243, 8, "2026-12-24T07:15:00.000Z"),
    ("daejeon", "uro", "요로결석 응급 통증", "CT + 진통제 + 체외충격파쇄석술 했어요. 급여랑 비급여가 섞여 있었어요.", 680000, "mixed", "claimed", "결석이 커서 쇄석술까지 받았어요", "결석경험자", 389, 13, "2026-12-21T13:40:00.000Z"),
    ("jeonbuk", "hanui", "어깨 결림 추나요법", "추나요법 1회 + 침 치료 받았어요. 추나는 건강보험이 일부 적용됐어요.", 42000, "mixed", "not_claimed", "10회 끊으면 조금 더 싸더라고요", "어깨무거움", 176, 6, "2026-12-23T01:25:00.000Z"),
    ("gyeonggi", "er", "야간 응급실 손 베임 봉합", "밤 11시에 손을 베어 응급실 가서 봉합 4바늘 했어요. 야간 가산이 붙었어요.", 142000, "covered", "claimed", "경증이라 비용이 이 정도 나왔어요", "밤일꾼", 421, 15, "2026-12-20T15:10:00.000Z"),
    ("seoul", "dental", "사랑니 매복 발치", "아래 사랑니가 매복이라 발치하고 실밥까지 받았어요. 파노라마 촬영도 했어요.", 88000, "covered", "claimed", "매복이라 조금 더 나왔어요", "사랑니끝", 356, 19, "2026-12-19T04:05:00.000Z"),
    ("busan", "internal", "수면 위내시경", "수면 위내시경 받았어요. 검사 자체는 급여, 수면 마취가 비급여였어요.", 115000, "mixed", "claimed", "전날 금식 안내를 잘 지켰어요", "건강검진", 287, 12, "2026-12-18T06:00:00.000Z"),
    ("incheon", "ortho", "발목 염좌 물리치료", "발목을 삐어서 깁스 한 달 + 물리치료 6회 받았어요.", 96000, "covered", "not_claimed", "다친 날 바로 깁스했어요", "발목삐끗", 162, 5, "2026-12-22T01:30:00.000Z"),
    ("busan", "derma", "모공 레이저 3회", "모공 레이저 3회 받았어요. 1회씩이 아니라 패키지로 결제했어요.", 450000, "noncovered", "none", "비급여라 패키지로만 받았어요", "피부관리", 233, 4, "2026-12-20T08:45:00.000Z"),
    ("daegu", "ent", "코막힘 비염 진료", "비염 검사랑 처방 받았어요. 스프레이 약이 따로 나왔어요.", 9800, "covered", "claimed", "환절기마다 가고 있어요", "코막힘", 154, 3, "2026-12-21T03:10:00.000Z"),
    ("seoul", "ophth", "백내장 수술 (한쪽 눈)", "부모님 백내장 수술 한쪽 했어요. 기본 렌즈는 급여, 다초점은 비급여라 선택했어요.", 2650000, "mixed", "none", "다초점 렌즈는 비급여로 200만원이 넘었어요", "장남", 468, 21, "2026-12-17T09:20:00.000Z"),
    ("gyeonggi", "obgyn", "제왕절개 분만", "제왕절개로 출산했어요. 2인실 사용했고 본인부담금은 올렸습니다.", 1180000, "covered", "claimed", "산정특례로 본인부담이 낮아졌어요", "둘째맘", 507, 24, "2026-12-16T05:30:00.000Z"),
    ("seoul", "other", "뇌 MRI (두통)", "두통이 심해서 뇌 MRI 찍었어요. 급여 적용받아서 그나마 괜찮았어요.", 540000, "covered", "claimed", "급여 기준에 맞는다고 해주셨어요", "두통러", 445, 17, "2026-12-19T12:00:00.000Z"),
    ("seoul", "hanui", "감기 몸살 한약 10일분", "몸살이 안 나아서 한약 10일분 지었어요. 첩약은 비급여예요.", 380000, "noncovered", "none", "한약값은 거의 비급여였어요", "환절기", 219, 6, "2026-12-18T12:30:00.000Z"),
    ("chungnam", "er", "아이 발목 다쳐 응급실", "아이가 놀이터에서 발목을 다쳐서 응급실 갔어요. 엑스레이 찍고 깁스했어요.", 78000, "covered", "claimed", "다행히 골절은 아니었어요", "두아이아빠", 188, 7, "2026-12-17T14:00:00.000Z"),
    ("gangwon", "internal", "고혈압 약 처방", "혈압약 30일분 처방받았어요. 매달 가서 받고 있어요.", 11200, "covered", "none", "만성질환은 병원비가 크게 안 드네요", "50대", 131, 4, "2026-12-16T01:00:00.000Z"),
    ("gyeongnam", "ortho", "무릎 MRI + 관절 주사", "무릎이 아파서 MRI 찍고 히알루론산 주사 맞았어요. MRI는 급여, 주사는 비급여였어요.", 465000, "mixed", "claimed", "MRI 급여 기준은 나이에 따라 다르다고 하더라고요", "무릎아파", 372, 16, "2026-12-15T07:40:00.000Z"),
    ("gwangju", "dental", "앞니 크라운 (금니)", "앞니 신경치료하고 크라운 씌웠어요. 크라운은 비급여예요.", 520000, "mixed", "claimed", "금니가 45만원 정도였어요", "앞니", 298, 10, "2026-12-14T03:20:00.000Z"),
    ("jeju", "other", "독감 예방접종 (4가)", "독감 백신 맞았어요. 가격이 조금씩 다른 것 같아요.", 45000, "noncovered", "claimed", "국가 지원 대상은 무료일 수 있어요", "제주민", 143, 5, "2026-12-13T04:30:00.000Z"),
]

# (post_id, body, nick, created_at UTC)
COMMENTS = [
    (1, "저도 비슷하게 나왔어요. 진찰료랑 약값 해서 만 원 안쪽이었어요.", "익명", "2026-12-26T00:50:00.000Z"),
    (1, "목감기는 약 잘 챙겨 먹고 물 많이 드세요.", "감기조심", "2026-12-26T01:20:00.000Z"),
    (2, "레진이 비급여인 걸 모르는 분이 많더라고요. 저도 7만원 냈어요.", "치과경력", "2026-12-25T06:00:00.000Z"),
    (3, "도수치료는 실손보험 보장 여부가 갈려요. 보험사에 먼저 확인해 보세요.", "보험잘알", "2026-12-24T03:30:00.000Z"),
    (3, "도수 5회에 40만원이면 평균 정도네요.", "허리환자", "2026-12-24T04:10:00.000Z"),
    (3, "저는 10회 끊었더니 조금 깎아 주더라고요.", "35직장인", "2026-12-24T09:00:00.000Z"),
    (4, "독감 검사는 비급여였어요. 저는 3만원 나왔어요.", "감기조심", "2026-12-25T10:05:00.000Z"),
    (5, "압출 관리는 대부분 비급여라 실손 확인 꼭 해 보세요.", "피부고민", "2026-12-23T12:00:00.000Z"),
    (6, "라식 검사비는 따로 내는 곳도 있더라고요. 포함이라니 좋네요.", "안경탈출", "2026-12-22T08:00:00.000Z"),
    (6, "사후 관리는 보통 1년 포함됩니다.", "눈건강", "2026-12-22T09:30:00.000Z"),
    (7, "행복카드로 결제하면 정산이 편해요.", "둘째맘", "2026-12-24T08:20:00.000Z"),
    (8, "결석 통증은 정말 아프죠. 고생하셨어요.", "건강지킴", "2026-12-21T14:40:00.000Z"),
    (9, "추나요법은 건강보험이 일부 적용돼요. 첩약은 비급여예요.", "한의원경험", "2026-12-23T02:30:00.000Z"),
    (10, "야간 응급실은 가산이 붙어서 낮보다 비싸요.", "밤일꾼", "2026-12-20T16:30:00.000Z"),
    (10, "봉합 실밥 푸는 건 따로 안 받았어요.", "응급실경험", "2026-12-21T01:10:00.000Z"),
    (11, "매복 사랑니는 8만원대도 있더라고요.", "사랑니끝", "2026-12-19T05:30:00.000Z"),
    (11, "실밥 푸는 날은 예약하고 가세요.", "치과경력", "2026-12-19T07:00:00.000Z"),
    (12, "수면 마취는 비급여예요. 저도 따로 냈어요.", "건강검진", "2026-12-18T07:00:00.000Z"),
    (12, "검사 당일엔 택시 타고 가시는 게 좋아요.", "40대직장인", "2026-12-18T10:00:00.000Z"),
    (13, "물리치료는 급여라 부담이 적어요.", "발목삐끗", "2026-12-22T02:40:00.000Z"),
    (14, "패키지로 결제하면 회당 가격이 내려가요.", "피부관리", "2026-12-20T10:00:00.000Z"),
    (16, "다초점 렌즈는 비급여가 맞아요. 부모님도 선택하셨어요.", "장남", "2026-12-17T10:30:00.000Z"),
    (16, "단초점은 급여라 부담이 훨씬 적어요.", "눈건강", "2026-12-17T11:20:00.000Z"),
    (17, "제왕절개는 산정특례로 본인부담이 5%예요.", "둘째맘", "2026-12-16T07:00:00.000Z"),
    (17, "2인실은 병실 차액이 붙을 수 있어요.", "예비엄마", "2026-12-16T09:30:00.000Z"),
    (18, "급여 MRI는 대략 반값 이하로 나와요.", "두통러", "2026-12-19T13:30:00.000Z"),
    (22, "히알루론산 주사는 비급여예요. 저도 1회에 8만원 냈어요.", "무릎아파", "2026-12-15T09:00:00.000Z"),
    (22, "MRI 급여 기준은 의사가 판단해요.", "건강지킴", "2026-12-15T11:00:00.000Z"),
    (23, "금니는 45만원 정도가 평균이에요.", "앞니", "2026-12-14T05:00:00.000Z"),
    (24, "백신은 가격이 다르더라고요.", "제주민", "2026-12-13T06:00:00.000Z"),
]


def sql_str(value) -> str:
    if value is None:
        return "NULL"
    if isinstance(value, (int, float)):
        return str(value)
    return "'" + str(value).replace("'", "''") + "'"


def build() -> str:
    lines = ["-- 🏥 병원비노트 시드 데이터 (tools/build_seed.py로 생성) — 가상의 비용·치료 기록 24건 + 댓글 30건",
             "-- 병원명·의사명·주소·전화번호·실제 개인정보 0건. 모든 수치는 참고용 가상 사례입니다.", ""]
    for idx, p in enumerate(POSTS, start=1):
        region, dept, symptom, treatment, cost, ctype, ins, memo, nick, views, helpful, created = p
        assert 0 <= cost <= LS.COST_MAX
        assert LS.classify_content(symptom, treatment, memo, nick) is None, (symptom, LS.classify_content(symptom, treatment, memo, nick))
        lines.append(
            "INSERT INTO med_posts (id, region, dept, symptom, treatment, cost, cost_type, insurance, memo, author_nick, ip_prefix, ip_hash, password_hash, password_salt, views, is_hidden, is_seed, created_at, updated_at) VALUES ("
            + ", ".join([
                sql_str(idx), sql_str(region), sql_str(dept), sql_str(symptom), sql_str(treatment), sql_str(cost),
                sql_str(ctype), sql_str(ins), sql_str(memo), sql_str(nick), sql_str(""), sql_str(""),
                sql_str("seed-account-disabled"), sql_str(""), sql_str(views), "0", "1", sql_str(created), sql_str(created),
            ]) + ");"
        )
    lines.append("")
    for cid, (post_id, body, nick, created) in enumerate(COMMENTS, start=1):
        assert LS.classify_content(body, nick) is None, (body, LS.classify_content(body, nick))
        lines.append(
            "INSERT INTO med_comments (id, post_id, body, author_nick, ip_prefix, ip_hash, password_hash, password_salt, is_hidden, is_seed, created_at, updated_at) VALUES ("
            + ", ".join([
                sql_str(cid), sql_str(post_id), sql_str(body), sql_str(nick), sql_str(""), sql_str(""),
                sql_str("seed-account-disabled"), sql_str(""), "0", "1", sql_str(created), sql_str(created),
            ]) + ");"
        )
    lines.append("")
    for idx, p in enumerate(POSTS, start=1):
        helpful = p[10]
        created = p[11]
        for i in range(helpful):
            key = f"seed-{idx:02d}-{i + 1:02d}"
            lines.append(
                "INSERT INTO med_reactions (post_id, reactor_key, created_at) VALUES ("
                + ", ".join([sql_str(idx), sql_str(key), sql_str(created)]) + ");"
            )
    lines.append("")
    return "\n".join(lines)


def main() -> None:
    sql = build()
    out = ROOT / "seed.sql"
    out.write_text(sql, encoding="utf-8")
    total_helpful = sum(p[10] for p in POSTS)
    print(f"seed.sql written: {out}  ({len(POSTS)} posts, {len(COMMENTS)} comments, {total_helpful} helpful reactions)")


if __name__ == "__main__":
    main()
