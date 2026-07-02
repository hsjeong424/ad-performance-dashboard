"""data/channel, data/appsflyer 폴더의 일별 CSV(YYYY-MM-DD.csv)를 모두 읽어
날짜·채널·캠페인·그룹·소재 기준으로 조인한다."""
import glob
import os

import pandas as pd

DATA_DIR = os.path.join(os.path.dirname(__file__), "data")
CHANNEL_DIR = os.path.join(DATA_DIR, "channel")
APPSFLYER_DIR = os.path.join(DATA_DIR, "appsflyer")

MEDIA_TO_CHANNEL = {
    "googleadwords_int": "구글",
    "Facebook Ads": "메타",
    "naver_search": "네이버",
}

JOIN_KEYS = ["날짜", "채널", "캠페인", "그룹", "소재"]


def _read_many(directory: str) -> pd.DataFrame:
    files = sorted(glob.glob(os.path.join(directory, "*.csv")))
    if not files:
        return pd.DataFrame()
    return pd.concat([pd.read_csv(f, encoding="utf-8-sig") for f in files], ignore_index=True)


def load_channel() -> pd.DataFrame:
    df = _read_many(CHANNEL_DIR)
    if df.empty:
        return df
    return df.rename(columns={"일": "날짜"})


def load_appsflyer() -> pd.DataFrame:
    df = _read_many(APPSFLYER_DIR)
    if df.empty:
        return df
    df = df.rename(columns={"일": "날짜", "미디어소스": "채널"})
    df["채널"] = df["채널"].map(MEDIA_TO_CHANNEL).fillna(df["채널"])
    return df


def build_joined() -> pd.DataFrame:
    channel = load_channel()
    af = load_appsflyer()

    if channel.empty:
        return pd.DataFrame()

    merged = channel.merge(
        af,
        on=JOIN_KEYS,
        how="left",
        suffixes=("", "_af"),
    )

    merged["날짜"] = pd.to_datetime(merged["날짜"])

    merged["CTR"] = (merged["클릭"] / merged["노출"]).replace([float("inf")], 0)
    merged["CPC"] = (merged["비용"] / merged["클릭"]).replace([float("inf")], 0)
    merged["CVR"] = (merged["구매"] / merged["클릭"]).replace([float("inf")], 0)
    merged["ROAS"] = (merged["구매매출"] / merged["비용"]).replace([float("inf")], 0)

    return merged


def data_files_signature() -> float:
    """data 폴더 내 CSV들의 최신 수정시각 — 캐시 무효화용."""
    files = glob.glob(os.path.join(DATA_DIR, "**", "*.csv"), recursive=True)
    return max((os.path.getmtime(f) for f in files), default=0)


if __name__ == "__main__":
    df = build_joined()
    print(df.shape)
    print(df.head())
