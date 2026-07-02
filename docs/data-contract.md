# 데이터 계약 (Data Contract)

`data/channel/`, `data/appsflyer/` 에 매일 업로드되는 raw CSV의 스키마와 위치 규칙.

## 폴더 구조

```
data/
├── channel/
│   └── YYYY-MM-DD.csv     # 채널(매체) 리포트 — 노출/클릭/비용 포함
└── appsflyer/
    └── YYYY-MM-DD.csv     # 앱스플라이어 어트리뷰션 리포트 — 노출/비용 없음
```

- 파일명은 **날짜만** (`2025-01-01.csv`). 폴더가 이미 소스를 구분하므로 파일명에 `_channel`/`_appsflyer` 접미사를 붙이지 않는다.
- 인코딩: UTF-8 (BOM 포함 가능) — [preprocess.py](../preprocess.py)에서 `utf-8-sig`로 읽음.
- 하루 늦게 도착해도 파일만 넣으면 다음 대시보드 새로고침 시 자동 반영됨 ([preprocess.py](../preprocess.py)의 `data_files_signature()`가 mtime 기준 캐시 무효화).

## channel 스키마

| 컬럼 | 타입 | 필수 | 설명 |
|---|---|---|---|
| 일 | date (YYYY-MM-DD) | ✅ | 리포트 날짜 |
| 채널 | string | ✅ | `구글`/`메타`/`네이버` 등 한글 채널명 |
| 채널분류 | string | ✅ | `외부`/`자체` — ⚠️ 추정: 자체 매체(네이버) vs 외부 매체(구글/메타) 구분으로 보임 |
| 캠페인 | string | ✅ | [naming-convention.md](naming-convention.md) 참고 |
| 캠페인목적 | string | ✅ | 캠페인 코드의 마지막 세그먼트와 동일한 값 |
| 그룹 | string | ✅ | 타겟팅 세그먼트 |
| 소재 | string | ✅ | [naming-convention.md](naming-convention.md) 참고 |
| 노출 | int | ✅ | |
| 클릭 | int | ✅ | 채널 리포트 기준 클릭 (매체 자체 집계) |
| 비용 | int (원) | ✅ | |
| 회원가입 | int | ✅ | 채널 리포트 기준 전환 |
| 구매 | int | ✅ | 채널 리포트 기준 전환 |
| 구매매출 | int (원) | ✅ | |

## appsflyer 스키마

| 컬럼 | 타입 | 필수 | 설명 |
|---|---|---|---|
| 일 | date | ✅ | |
| 미디어소스 | string | ✅ | SDK 원본 채널 코드 (`googleadwords_int`, `Facebook Ads`, `naver_search`) — [naming-convention.md](naming-convention.md)의 채널 매핑 표 참고 |
| 캠페인 | string | ✅ | channel과 동일 코드 체계 |
| 그룹 | string | ✅ | |
| 소재 | string | ✅ | |
| 클릭 | int | ✅ | **앱스플라이어 귀속 기준 클릭** (channel의 클릭과 다를 수 있음 — [metrics-definitions.md](metrics-definitions.md) 참고) |
| 회원가입 | int | ✅ | 앱스플라이어 귀속 기준 |
| 구매 | int | ✅ | 앱스플라이어 귀속 기준 |
| 구매매출 | int (원) | ✅ | |

**주의**: appsflyer 데이터에는 `노출`, `비용`, `채널분류`, `캠페인목적` 컬럼이 없다. 조인 후 이 값들은 channel 쪽에서만 가져온다.

## 조인 키

```
날짜, 채널, 캠페인, 그룹, 소재
```

- `채널`은 조인 전 `미디어소스 → 채널` 매핑([naming-convention.md](naming-convention.md))을 거쳐야 함.
- outer join이 아닌 **left join (channel 기준)**을 사용 중 — appsflyer에 없는 조합은 `_af` 컬럼이 NaN으로 남음. channel에 없는데 appsflyer에만 있는 행은 현재 버려짐(⚠️ 확인 필요: 이게 의도인지, 매체 미집행/앱스플라이어 지연 케이스를 놓치는 건 아닌지).

## 신규 채널/컬럼 추가 시

1. [naming-convention.md](naming-convention.md)의 채널 매핑 표에 먼저 추가
2. [preprocess.py](../preprocess.py)의 `MEDIA_TO_CHANNEL` 딕셔너리 갱신
3. 스키마가 바뀌면(컬럼 추가/삭제) 이 문서를 먼저 갱신 — 코드는 그 다음
