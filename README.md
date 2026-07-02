# 광고 채널 성과 대시보드

채널(매체) 리포트와 앱스플라이어 어트리뷰션 데이터를 조인·전처리해서 EDA와 인사이트를 뽑는 Streamlit 대시보드입니다.

## 실행 방법

```bash
pip install -r requirements.txt
streamlit run dashboard.py
```

`data/channel/YYYY-MM-DD.csv`, `data/appsflyer/YYYY-MM-DD.csv` 형식으로 원본 데이터를 넣으면 자동으로 조인·집계됩니다. 데이터 스키마와 지표 정의는 [docs/](docs/) 참고.

> 이 저장소에는 실제 마케팅 원본 데이터(`data/`)가 포함되어 있지 않습니다.

## 문서

- [docs/data-contract.md](docs/data-contract.md) — 폴더 구조, CSV 스키마, 조인 키
- [docs/naming-convention.md](docs/naming-convention.md) — 소재/캠페인 네이밍 규칙
- [docs/metrics-definitions.md](docs/metrics-definitions.md) — CTR/CVR/ROAS 계산식
- [docs/data-quality-policy.md](docs/data-quality-policy.md) — 결측치/이상치 처리 정책

## 탭 구성

- **오늘의 요약**: 전일/전주 대비 KPI, 자동 경고, Top/Worst 캠페인
- **대시보드**: 채널/캠페인/캠페인목적별 성과, 직전 기간 대비 증감률
- **소재별 성과**: 소재 타입별 평균 CTR/CVR, A/B 소재 승자 판정
- **예외 로그**: 결측치·이상치·소스 간 불일치 확인 및 처리
- **원본 데이터**: 조인된 전체 데이터 조회
