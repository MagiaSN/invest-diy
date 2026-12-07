"""Monthly lithium battery production schedules and industry actuals."""

TOOL = {
    "slug": "cn-track-battery-schedule",
    "visibility": "local",
    "title": "中国锂电池排产数据跟踪",
    "title_en": "China Lithium Battery Production Schedule Tracker",
    "description": "按月跟踪中国大陆与宁德时代锂电池排产，以及国内动力电池和储能电池的销量、装车/装机与出口数据。",
    "description_en": "Monthly lithium battery production plans for mainland China and CATL, plus China power and energy-storage battery sales, installations and exports.",
    "kind": "数据跟踪",
    "kind_en": "Tracker",
    "update": "python -m investdiy.cn_track_battery_schedule",
    "asof_file": "data/out/monthly.csv",
}
