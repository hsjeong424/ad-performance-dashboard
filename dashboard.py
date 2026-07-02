import pandas as pd
import streamlit as st

from ack_store import ack, is_acked, unack
from preprocess import build_joined, data_files_signature

st.set_page_config(page_title="광고 성과 대시보드", page_icon=":material/insights:", layout="wide")


@st.cache_data
def load_data(_signature: float) -> pd.DataFrame:
    return build_joined()


df = load_data(data_files_signature())

if df.empty:
    st.warning("data 폴더에 channel/appsflyer CSV가 없습니다.", icon=":material/warning:")
    st.stop()

st.title(":material/insights: 광고 채널 성과 대시보드")
st.caption(f"데이터 범위 {df['날짜'].min().date()} ~ {df['날짜'].max().date()} · {len(df):,}행")

# ── 사이드바 필터 ──────────────────────────────────────
df["월"] = df["날짜"].dt.to_period("M").astype(str)

with st.sidebar:
    st.markdown("##### :material/tune: 필터")
    min_date, max_date = df["날짜"].min().date(), df["날짜"].max().date()
    date_range = st.date_input("날짜 범위", value=(min_date, max_date), min_value=min_date, max_value=max_date)

    months = sorted(df["월"].unique())
    selected_months = st.multiselect("월", months, default=months)

    channels = sorted(df["채널"].unique())
    selected_channels = st.multiselect("채널", channels, default=channels)

if isinstance(date_range, tuple) and len(date_range) == 2:
    start, end = date_range
else:
    start, end = min_date, max_date

mask = (
    (df["날짜"].dt.date >= start)
    & (df["날짜"].dt.date <= end)
    & (df["월"].isin(selected_months))
    & (df["채널"].isin(selected_channels))
)
fdf = df.loc[mask]

if fdf.empty:
    st.info("선택한 조건에 해당하는 데이터가 없습니다.", icon=":material/search_off:")
    st.stop()


# 채널 필터만 적용된, 날짜 제한 없는 전체 이력 — "오늘의 요약" 탭의 전일/전주 비교용
cdf = df.loc[df["채널"].isin(selected_channels)]


def _day_metrics(date_val) -> dict | None:
    d = cdf[cdf["날짜"] == pd.Timestamp(date_val)]
    if d.empty:
        return None
    cost = d["비용"].sum()
    revenue = d["구매매출"].sum()
    clicks = d["클릭"].sum()
    purchases = d["구매"].sum()
    return {
        "cost": cost,
        "revenue": revenue,
        "clicks": clicks,
        "purchases": purchases,
        "roas": revenue / cost if cost else 0,
        "cpa": cost / purchases if purchases else 0,
    }


def _delta_pct(cur: float, prev: float | None) -> str | None:
    if prev is None or prev == 0:
        return None
    return f"{(cur - prev) / prev * 100:+.1f}%"


def _parse_creative_name(name: str) -> dict:
    """소재명을 규칙(⚠️ docs/naming-convention.md 미확정 추정)에 따라 분해한다.
    형식: {타입}_{설명}_{시즌}_[{A|B}]_{버전}
    """
    parts = name.split("_")
    if not parts:
        return {"타입": None, "AB": None, "base_key": name}

    creative_type = parts[0]
    version = parts[-1] if parts[-1].lower().startswith("v") else None
    middle = parts[1:-1] if version else parts[1:]

    ab = None
    base_middle = []
    for seg in middle:
        if seg in ("A", "B") and ab is None:
            ab = seg
        else:
            base_middle.append(seg)

    base_key = "_".join(base_middle + ([version] if version else []))
    return {"타입": creative_type, "AB": ab, "base_key": base_key}


def _sorted_by_revenue(group_col: str) -> pd.DataFrame:
    """매출(구매매출) 내림차순으로 정렬된 집계 테이블 — 차트도 이 순서를 따르도록 카테고리를 고정한다."""
    agg = (
        fdf.groupby(group_col)[["비용", "노출", "클릭", "구매매출"]]
        .sum()
        .assign(ROAS=lambda d: (d["구매매출"] / d["비용"]).round(2))
        .reset_index()
        .sort_values("구매매출", ascending=False)
    )
    agg[group_col] = pd.Categorical(agg[group_col], categories=agg[group_col], ordered=True)
    return agg


