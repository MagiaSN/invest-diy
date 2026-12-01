"""Monthly US inflation, employment and federal funds data, plus daily inflation nowcasts."""

TOOL = {
    "slug": "us-track-macro",
    "visibility": "public",
    "title": "美国宏观经济数据跟踪",
    "description": "每月 CPI、PPI、PCE、失业率、非农就业总人数与新增就业、联邦基金有效利率，以及克利夫兰联储每日通胀实时预测。",
    "kind": "数据跟踪",
    "title_en": "US Macroeconomic Tracker",
    "description_en": "Monthly CPI, PPI, PCE, unemployment, total nonfarm payrolls and job gains, effective federal funds rate, and daily Cleveland Fed inflation nowcasts.",
    "kind_en": "Tracker",
    "update": "python -m investdiy.us_track_macro",
    "asof_file": "data/out/nowcast.csv",
}