def _prev_period_range() -> tuple[pd.Timestamp, pd.Timestamp]:
    """현재 선택된 날짜 범위와 같은 길이의 직전 기간."""
    period_len = (end - start).days + 1
    prev_end = pd.Timestamp(start) - pd.Timedelta(days=1)
    prev_start = prev_end - pd.Timedelta(days=period_len - 1)
    return prev_start, prev_end


def _with_period_comparison(group_col: str) -> tuple[pd.DataFrame, bool]:
    """매출 우수 순 집계 + 직전 동기간 대비 증감률 컬럼. 비교 데이터 없으면 두 번째 값이 False."""
    cur = _sorted_by_revenue(group_col)

    prev_start, prev_end = _prev_period_range()
    prev_data = cdf[(cdf["날짜"] >= prev_start) & (cdf["날짜"] <= prev_end)]
    if prev_data.empty:
        return cur, False

    prev_agg = (
        prev_data.groupby(group_col)[["비용", "구매매출"]]
        .sum()
        .assign(ROAS=lambda d: (d["구매매출"] / d["비용"]).round(2))
        .rename(columns={"비용": "비용_전기간", "구매매출": "매출_전기간", "ROAS": "ROAS_전기간"})
    )

    merged = cur.merge(prev_agg, on=group_col, how="left")
    merged["비용_증감"] = ((merged["비용"] - merged["비용_전기간"]) / merged["비용_전기간"] * 100).round(1)
    merged["매출_증감"] = ((merged["구매매출"] - merged["매출_전기간"]) / merged["매출_전기간"] * 100).round(1)
    merged["ROAS_증감"] = ((merged["ROAS"] - merged["ROAS_전기간"]) / merged["ROAS_전기간"] * 100).round(1)
    merged = merged.drop(columns=["비용_전기간", "매출_전기간", "ROAS_전기간"])
    return merged, True


def _style_deltas(frame: pd.DataFrame):
    """증감률(%) 컬럼에 양수는 초록, 음수는 빨강 텍스트 색을 입힌다."""
    delta_cols = [c for c in frame.columns if c.endswith("_증감")]

    def _color(v):
        if pd.isna(v):
            return ""
        return "color: #16A34A" if v > 0 else ("color: #DC2626" if v < 0 else "")

    return frame.style.map(_color, subset=delta_cols).format({c: "{:+.1f}%" for c in delta_cols})


# ── KPI 카드 ──────────────────────────────────────
daily_all = fdf.groupby("날짜")[["비용", "노출", "클릭", "구매매출"]].sum()
total_cost = fdf["비용"].sum()
total_impressions = fdf["노출"].sum()
total_clicks = fdf["클릭"].sum()
total_revenue = fdf["구매매출"].sum()

show_sparkline = len(daily_all) > 1
sparkline_kwargs = {"chart_type": "area"} if show_sparkline else {}

with st.container(horizontal=True):
    st.metric("총 비용", f"₩{total_cost:,.0f}", border=True, chart_data=daily_all["비용"].tolist() if show_sparkline else None, **sparkline_kwargs)
    st.metric("총 노출", f"{total_impressions:,.0f}", border=True, chart_data=daily_all["노출"].tolist() if show_sparkline else None, **sparkline_kwargs)
    st.metric("총 클릭", f"{total_clicks:,.0f}", border=True, chart_data=daily_all["클릭"].tolist() if show_sparkline else None, **sparkline_kwargs)
    st.metric("총 구매매출", f"₩{total_revenue:,.0f}", border=True, chart_data=daily_all["구매매출"].tolist() if show_sparkline else None, **sparkline_kwargs)
    st.metric("ROAS", f"{(total_revenue / total_cost if total_cost else 0):.2f}", border=True)

st.space("small")

# ── 일자별 추이 ──────────────────────────────────────
with st.container(border=True):
    st.markdown("##### :material/show_chart: 일자별 추이")
    metric = st.segmented_control(
        "지표", ["비용", "노출", "클릭", "구매매출"], default="비용", key="daily_metric", label_visibility="collapsed"
    )
    st.line_chart(daily_all.reset_index(), x="날짜", y=metric or "비용", height=280)

st.space("small")

tab_summary, tab_dashboard, tab_creative, tab_alerts, tab_raw = st.tabs(
    [
        ":material/wb_sunny: 오늘의 요약",
        ":material/dashboard: 대시보드",
        ":material/palette: 소재별 성과",
        ":material/notifications: 예외 로그",
        ":material/table_chart: 원본 데이터",
    ]
)

with tab_summary:
    latest_date = fdf["날짜"].max()
    prev_date = latest_date - pd.Timedelta(days=1)
    last_week_date = latest_date - pd.Timedelta(days=7)

    today = _day_metrics(latest_date)
    yesterday = _day_metrics(prev_date)
    last_week = _day_metrics(last_week_date)

    st.caption(f"기준일: {latest_date.date()} · 전일({prev_date.date()}) / 전주 동요일({last_week_date.date()}) 대비")

    with st.container(horizontal=True):
        st.metric(
            "비용",
            f"₩{today['cost']:,.0f}",
            delta=_delta_pct(today["cost"], yesterday["cost"] if yesterday else None),
            border=True,
        )
        st.metric(
            "구매매출",
            f"₩{today['revenue']:,.0f}",
            delta=_delta_pct(today["revenue"], yesterday["revenue"] if yesterday else None),
            border=True,
        )
        st.metric(
            "ROAS",
            f"{today['roas']:.2f}",
            delta=_delta_pct(today["roas"], yesterday["roas"] if yesterday else None),
            border=True,
        )
        st.metric(
            "CPA",
            f"₩{today['cpa']:,.0f}",
            delta=_delta_pct(today["cpa"], yesterday["cpa"] if yesterday else None),
            delta_color="inverse",
            border=True,
        )

    if yesterday is None:
        st.caption(":material/info: 전일 비교 데이터가 아직 없습니다 — 데이터가 하루 더 쌓이면 자동으로 채워집니다.")
    if last_week is None:
        st.caption(":material/info: 전주 동요일 비교 데이터가 아직 없습니다.")

    st.space("small")

    with st.container(border=True):
        st.markdown("##### :material/warning: 오늘의 경고")

        alerts = []

        if yesterday and yesterday["roas"] > 0:
            roas_change = (today["roas"] - yesterday["roas"]) / yesterday["roas"]
            if roas_change <= -0.2:
                alerts.append(
                    ("error", ":material/trending_down:", f"ROAS 급락 · 전일 대비 {roas_change * 100:.1f}%")
                )

        if yesterday and yesterday["cost"] > 0:
            cost_change = (today["cost"] - yesterday["cost"]) / yesterday["cost"]
            if abs(cost_change) >= 0.5:
                direction = "급증" if cost_change > 0 else "급감"
                alerts.append(
                    ("warning", ":material/payments:", f"비용 {direction} · 전일 대비 {cost_change * 100:+.1f}%")
                )

        today_rows = fdf[fdf["날짜"] == latest_date]
        if "클릭_af" in today_rows.columns:
            mismatch_today = today_rows[(today_rows["클릭"] - today_rows["클릭_af"]).abs() > 0]
            if len(today_rows) and len(mismatch_today) / len(today_rows) >= 0.5:
                alerts.append(
                    (
                        "warning",
                        ":material/report:",
                        f"클릭 수 불일치 {len(mismatch_today)}/{len(today_rows)}건 · 채널-앱스플라이어 귀속 차이 확인 필요",
                    )
                )

        missing_today = today_rows.isna().sum()
        if missing_today.sum() > 0:
            alerts.append(("warning", ":material/help:", f"오늘 데이터에 결측치 {int(missing_today.sum())}건 발생"))

        if not alerts:
            st.success("특이사항 없음", icon=":material/check_circle:")
        else:
            for level, icon, text in alerts:
                getattr(st, level)(text, icon=icon)

    st.space("small")

    with st.container(border=True):
        st.markdown("##### :material/local_fire_department: 오늘의 Top / Worst 캠페인 (매출 기준)")
        today_campaign = (
            today_rows.groupby("캠페인")[["비용", "구매매출"]]
            .sum()
            .assign(ROAS=lambda d: (d["구매매출"] / d["비용"]).round(2))
            .reset_index()
            .sort_values("구매매출", ascending=False)
        )
        top_col, worst_col = st.columns(2)
        with top_col:
            st.caption("매출 Top 3")
            st.dataframe(today_campaign.head(3), hide_index=True)
        with worst_col:
            st.caption("매출 Worst 3")
            st.dataframe(today_campaign.tail(3).iloc[::-1], hide_index=True)

with tab_dashboard:
    compare_prev = st.toggle("직전 동기간 대비 증감률 표시", key="compare_prev_period")

    col1, col2 = st.columns(2)
    with col1:
        with st.container(border=True):
            st.markdown("##### :material/campaign: 채널별 성과")
            st.caption("구매매출 우수 순")
            if compare_prev:
                by_channel, has_prev = _with_period_comparison("채널")
                if not has_prev:
                    st.caption(":material/info: 직전 동기간 데이터가 없어 증감률을 표시할 수 없습니다.")
            else:
                by_channel = _sorted_by_revenue("채널")
                has_prev = False
            st.bar_chart(by_channel, x="채널", y="구매매출", height=260, color="#2563EB")
            st.dataframe(_style_deltas(by_channel) if has_prev else by_channel, hide_index=True)

    with col2:
        with st.container(border=True):
            st.markdown("##### :material/ads_click: 캠페인별 성과")
            st.caption("구매매출 우수 순")
            if compare_prev:
                by_campaign, has_prev = _with_period_comparison("캠페인")
                if not has_prev:
                    st.caption(":material/info: 직전 동기간 데이터가 없어 증감률을 표시할 수 없습니다.")
            else:
                by_campaign = _sorted_by_revenue("캠페인")
                has_prev = False
            st.bar_chart(by_campaign, x="캠페인", y="구매매출", height=260, color="#16A34A")
            st.dataframe(_style_deltas(by_campaign) if has_prev else by_campaign, hide_index=True)

    st.space("small")

    with st.container(border=True):
        st.markdown("##### :material/flag: 캠페인목적별 성과")
        st.caption("퍼널 단계별 예산 배분 판단용 · 구매매출 우수 순")
        if compare_prev:
            by_purpose, has_prev = _with_period_comparison("캠페인목적")
        else:
            by_purpose, has_prev = _sorted_by_revenue("캠페인목적"), False
        st.bar_chart(by_purpose, x="캠페인목적", y="구매매출", height=260, color="#7C3AED")
        st.dataframe(_style_deltas(by_purpose) if has_prev else by_purpose, hide_index=True)

with tab_creative:
    parsed = fdf["소재"].apply(_parse_creative_name).apply(pd.Series)
    creative_meta = pd.concat([fdf[["소재", "노출", "클릭", "구매"]], parsed], axis=1)
    st.caption(
        ":material/warning: 소재 타입/AB 파싱 규칙은 아직 미확정 추정치입니다 — "
        "[docs/naming-convention.md](docs/naming-convention.md) 확인 후 확정 필요"
    )

    with st.container(border=True):
        st.markdown("##### :material/style: 소재 타입별 평균 성과")
        by_type = (
            creative_meta.groupby("타입")[["노출", "클릭", "구매"]]
            .sum()
            .assign(
                CTR=lambda d: (d["클릭"] / d["노출"]).round(4),
                CVR=lambda d: (d["구매"] / d["클릭"]).round(4),
            )
            .reset_index()
            .sort_values("CTR", ascending=False)
        )
        by_type["타입"] = pd.Categorical(by_type["타입"], categories=by_type["타입"], ordered=True)
        type_col1, type_col2 = st.columns([1, 1])
        with type_col1:
            st.bar_chart(by_type, x="타입", y="CTR", height=220, color="#2563EB")
        with type_col2:
            st.dataframe(
                by_type,
                hide_index=True,
                column_config={
                    "CTR": st.column_config.ProgressColumn("CTR", min_value=0, max_value=by_type["CTR"].max()),
                    "CVR": st.column_config.ProgressColumn("CVR", min_value=0, max_value=by_type["CVR"].max()),
                },
            )

    st.space("small")

    with st.container(border=True):
        st.markdown("##### :material/balance: A/B 소재 승자 판정")
        st.caption("같은 설명·시즌·버전에서 A/B 태그가 붙은 소재 쌍을 자동으로 비교 (CTR 기준)")

        ab_rows = creative_meta[creative_meta["AB"].isin(["A", "B"])]
        if ab_rows.empty:
            st.caption("A/B 태그가 붙은 소재가 없습니다.")
        else:
            ab_agg = (
                ab_rows.groupby(["base_key", "AB"])[["노출", "클릭", "구매"]]
                .sum()
                .assign(CTR=lambda d: (d["클릭"] / d["노출"]).round(4))
                .reset_index()
            )
            pivot = ab_agg.pivot(index="base_key", columns="AB", values="CTR")
            pairs = pivot.dropna(subset=["A", "B"]) if "A" in pivot.columns and "B" in pivot.columns else pd.DataFrame()

            if pairs.empty:
                st.caption("A/B 짝이 모두 존재하는 소재 쌍이 없습니다 (한쪽만 존재).")
            else:
                pairs = pairs.assign(
                    승자=lambda d: d.apply(lambda r: "A" if r["A"] > r["B"] else ("B" if r["B"] > r["A"] else "동률"), axis=1),
                    차이=lambda d: ((d["A"] - d["B"]).abs() / d[["A", "B"]].max(axis=1) * 100).round(1),
                ).reset_index().sort_values("차이", ascending=False)
                st.dataframe(
                    pairs,
                    hide_index=True,
                    column_config={
                        "A": st.column_config.NumberColumn("A (CTR)", format="%.4f"),
                        "B": st.column_config.NumberColumn("B (CTR)", format="%.4f"),
                        "차이": st.column_config.NumberColumn("차이", format="%.1f%%"),
                    },
                )

    st.space("small")

    st.markdown("##### :material/palette: 소재별 성과")
    st.caption("구매매출 우수 순")
    by_creative = (
        fdf.groupby("소재")[["노출", "클릭", "구매", "구매매출"]]
        .sum()
        .assign(
            CTR=lambda d: (d["클릭"] / d["노출"]).round(4),
            CVR=lambda d: (d["구매"] / d["클릭"]).round(4),
        )
        .reset_index()
        .sort_values("구매매출", ascending=False)
    )
    st.dataframe(
        by_creative,
        hide_index=True,
        column_config={
            "CTR": st.column_config.ProgressColumn("CTR", min_value=0, max_value=by_creative["CTR"].max()),
            "CVR": st.column_config.ProgressColumn("CVR", min_value=0, max_value=by_creative["CVR"].max()),
        },
    )

    st.space("small")

    rank_col1, rank_col2 = st.columns(2)
    with rank_col1:
        with st.container(border=True):
            st.markdown("**:material/trending_up: CTR 상위 10**")
            st.dataframe(
                by_creative.sort_values("CTR", ascending=False).head(10),
                hide_index=True,
                column_config={"CTR": st.column_config.ProgressColumn("CTR", min_value=0, max_value=by_creative["CTR"].max())},
            )
    with rank_col2:
        with st.container(border=True):
            st.markdown("**:material/paid: CVR 상위 10**")
            st.dataframe(
                by_creative.sort_values("CVR", ascending=False).head(10),
                hide_index=True,
                column_config={"CVR": st.column_config.ProgressColumn("CVR", min_value=0, max_value=by_creative["CVR"].max())},
            )

with tab_alerts:
    st.caption(f"기준일 {latest_date.date()} · 확인 완료 처리하면 같은 날 재노출되지 않습니다.")

    missing = fdf.isna().sum()
    missing = missing[missing > 0]
    missing_key = f"missing_{latest_date.date()}"
    with st.container(border=True):
        st.markdown("##### :material/help: 결측치")
        if missing.empty:
            st.success("결측치 없음", icon=":material/check_circle:")
        elif is_acked(missing_key):
            st.caption(":material/check: 확인 완료 처리됨")
            if st.button("확인 취소", key=f"unack_{missing_key}"):
                unack(missing_key)
                st.rerun()
        else:
            st.warning(f"{int(missing.sum())}건 결측", icon=":material/warning:")
            st.dataframe(missing.rename("결측 개수").to_frame())
            if st.button("확인 완료", key=f"ack_{missing_key}"):
                ack(missing_key)
                st.rerun()

    st.space("small")

    mismatch_key = f"mismatch_{latest_date.date()}"
    with st.container(border=True):
        st.markdown("##### :material/report: 클릭 수 불일치 (channel vs appsflyer)")
        if "클릭_af" not in fdf.columns:
            st.caption("appsflyer 클릭 컬럼 없음")
        else:
            mismatch = fdf.assign(diff=(fdf["클릭"] - fdf["클릭_af"]).abs())
            mismatch = mismatch[mismatch["diff"] > 0][["날짜", "채널", "캠페인", "소재", "클릭", "클릭_af", "diff"]]
            if mismatch.empty:
                st.success("모든 행에서 클릭 수 일치", icon=":material/check_circle:")
            elif is_acked(mismatch_key):
                st.caption(f":material/check: 확인 완료 처리됨 ({len(mismatch)}건)")
                if st.button("확인 취소", key=f"unack_{mismatch_key}"):
                    unack(mismatch_key)
                    st.rerun()
            else:
                st.warning(f"{len(mismatch)}건 불일치 · 채널 리포트와 앱스플라이어 귀속 차이", icon=":material/warning:")
                st.dataframe(mismatch.sort_values("diff", ascending=False), hide_index=True)
                st.caption("과거 히스토리 특성상 상시 발생하는 차이일 수 있습니다 — 확인 후 완료 처리하면 오늘 재노출되지 않습니다.")
                if st.button("확인 완료", key=f"ack_{mismatch_key}"):
                    ack(mismatch_key)
                    st.rerun()

    st.space("small")

    outlier_key = f"outlier_{latest_date.date()}"
    with st.container(border=True):
        st.markdown("##### :material/query_stats: 수치형 컬럼 이상치 (IQR 기준)")
        numeric_cols = ["노출", "클릭", "비용", "구매", "구매매출"]
        outlier_rows = []
        for col in numeric_cols:
            if col not in fdf.columns:
                continue
            q1, q3 = fdf[col].quantile([0.25, 0.75])
            iqr = q3 - q1
            lower, upper = q1 - 1.5 * iqr, q3 + 1.5 * iqr
            outliers = fdf[(fdf[col] < lower) | (fdf[col] > upper)]
            if not outliers.empty:
                outlier_rows.append((col, len(outliers)))
        if not outlier_rows:
            st.success("이상치 없음", icon=":material/check_circle:")
        elif is_acked(outlier_key):
            st.caption(":material/check: 확인 완료 처리됨")
            if st.button("확인 취소", key=f"unack_{outlier_key}"):
                unack(outlier_key)
                st.rerun()
        else:
            st.dataframe(pd.DataFrame(outlier_rows, columns=["컬럼", "이상치 개수"]), hide_index=True)
            if st.button("확인 완료", key=f"ack_{outlier_key}"):
                ack(outlier_key)
                st.rerun()

with tab_raw:
    st.markdown("##### :material/table_chart: 원본 조인 데이터")
    st.caption(f"{len(fdf):,}행 · channel + appsflyer 조인 결과")
    st.dataframe(fdf.drop(columns=["월"]), hide_index=True)
